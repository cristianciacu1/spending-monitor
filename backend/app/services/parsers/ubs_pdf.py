import datetime as dt
import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

import pdfplumber

from app.services.parsers.base import (
    KindHint,
    ParsedStatement,
    RawRow,
    StatementParseError,
    StatementParser,
)

_WORD_X_TOLERANCE_RATIO = 0.15

_DATE_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
_MONEY_RE = re.compile(r"^-?(?:\d{1,3}(?:[',]\d{3})+|\d+)\.\d{2}$")
_CURRENCY_BALANCE_RE = re.compile(
    r"\b(CHF|EUR|USD|GBP)\s+(?:\d{1,3}(?:[',]\d{3})+|\d+)\.\d{2}\b"
)
_TURNOVER_COUNT_RE = re.compile(r"\((\d+)\s+transactions?\b", re.IGNORECASE)
_CARD_PREFIX_RE = re.compile(r"^\d+-\d+\s+\d{2}/\d{2};\s*(.+)$")
_INLINE_TWINT_RE = re.compile(
    r"^(.*?);\s*((?:Payment|Debit|Credit|Reversal)\s+UBS\s+TWINT)\s*$",
    re.IGNORECASE,
)
_SALUTATIONS = frozenset(
    {
        "herr",
        "herrn",
        "frau",
        "mr",
        "mr.",
        "ms",
        "ms.",
        "mrs",
        "mrs.",
        "miss",
        "monsieur",
        "madame",
        "signor",
        "signora",
    }
)
_KNOWN_GREY_SUBLINES = (
    "e-banking payment order",
    "transfer; e-banking payment order",
    "e-banking credit",
    "salary payment",
    "payment",
    "credit ubs twint",
    "reversal ubs twint",
    "e-bill; paynet order",
    "debit card payment",
    "refund debit card",
)


@dataclass(frozen=True)
class _ColumnBounds:
    desc_x0: float
    debit_x1: float
    credit_x1: float
    value_date_x0: float
    value_date_x1: float
    balance_x1: float


@dataclass(frozen=True)
class _ParsedUbsRow:
    trade_date: dt.date
    merchant: str
    raw_type: str
    signed_amount: Decimal
    balance: Decimal
    kind_hint: KindHint | None


def _parse_ch_date(token: str) -> dt.date | None:
    match = _DATE_RE.match(token.strip())
    if not match:
        return None
    day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _parse_money(token: str) -> Decimal | None:
    cleaned = token.strip()
    if not _MONEY_RE.match(cleaned):
        return None
    normalized = cleaned.replace(",", "").replace("'", "")
    try:
        return Decimal(normalized).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _is_light_grey_color(color: Any) -> bool:
    if color is None:
        return False
    if isinstance(color, (int, float)):
        val = float(color)
        return 0.30 <= val <= 0.90
    if isinstance(color, (tuple, list)):
        if len(color) == 1:
            val = float(color[0])
            return 0.30 <= val <= 0.90
        if len(color) == 3:
            r, g, b = float(color[0]), float(color[1]), float(color[2])
            if abs(r - g) < 0.08 and abs(g - b) < 0.08:
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                return 0.30 <= lum <= 0.90
            return False
        if len(color) == 4:
            c, m, y, k = (
                float(color[0]),
                float(color[1]),
                float(color[2]),
                float(color[3]),
            )
            return c < 0.1 and m < 0.1 and y < 0.1 and 0.10 <= k <= 0.70
    return False


def _is_known_subline_text(line_text: str) -> bool:
    stripped = line_text.strip()
    if not stripped:
        return False
    if _CARD_PREFIX_RE.match(stripped):
        return True
    lower = stripped.lower()
    return lower in _KNOWN_GREY_SUBLINES


def _group_words_into_lines(
    words: list[dict[str, Any]], y_tolerance: float = 3.5
) -> list[list[dict[str, Any]]]:
    if not words:
        return []
    ordered = sorted(words, key=lambda w: (float(w["top"]), float(w["x0"])))
    lines: list[list[dict[str, Any]]] = []
    current_line: list[dict[str, Any]] = [ordered[0]]
    current_top = float(ordered[0]["top"])

    for word in ordered[1:]:
        top = float(word["top"])
        if abs(top - current_top) <= y_tolerance:
            current_line.append(word)
        else:
            lines.append(sorted(current_line, key=lambda w: float(w["x0"])))
            current_line = [word]
            current_top = top

    lines.append(sorted(current_line, key=lambda w: float(w["x0"])))
    return lines


