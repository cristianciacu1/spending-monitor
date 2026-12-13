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

# UBS PDFs use narrow TJ positioning offsets (~2pt at 8.5pt font) without space glyphs.
_WORD_X_TOLERANCE_RATIO = 0.15

_DATE_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
# Supports both negative prefix (-50.00), trailing minus (50.00-), and comma/apostrophe thousands
_CC_MONEY_RE = re.compile(r"^(-?(?:\d{1,3}(?:[',]\d{3})+|\d+)\.\d{2})(-?)$")
_BILLING_CURRENCY_RE = re.compile(r"\bbilling\s+statement\s+(CHF|EUR|USD|GBP)\b", re.IGNORECASE)
_AMOUNT_HEADER_CURRENCY_RE = re.compile(r"\bamount\s+(CHF|EUR|USD|GBP)\b", re.IGNORECASE)
_ACCOUNT_HOLDER_LINE_RE = re.compile(r"account\s+holder\s+(.+)$", re.IGNORECASE)
_FX_DETAIL_PREFIXES = (
    "exchange rate",
    "check-in-date",
    "no. of nights",
    "passenger",
    "routing",
    "ticket no",
    "1.75% processing fee",
    "processing fee",
)


@dataclass(frozen=True)
class _CcColumnBounds:
    detail_x0: float
    amount_x0: float
    amount_x1: float


@dataclass(frozen=True)
class _ParsedCcRow:
    date: dt.date
    merchant: str
    raw_type: str
    statement_amount: Decimal  # positive = charge on card, negative = credit/refund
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


def _parse_cc_money(token: str) -> Decimal | None:
    cleaned = token.strip()
    match = _CC_MONEY_RE.match(cleaned)
    if not match:
        return None
    num_part = match.group(1).replace(",", "").replace("'", "")
    trailing_minus = match.group(2) == "-"
    try:
        val = Decimal(num_part).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    if trailing_minus and val > Decimal("0.00"):
        val = -val
    return val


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

    for edge in getattr(page, "edges", None) or []:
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


def _detect_cc_table_header(
    page_words: list[dict[str, Any]],
) -> tuple[_CcColumnBounds, float, str | None] | None:
    """Locate 'Booking date | Detail | Amount <CCY>' header on a page."""
    for line in _group_words_into_lines(page_words, y_tolerance=4.0):
        text = _line_text(line)
        lower = text.lower()
        if "booking date" in lower and "detail" in lower and "amount" in lower:
            by_lower: dict[str, dict[str, Any]] = {}
            for word in line:
                key = str(word["text"]).strip().lower()
                if key not in by_lower:
                    by_lower[key] = word

            detail_w = by_lower.get("detail")
            amount_w = by_lower.get("amount")
            if detail_w is None or amount_w is None:
                continue

            currency: str | None = None
            curr_match = _AMOUNT_HEADER_CURRENCY_RE.search(text)
            if curr_match:
                currency = curr_match.group(1).upper()

            header_right = max(float(w["x1"]) for w in line)
            header_bottom = max(float(w["bottom"]) for w in line)
            bounds = _CcColumnBounds(
                detail_x0=float(detail_w["x0"]),
                amount_x0=float(amount_w["x0"]),
                amount_x1=header_right,
            )
            return bounds, header_bottom, currency
    return None


def _extract_page1_metadata(
    page1_words: list[dict[str, Any]],
) -> tuple[str | None, str | None, Decimal | None]:
    """
    Extract (account_holder, currency, expected_page1_card_total_sum) from Page 1.
    """
    lines = _group_words_into_lines(page1_words, y_tolerance=4.0)
    full_text = "\n".join(_line_text(line) for line in lines)

    currency: str | None = None
    curr_match = _BILLING_CURRENCY_RE.search(full_text) or _AMOUNT_HEADER_CURRENCY_RE.search(
        full_text
    )
    if curr_match:
        currency = curr_match.group(1).upper()

    account_holder: str | None = None
    for line in lines:
        text = _line_text(line)
        holder_match = _ACCOUNT_HOLDER_LINE_RE.search(text)
        if holder_match:
            candidate = holder_match.group(1).strip()
            if candidate:
                account_holder = candidate
                break

    # Sum any "Card total ..." rows on Page 1 billing summary table for cross-check
    header_info = _detect_cc_table_header(page1_words)
    card_total_sum: Decimal | None = None
    if header_info is not None:
        bounds, header_bottom, _ = header_info
        totals: list[Decimal] = []
        for line in lines:
            if min(float(w["top"]) for w in line) <= header_bottom:
                continue
            text_lower = _line_text(line).lower()
            if "card total" in text_lower:
                amount = _extract_right_amount(line, bounds)
                if amount is not None:
                    totals.append(amount)
        if totals:
            card_total_sum = sum(totals, Decimal("0.00"))

    return account_holder, currency, card_total_sum