def _line_text(line_words: list[dict[str, Any]]) -> str:
    raw = " ".join(str(w["text"]) for w in line_words)
    return " ".join(raw.split())


def _clean_merchant_name(raw_merchant: str) -> str:
    cleaned = " ".join(raw_merchant.split()).strip()
    # Clean stray leading comma/semicolon from UBS TWINT rows like ", ALEX"
    cleaned = re.sub(r"^[,;:\s]+", "", cleaned)
    cleaned = re.sub(r"[;:\s]+$", "", cleaned)
    return " ".join(cleaned.split())


def _clean_raw_type(raw_type: str) -> str:
    cleaned = " ".join(raw_type.split()).strip()
    card_match = _CARD_PREFIX_RE.match(cleaned)
    if card_match:
        return card_match.group(1).strip()
    return cleaned


def _derive_kind_hint(raw_type: str) -> KindHint | None:
    lower = raw_type.lower()
    if "salary payment" in lower:
        return "income"
    if "refund" in lower or "reversal" in lower:
        return "refund"
    return None


def _split_description(desc_words: list[dict[str, Any]]) -> tuple[str, str]:
    lines = _group_words_into_lines(desc_words)
    merchant_lines: list[str] = []
    sub_lines: list[str] = []

    for idx, line in enumerate(lines):
        text = _line_text(line)
        if not text:
            continue

        grey_count = sum(1 for w in line if _is_light_grey_color(w.get("non_stroking_color")))
        is_grey_line = grey_count > len(line) / 2

        if is_grey_line or (idx > 0 and _is_known_subline_text(text)):
            sub_lines.append(text)
        else:
            merchant_lines.append(text)

    if not merchant_lines and sub_lines:
        # Defensive: never leave merchant completely empty if everything was grey
        merchant_lines = [sub_lines.pop(0)]

    merchant_joined = " ".join(merchant_lines)
    raw_type_joined = _clean_raw_type(" ".join(sub_lines))

    # Handle inline TWINT descriptions with no grey sub-line:
    # e.g., "ZUERCHER VERKEHRSVERBUND; Payment UBS TWINT"
    # or ", ALEX; Debit UBS TWINT"
    if not raw_type_joined:
        twint_match = _INLINE_TWINT_RE.match(merchant_joined)
        if twint_match:
            merchant_joined = twint_match.group(1)
            raw_type_joined = twint_match.group(2).strip()

    merchant = _clean_merchant_name(merchant_joined)
    return merchant, raw_type_joined


def _extract_header_metadata(
    page_words: list[dict[str, Any]],
    page_width: float,
    table_header_top: float,
) -> tuple[str | None, str | None]:
    header_words = [w for w in page_words if float(w["top"]) < table_header_top]
    all_lines = _group_words_into_lines(header_words)
    full_header_text = "\n".join(_line_text(line) for line in all_lines)

    currency: str | None = None
    currency_match = _CURRENCY_BALANCE_RE.search(full_header_text)
    if currency_match:
        currency = currency_match.group(1).upper()

    # Extract account holder from left-hand address block above the account summary
    left_words = [
        w
        for w in header_words
        if float(w["x0"]) < page_width * 0.55 and float(w["top"]) > 65.0
    ]
    left_lines = [_line_text(line) for line in _group_words_into_lines(left_words)]
    left_lines = [line for line in left_lines if line]

    account_holder: str | None = None
    for idx, line in enumerate(left_lines):
        if line.strip().lower() in _SALUTATIONS and idx + 1 < len(left_lines):
            candidate = left_lines[idx + 1].strip()
            if candidate and not candidate.lower().startswith(("ubs ", "iban ", "bic ")):
                account_holder = candidate
                break

    if account_holder is None:
        # Fallback if no salutation line is present: line before street/postal address
        for idx, line in enumerate(left_lines[:-1]):
            lower = line.lower()
            if (
                lower.startswith(("ubs", "iban", "bic", "account", "filter", "booking", "time"))
                or any(ch.isdigit() for ch in line)
            ):
                continue
            next_line = left_lines[idx + 1]
            if any(ch.isdigit() for ch in next_line):
                account_holder = line.strip()
                break

    return account_holder, currency