def _extract_right_amount(
    words: list[dict[str, Any]],
    bounds: _CcColumnBounds,
) -> Decimal | None:
    """
    Extract the billed statement amount from the rightmost 'Amount <CCY>' column,
    strictly ignoring any foreign-currency amount sitting to the left (e.g. 'USD 180.00').
    """
    amount_min_x1 = bounds.amount_x1 - 24.0
    candidates: list[tuple[float, float, Decimal]] = []
    for word in words:
        parsed = _parse_cc_money(str(word["text"]))
        if parsed is None:
            continue
        x0 = float(word["x0"])
        x1 = float(word["x1"])
        if x1 >= amount_min_x1 and x0 >= bounds.amount_x0 - 24.0:
            candidates.append((float(word["top"]), abs(x1 - bounds.amount_x1), parsed))

    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2]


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


def _slice_cc_bands_by_anchors(
    words: list[dict[str, Any]],
    bounds: _CcColumnBounds,
) -> list[list[dict[str, Any]]]:
    """Slice detail-statement rows using Booking date & summary-row vertical anchors."""
    lines = _group_words_into_lines(words, y_tolerance=4.5)
    anchor_tops: list[float] = []

    for line in lines:
        date_words = [w for w in line if float(w["x0"]) < bounds.detail_x0 - 4.0]
        has_booking_date = any(_parse_ch_date(str(w["text"])) is not None for w in date_words)
        full_lower = _line_text(line).lower()

        if (
            has_booking_date
            or "amount carried forward" in full_lower
            or full_lower.startswith("card total")
            or "card total" in full_lower
            and not has_booking_date
        ):
            anchor_tops.append(min(float(w["top"]) for w in line) - 3.0)

    if len(anchor_tops) <= 1:
        return [words] if words else []

    bands: list[list[dict[str, Any]]] = []
    leading = [
        w for w in words if (float(w["top"]) + float(w["bottom"])) / 2.0 < anchor_tops[0]
    ]
    if leading:
        bands.append(leading)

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


def _parse_detail_column(
    detail_words: list[dict[str, Any]],
    booking_date: dt.date,
) -> tuple[str, str, dt.date]:
    """
    Extract (merchant, raw_type, transaction_date) from the Detail column of a CC row.

    UBS credit card rows look like:
      Line 1: Migros Markt Zurich
      Line 2: Grocery stores                 (optional MCC description)
      Line 3: 12.11.2026                     (actual purchase date)
      Line 4+: Exchange rate ... / 1.75% processing fee / Check-in-date ... (optional FX metadata)
    """
    lines = [_line_text(line) for line in _group_words_into_lines(detail_words, y_tolerance=3.5)]
    lines = [line for line in lines if line]
    if not lines:
        return "", "UBS Credit Card", booking_date

    merchant = lines[0]
    tx_date = booking_date
    mcc_parts: list[str] = []

    for line in lines[1:]:
        parsed_date = _parse_ch_date(line)
        if parsed_date is not None:
            tx_date = parsed_date
            continue

        lower = line.lower()
        if any(lower.startswith(prefix) for prefix in _FX_DETAIL_PREFIXES):
            continue

        # Capture the UBS merchant category line (e.g., "Grocery stores", "Restaurants, Bars")
        if not mcc_parts:
            mcc_parts.append(line)

    raw_type = f"UBS Credit Card; {mcc_parts[0]}" if mcc_parts else "UBS Credit Card"
    return merchant, raw_type, tx_date