def _detect_column_bounds(
    page_words: list[dict[str, Any]],
) -> tuple[_ColumnBounds, float]:
    """Locate the Page 1 table column header and return column X bounds + header bottom Y."""
    lines = _group_words_into_lines(page_words, y_tolerance=4.0)
    for line in lines:
        by_lower: dict[str, dict[str, Any]] = {}
        for word in line:
            key = str(word["text"]).strip().lower()
            if key not in by_lower:
                by_lower[key] = word

        if {"description", "debit", "credit", "balance"}.issubset(by_lower.keys()):
            desc_w = by_lower["description"]
            debit_w = by_lower["debit"]
            credit_w = by_lower["credit"]
            balance_w = by_lower["balance"]
            value_w = by_lower.get("value")

            value_x0 = float(value_w["x0"]) if value_w is not None else float(credit_w["x1"]) + 16.0
            # Value date strings ("DD.MM.YYYY") span roughly 52pt from Value.x0
            value_x1 = value_x0 + 62.0
            header_bottom = max(float(w["bottom"]) for w in line)

            bounds = _ColumnBounds(
                desc_x0=float(desc_w["x0"]),
                debit_x1=float(debit_w["x1"]),
                credit_x1=float(credit_w["x1"]),
                value_date_x0=value_x0,
                value_date_x1=value_x1,
                balance_x1=float(balance_w["x1"]),
            )
            return bounds, header_bottom

    raise StatementParseError(
        "Could not locate UBS transaction table headers on page 1.",
        code="UNPARSEABLE_STATEMENT",
    )


def _find_footer_top(page_words: list[dict[str, Any]], page_height: float) -> float:
    footer_candidates: list[float] = []
    for line in _group_words_into_lines(page_words):
        text_lower = _line_text(line).lower()
        if (
            "displayed in assets online" in text_lower
            or re.search(r"\bpage\s+\d+\s*/\s*\d+\b", text_lower)
        ):
            footer_candidates.append(min(float(w["top"]) for w in line))
    if footer_candidates:
        return min(footer_candidates) - 4.0
    return page_height - 45.0


def _find_subsequent_page_body_top(page_words: list[dict[str, Any]]) -> float:
    letterhead_bottom = 0.0
    for line in _group_words_into_lines(page_words):
        top = min(float(w["top"]) for w in line)
        if top > 150.0:
            break
        text_lower = _line_text(line).lower()
        if (
            "ubs switzerland" in text_lower
            or "po box" in text_lower
            or "www.ubs.com" in text_lower
            or "ubs.com/help" in text_lower
            or text_lower.strip() == "ubs"
        ):
            letterhead_bottom = max(letterhead_bottom, max(float(w["bottom"]) for w in line))
    if letterhead_bottom > 0.0:
        return letterhead_bottom + 4.0
    return 85.0


def _extract_horizontal_dividers(
    page: Any,
    body_top: float,
    body_bottom: float,
) -> list[float]:
    min_width = float(page.width) * 0.50
    raw_ys: list[float] = []

    def _collect(item: dict[str, Any]) -> None:
        y_top = float(item["top"])
        y_bottom = float(item["bottom"])
        width = float(item["x1"]) - float(item["x0"])
        if width >= min_width and abs(y_bottom - y_top) <= 2.5:
            y_mid = (y_top + y_bottom) / 2.0
            if body_top - 4.0 <= y_mid <= body_bottom:
                raw_ys.append(y_mid)

    # page.edges covers lines, rects, AND curve-based horizontal rules
    edges = getattr(page, "edges", None) or []
    for edge in edges:
        if edge.get("orientation") == "h":
            _collect(edge)

    for line in getattr(page, "lines", None) or []:
        _collect(line)

    for rect in getattr(page, "rects", None) or []:
        _collect(rect)

    if not raw_ys:
        return []

    raw_ys.sort()
    merged: list[float] = [raw_ys[0]]
    for y in raw_ys[1:]:
        if y - merged[-1] > 2.5:
            merged.append(y)
    return merged


def _slice_bands_by_dividers(
    words: list[dict[str, Any]],
    dividers: list[float],
    body_top: float,
    body_bottom: float,
) -> list[list[dict[str, Any]]]:
    boundaries: list[tuple[float, float]] = []
    cursor = body_top
    for div_y in dividers:
        if div_y - cursor >= 6.0:
            boundaries.append((cursor, div_y))
        cursor = max(cursor, div_y)
    if body_bottom - cursor >= 6.0:
        boundaries.append((cursor, body_bottom))

    bands: list[list[dict[str, Any]]] = []
    for band_top, band_bottom in boundaries:
        band_words = [
            w
            for w in words
            if band_top <= (float(w["top"]) + float(w["bottom"])) / 2.0 <= band_bottom
        ]
        if band_words:
            bands.append(band_words)
    return bands


def _slice_bands_by_date_anchors(
    words: list[dict[str, Any]],
    bounds: _ColumnBounds,
) -> list[list[dict[str, Any]]]:
    """Slice words into logical row bands using date-column and summary-row anchors."""
    lines = _group_words_into_lines(words, y_tolerance=4.5)
    anchor_tops: list[float] = []
    last_was_trade_date = False

    for line in lines:
        date_words = [w for w in line if float(w["x0"]) < bounds.desc_x0 - 4.0]
        has_date = any(_parse_ch_date(str(w["text"])) is not None for w in date_words)

        if has_date:
            # UBS prints Trade date on row line 1 and Booking date right below it on line 2
            if not last_was_trade_date:
                anchor_tops.append(min(float(w["top"]) for w in line) - 3.0)
                last_was_trade_date = True
            else:
                last_was_trade_date = False
        else:
            last_was_trade_date = False
            full_text = _line_text(line).lower()
            if (
                "closing balance" in full_text
                or "opening balance" in full_text
                or full_text.startswith("turnover")
            ):
                anchor_tops.append(min(float(w["top"]) for w in line) - 3.0)

    if len(anchor_tops) <= 1:
        return [words] if words else []

    bands: list[list[dict[str, Any]]] = []
    # Preserve any summary words appearing above the first detected anchor
    leading_words = [
        w
        for w in words
        if (float(w["top"]) + float(w["bottom"])) / 2.0 < anchor_tops[0]
    ]
    if leading_words:
        bands.append(leading_words)

    for idx, start_y in enumerate(anchor_tops):
        end_y = anchor_tops[idx + 1] if idx + 1 < len(anchor_tops) else float("inf")
        band_words = [
            w
            for w in words
            if start_y <= (float(w["top"]) + float(w["bottom"])) / 2.0 < end_y
        ]
        if band_words:
            bands.append(band_words)
    return bands


def _bucket_band_words(
    band_words: list[dict[str, Any]],
    bounds: _ColumnBounds,
) -> dict[str, list[dict[str, Any]]]:
    buckets: dict[str, list[dict[str, Any]]] = {
        "date": [],
        "description": [],
        "debit": [],
        "credit": [],
        "value_date": [],
        "balance": [],
    }

    debit_credit_mid = (bounds.debit_x1 + bounds.credit_x1) / 2.0
    credit_value_mid = (bounds.credit_x1 + bounds.value_date_x0) / 2.0
    value_balance_mid = (bounds.value_date_x1 + bounds.balance_x1 - 40.0) / 2.0
    # Ensure value_balance_mid sits cleanly to the right of Value date tokens
    value_balance_min_x0 = max(bounds.value_date_x0 + 50.0, value_balance_mid)
    # Minimum right-edge for right-aligned Debit numbers (keeps wide descriptions safe)
    debit_min_x1 = max(bounds.desc_x0 + 100.0, bounds.debit_x1 - 24.0)

    for word in band_words:
        x0 = float(word["x0"])
        x1 = float(word["x1"])
        text = str(word["text"]).strip()

        if x0 < bounds.desc_x0 - 4.0:
            buckets["date"].append(word)
        elif x0 >= value_balance_min_x0 or (
            _parse_money(text) is not None and abs(x1 - bounds.balance_x1) <= 20.0
        ):
            buckets["balance"].append(word)
        elif x0 >= credit_value_mid and x0 < value_balance_min_x0:
            if _parse_ch_date(text) is not None:
                buckets["value_date"].append(word)
            elif _parse_money(text) is not None and abs(x1 - bounds.credit_x1) <= 20.0:
                buckets["credit"].append(word)
            else:
                buckets["value_date"].append(word)
        elif _parse_money(text) is not None and x1 >= debit_min_x1:
            # Disambiguate Debit vs Credit by right-edge alignment
            if x1 <= debit_credit_mid:
                buckets["debit"].append(word)
            elif x1 <= credit_value_mid + 12.0:
                buckets["credit"].append(word)
            else:
                buckets["balance"].append(word)
        else:
            buckets["description"].append(word)

    return buckets