class UbsCreditCardPdfParser(StatementParser):
    """Deterministic coordinate-based parser for UBS Switzerland Credit Card billing PDFs."""

    parser_id = "ubs_credit_card_statement"
    bank_name = "UBS Switzerland (Credit Card)"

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
                second_page_text = (
                    pdf.pages[1].extract_text(x_tolerance_ratio=_WORD_X_TOLERANCE_RATIO) or ""
                    if len(pdf.pages) > 1
                    else ""
                ).lower()
        except Exception:
            return False

        combined = f"{first_page_text}\n{second_page_text}"
        has_ubs = "ubs switzerland" in combined
        has_cc_markers = (
            "billing statement" in first_page_text
            and ("card account" in first_page_text or "card total" in combined)
        ) or ("detail statement" in combined and "card account" in combined)
        return has_ubs and has_cc_markers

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

            page1_words = pdf.pages[0].extract_words(
                x_tolerance_ratio=_WORD_X_TOLERANCE_RATIO
            )
            if not page1_words:
                raise StatementParseError(
                    "No readable text found in the uploaded PDF.",
                    code="SCANNED_PDF_NOT_SUPPORTED",
                )

            account_holder, currency, page1_card_total_sum = _extract_page1_metadata(page1_words)

            all_rows: list[_ParsedCcRow] = []
            current_card_running_total = Decimal("0.00")
            verified_card_totals: list[Decimal] = []
            last_carried_forward_to: Decimal | None = None
            in_detail_section = False

            for page_idx, page in enumerate(pdf.pages):
                words = (
                    page1_words
                    if page_idx == 0
                    else page.extract_words(x_tolerance_ratio=_WORD_X_TOLERANCE_RATIO)
                )
                if not words:
                    continue

                page_text_lower = " ".join(
                    _line_text(line) for line in _group_words_into_lines(words)
                ).lower()

                # Page 1 is the Billing statement summary (not the Detail statement)
                if page_idx == 0 and "billing statement" in page_text_lower:
                    if "detail statement" not in page_text_lower:
                        continue

                # Skip informational pages (e.g., FX surcharge notice) and QR-bill receipt page
                if (
                    "payment part" in page_text_lower
                    and "acceptance point" in page_text_lower
                ) or "foreign currency conversion" in page_text_lower:
                    continue

                header_info = _detect_cc_table_header(words)
                if header_info is None:
                    continue

                bounds, header_bottom, header_currency = header_info
                if currency is None and header_currency is not None:
                    currency = header_currency

                if "detail statement" in page_text_lower or in_detail_section:
                    in_detail_section = True
                else:
                    # Only parse pages belonging to the Detail statement table
                    continue

                body_top = header_bottom + 1.0
                body_bottom = float(page.height) - 25.0
                body_words = [
                    w
                    for w in words
                    if body_top <= (float(w["top"]) + float(w["bottom"])) / 2.0 <= body_bottom
                ]
                if not body_words:
                    continue

                dividers = _extract_horizontal_dividers(page, body_top, body_bottom)
                if dividers:
                    raw_bands = _slice_bands_by_dividers(
                        body_words, dividers, body_top, body_bottom
                    )
                    bands: list[list[dict[str, Any]]] = []
                    for raw_band in raw_bands:
                        bands.extend(_slice_cc_bands_by_anchors(raw_band, bounds))
                else:
                    bands = _slice_cc_bands_by_anchors(body_words, bounds)

                for band_words in bands:
                    date_words = [
                        w
                        for w in band_words
                        if float(w["x0"]) < bounds.detail_x0 - 4.0
                        and _parse_ch_date(str(w["text"])) is not None
                    ]
                    band_text_lower = " ".join(
                        _line_text(line) for line in _group_words_into_lines(band_words)
                    ).lower()

                    if not date_words:
                        # Handle carry-forward & Card total reconciliation rows
                        if "amount carried forward from" in band_text_lower:
                            carried_from = _extract_right_amount(band_words, bounds)
                            if carried_from is None:
                                raise StatementParseError(
                                    "Could not read 'Amount carried forward from' value.",
                                    code="RECONCILIATION_FAILED",
                                )
                            if (
                                last_carried_forward_to is not None
                                and carried_from != last_carried_forward_to
                            ):
                                raise StatementParseError(
                                    f"Carry-forward mismatch across pages: previous page carried "
                                    f"{last_carried_forward_to}, next page starts with "
                                    f"{carried_from}.",
                                    code="RECONCILIATION_FAILED",
                                )
                            continue

                        if "amount carried forward to" in band_text_lower:
                            carried_to = _extract_right_amount(band_words, bounds)
                            if carried_to is None:
                                raise StatementParseError(
                                    "Could not read 'Amount carried forward to' value.",
                                    code="RECONCILIATION_FAILED",
                                )
                            if current_card_running_total != carried_to:
                                raise StatementParseError(
                                    f"Page carry-forward mismatch on page {page_idx + 1}: "
                                    f"parsed sum {current_card_running_total} != {carried_to}.",
                                    code="RECONCILIATION_FAILED",
                                )
                            last_carried_forward_to = carried_to
                            continue

                        if "card total" in band_text_lower:
                            card_total = _extract_right_amount(band_words, bounds)
                            if card_total is None:
                                raise StatementParseError(
                                    "Could not read 'Card total' amount on detail statement.",
                                    code="RECONCILIATION_FAILED",
                                )
                            if current_card_running_total != card_total:
                                raise StatementParseError(
                                    f"Card total mismatch: parsed transactions sum to "
                                    f"{current_card_running_total}, statement reports "
                                    f"{card_total}.",
                                    code="RECONCILIATION_FAILED",
                                )
                            verified_card_totals.append(card_total)
                            current_card_running_total = Decimal("0.00")
                            last_carried_forward_to = None
                            continue

                        # Ignore card banner rows (e.g., "JORDAN MEYER, UBS Visa Card...")
                        continue

                    # Parse transaction row
                    date_words.sort(key=lambda w: float(w["top"]))
                    booking_date = _parse_ch_date(str(date_words[0]["text"]))
                    assert booking_date is not None

                    amount = _extract_right_amount(band_words, bounds)
                    if amount is None:
                        raise StatementParseError(
                            f"Missing billed amount for card transaction on "
                            f"{booking_date.isoformat()}.",
                            code="RECONCILIATION_FAILED",
                        )

                    # Exclude the right Amount CHF column and optional FX column (e.g. "USD 180.00")
                    fx_zone_x0 = bounds.amount_x0 - 125.0
                    detail_words = []
                    for w in band_words:
                        x0 = float(w["x0"])
                        x1 = float(w["x1"])
                        token = str(w["text"]).strip()
                        if x0 < bounds.detail_x0 - 4.0:
                            continue
                        if x1 >= bounds.amount_x1 - 24.0 and x0 >= bounds.amount_x0 - 24.0:
                            continue
                        if x0 >= fx_zone_x0 and (
                            _parse_cc_money(token) is not None
                            or (len(token) == 3 and token.isalpha() and token.isupper())
                        ):
                            continue
                        detail_words.append(w)

                    merchant, raw_type, tx_date = _parse_detail_column(detail_words, booking_date)
                    if not merchant:
                        raise StatementParseError(
                            f"Missing merchant description on {booking_date.isoformat()}.",
                            code="UNPARSEABLE_STATEMENT",
                        )

                    kind_hint: KindHint | None = "refund" if amount < Decimal("0.00") else None
                    all_rows.append(
                        _ParsedCcRow(
                            date=tx_date,
                            merchant=merchant,
                            raw_type=raw_type,
                            statement_amount=amount,
                            kind_hint=kind_hint,
                        )
                    )
                    current_card_running_total += amount

        self._reconcile(
            all_rows=all_rows,
            verified_card_totals=verified_card_totals,
            unclosed_card_total=current_card_running_total,
            page1_card_total_sum=page1_card_total_sum,
        )

        # Convert credit card sign convention (positive = charge, negative = credit)
        # into normalized RawRow convention (negative = outflow, positive = inflow)
        normalized_rows = [
            RawRow(
                date=row.date,
                merchant=row.merchant,
                signed_amount=-row.statement_amount,
                raw_type=row.raw_type,
                kind_hint=row.kind_hint,
            )
            for row in all_rows
            if row.statement_amount != Decimal("0.00")
        ]

        return ParsedStatement(
            bank_name=self.bank_name,
            account_holder=account_holder,
            currency=currency or "CHF",
            rows=normalized_rows,
        )

    def _reconcile(
        self,
        *,
        all_rows: list[_ParsedCcRow],
        verified_card_totals: list[Decimal],
        unclosed_card_total: Decimal,
        page1_card_total_sum: Decimal | None,
    ) -> None:
        if not all_rows:
            raise StatementParseError(
                "No transactions were found in the uploaded UBS credit card statement.",
                code="UNPARSEABLE_STATEMENT",
            )

        if not verified_card_totals:
            raise StatementParseError(
                f"Could not locate 'Card total' summary to verify {len(all_rows)} parsed card "
                "transactions.",
                code="RECONCILIATION_FAILED",
            )

        if unclosed_card_total != Decimal("0.00"):
            raise StatementParseError(
                "Found card transactions after the final 'Card total' line that could not be "
                "reconciled.",
                code="RECONCILIATION_FAILED",
            )

        detail_sum = sum(verified_card_totals, Decimal("0.00"))
        if page1_card_total_sum is not None and detail_sum != page1_card_total_sum:
            raise StatementParseError(
                f"Detail statement card totals ({detail_sum}) do not match Page 1 billing "
                f"summary ({page1_card_total_sum}).",
                code="RECONCILIATION_FAILED",
            )