def _first_money_in_words(words: list[dict[str, Any]]) -> Decimal | None:
    for word in sorted(words, key=lambda w: (float(w["top"]), float(w["x0"]))):
        parsed = _parse_money(str(word["text"]))
        if parsed is not None:
            return parsed
    return None


class UbsPdfParser(StatementParser):
    """Deterministic coordinate-based parser for UBS Switzerland 'Account transactions' PDFs."""

    parser_id = "ubs_bank_statement"
    bank_name = "UBS Switzerland"

    def can_parse(self, file_bytes: bytes, filename: str) -> bool:  # noqa: ARG002
        if not file_bytes.startswith(b"%PDF-"):
            return False
        try:
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                if not pdf.pages:
                    return False
                first_page_text = (
                    pdf.pages[0].extract_text(x_tolerance_ratio=_WORD_X_TOLERANCE_RATIO) or ""
                ).lower()
        except Exception:
            return False

        return "ubs switzerland" in first_page_text and "account transactions" in first_page_text

    def parse(self, file_bytes: bytes) -> ParsedStatement:
        if not file_bytes.startswith(b"%PDF-"):
            raise StatementParseError(
                "Uploaded file is not a valid PDF document.",
                code="INVALID_PDF",
            )

        try:
            pdf_ctx = pdfplumber.open(io.BytesIO(file_bytes))
        except Exception as exc:
            raise StatementParseError(
                "Unable to open PDF document. The file may be corrupted or encrypted.",
                code="INVALID_PDF",
            ) from exc

        with pdf_ctx as pdf:
            if not pdf.pages:
                raise StatementParseError("The uploaded PDF contains no pages.")

            page1 = pdf.pages[0]
            page1_words = page1.extract_words(
                x_tolerance_ratio=_WORD_X_TOLERANCE_RATIO,
                extra_attrs=["non_stroking_color"],
            )
            if not page1_words:
                raise StatementParseError(
                    "No readable text found in the uploaded PDF.",
                    code="SCANNED_PDF_NOT_SUPPORTED",
                )

            bounds, header_bottom_y = _detect_column_bounds(page1_words)
            account_holder, currency = _extract_header_metadata(
                page1_words,
                float(page1.width),
                table_header_top=header_bottom_y - 24.0,
            )

            parsed_rows: list[_ParsedUbsRow] = []
            closing_balance: Decimal | None = None
            opening_balance: Decimal | None = None
            expected_tx_count: int | None = None
            footer_total_debit: Decimal | None = None
            footer_total_credit: Decimal | None = None
            non_date_band_samples: list[str] = []

            for page_idx, page in enumerate(pdf.pages):
                words = (
                    page1_words
                    if page_idx == 0
                    else page.extract_words(
                        x_tolerance_ratio=_WORD_X_TOLERANCE_RATIO,
                        extra_attrs=["non_stroking_color"],
                    )
                )
                if not words:
                    continue

                footer_top = _find_footer_top(words, float(page.height))
                body_top = (
                    header_bottom_y + 1.0
                    if page_idx == 0
                    else _find_subsequent_page_body_top(words)
                )

                body_words = [
                    w
                    for w in words
                    if body_top <= (float(w["top"]) + float(w["bottom"])) / 2.0 <= footer_top
                ]
                if not body_words:
                    continue

                dividers = _extract_horizontal_dividers(page, body_top, footer_top)
                if dividers:
                    raw_bands = _slice_bands_by_dividers(body_words, dividers, body_top, footer_top)
                    # Sub-split any band where a missing divider merged summary + transaction rows
                    bands: list[list[dict[str, Any]]] = []
                    for raw_band in raw_bands:
                        bands.extend(_slice_bands_by_date_anchors(raw_band, bounds))
                else:
                    bands = _slice_bands_by_date_anchors(body_words, bounds)

                for band_words in bands:
                    buckets = _bucket_band_words(band_words, bounds)
                    date_candidates = [
                        (float(w["top"]), parsed)
                        for w in buckets["date"]
                        if (parsed := _parse_ch_date(str(w["text"]))) is not None
                    ]
                    desc_full = " ".join(
                        _line_text(line) for line in _group_words_into_lines(buckets["description"])
                    )
                    desc_lower = desc_full.strip().lower()

                    if not date_candidates:
                        band_text_lower = " ".join(
                            _line_text(line) for line in _group_words_into_lines(band_words)
                        ).lower()
                        if "closing balance" in desc_lower or "closing balance" in band_text_lower:
                            bal = _first_money_in_words(buckets["balance"])
                            if bal is None:
                                bal = _first_money_in_words(band_words)
                            if bal is not None:
                                closing_balance = bal
                            continue

                        if "opening balance" in desc_lower or "opening balance" in band_text_lower:
                            bal = _first_money_in_words(buckets["balance"])
                            if bal is None:
                                bal = _first_money_in_words(band_words)
                            if bal is not None:
                                opening_balance = bal
                            continue

                        if "turnover" in desc_lower or "turnover" in band_text_lower:
                            count_match = _TURNOVER_COUNT_RE.search(band_text_lower)
                            if count_match:
                                expected_tx_count = int(count_match.group(1))
                            debit_total = _first_money_in_words(buckets["debit"])
                            credit_total = _first_money_in_words(buckets["credit"])
                            if debit_total is not None:
                                footer_total_debit = debit_total
                            if credit_total is not None:
                                footer_total_credit = credit_total
                            continue

                        # Ignore post-turnover disclaimer text or stray non-table text
                        if band_text_lower:
                            non_date_band_samples.append(f"p{page_idx + 1}: {band_text_lower[:80]}")
                        continue

                    date_candidates.sort(key=lambda item: item[0])
                    trade_date = date_candidates[0][1]

                    debit_amount = _first_money_in_words(buckets["debit"])
                    credit_amount = _first_money_in_words(buckets["credit"])
                    balance_amount = _first_money_in_words(buckets["balance"])

                    if debit_amount is not None and credit_amount is not None:
                        raise StatementParseError(
                            f"Ambiguous row on {trade_date.isoformat()}: both debit and credit "
                            "amounts were found.",
                            code="RECONCILIATION_FAILED",
                        )
                    if debit_amount is None and credit_amount is None:
                        raise StatementParseError(
                            f"Missing amount for transaction on {trade_date.isoformat()}.",
                            code="RECONCILIATION_FAILED",
                        )
                    if balance_amount is None:
                        raise StatementParseError(
                            f"Missing running balance for transaction on {trade_date.isoformat()}.",
                            code="RECONCILIATION_FAILED",
                        )

                    signed_amount = debit_amount if debit_amount is not None else credit_amount
                    assert signed_amount is not None

                    merchant, raw_type = _split_description(buckets["description"])
                    if not merchant:
                        raise StatementParseError(
                            f"Missing merchant description on {trade_date.isoformat()}.",
                            code="UNPARSEABLE_STATEMENT",
                        )

                    parsed_rows.append(
                        _ParsedUbsRow(
                            trade_date=trade_date,
                            merchant=merchant,
                            raw_type=raw_type,
                            signed_amount=signed_amount,
                            balance=balance_amount,
                            kind_hint=_derive_kind_hint(raw_type),
                        )
                    )

        self._reconcile(
            parsed_rows=parsed_rows,
            closing_balance=closing_balance,
            opening_balance=opening_balance,
            expected_tx_count=expected_tx_count,
            footer_total_debit=footer_total_debit,
            footer_total_credit=footer_total_credit,
            non_date_band_samples=non_date_band_samples,
        )

        # Drop 0.00 service-closing rows AFTER checksum verification and return oldest -> newest
        chronological_rows = [
            RawRow(
                date=row.trade_date,
                merchant=row.merchant,
                signed_amount=row.signed_amount,
                raw_type=row.raw_type,
                kind_hint=row.kind_hint,
            )
            for row in reversed(parsed_rows)
            if row.signed_amount != Decimal("0.00")
        ]

        return ParsedStatement(
            bank_name=self.bank_name,
            account_holder=account_holder,
            currency=currency,
            rows=chronological_rows,
        )

    def _reconcile(
        self,
        *,
        parsed_rows: list[_ParsedUbsRow],
        closing_balance: Decimal | None,
        opening_balance: Decimal | None,
        expected_tx_count: int | None,
        footer_total_debit: Decimal | None,
        footer_total_credit: Decimal | None,
        non_date_band_samples: list[str] | None = None,
    ) -> None:
        if not parsed_rows:
            raise StatementParseError(
                "No transactions were found in the uploaded UBS statement.",
                code="UNPARSEABLE_STATEMENT",
            )

        if closing_balance is None or opening_balance is None:
            missing: list[str] = []
            if closing_balance is None:
                missing.append("closing balance")
            if opening_balance is None:
                missing.append("opening balance")
            sample_hint = ""
            if non_date_band_samples:
                sample_hint = f" Non-date bands: {'; '.join(non_date_band_samples[:4])}"
            raise StatementParseError(
                f"Could not verify statement {' and '.join(missing)} "
                f"(parsed {len(parsed_rows)} rows).{sample_hint}",
                code="RECONCILIATION_FAILED",
            )

        if expected_tx_count is None or footer_total_debit is None or footer_total_credit is None:
            raise StatementParseError(
                "Could not locate statement turnover summary (transaction count, total debit, "
                "and total credit) required for reconciliation.",
                code="RECONCILIATION_FAILED",
            )

        # 1. Transaction count check (includes 0.00 rows as counted by UBS)
        if len(parsed_rows) != expected_tx_count:
            raise StatementParseError(
                f"Transaction count mismatch: parsed {len(parsed_rows)} rows, "
                f"but statement footer reports {expected_tx_count}.",
                code="RECONCILIATION_FAILED",
            )

        # 2. Top row matches Closing balance
        if parsed_rows[0].balance != closing_balance:
            raise StatementParseError(
                f"Closing balance mismatch: latest row balance is {parsed_rows[0].balance}, "
                f"expected {closing_balance}.",
                code="RECONCILIATION_FAILED",
            )

        # 3. Row-by-row running balance check (statement is ordered newest -> oldest)
        for idx in range(len(parsed_rows) - 1):
            current = parsed_rows[idx]
            older = parsed_rows[idx + 1]
            expected_balance = older.balance + current.signed_amount
            if current.balance != expected_balance:
                raise StatementParseError(
                    f"Running balance mismatch at row {idx + 1} ({current.trade_date.isoformat()} "
                    f"{current.merchant}): balance {current.balance} != "
                    f"{older.balance} + ({current.signed_amount}).",
                    code="RECONCILIATION_FAILED",
                )

        # 4. Oldest row reconciles with Opening balance
        oldest = parsed_rows[-1]
        if oldest.balance != opening_balance + oldest.signed_amount:
            raise StatementParseError(
                f"Opening balance mismatch: oldest row balance {oldest.balance} != "
                f"opening balance {opening_balance} + ({oldest.signed_amount}).",
                code="RECONCILIATION_FAILED",
            )

        # 5. Turnover debit / credit totals check
        sum_debits = sum(
            (r.signed_amount for r in parsed_rows if r.signed_amount < Decimal("0.00")),
            Decimal("0.00"),
        )
        sum_credits = sum(
            (r.signed_amount for r in parsed_rows if r.signed_amount > Decimal("0.00")),
            Decimal("0.00"),
        )
        if sum_debits != footer_total_debit:
            raise StatementParseError(
                f"Total debit mismatch: parsed {sum_debits}, statement reports "
                f"{footer_total_debit}.",
                code="RECONCILIATION_FAILED",
            )
        if sum_credits != footer_total_credit:
            raise StatementParseError(
                f"Total credit mismatch: parsed {sum_credits}, statement reports "
                f"{footer_total_credit}.",
                code="RECONCILIATION_FAILED",
            )

        # 6. Opening + credits + debits == Closing
        if opening_balance + footer_total_credit + footer_total_debit != closing_balance:
            raise StatementParseError(
                "Statement summary totals do not reconcile "
                f"({opening_balance} + {footer_total_credit} + {footer_total_debit} "
                f"!= {closing_balance}).",
                code="RECONCILIATION_FAILED",
            )
