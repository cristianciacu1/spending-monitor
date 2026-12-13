from dataclasses import dataclass
from decimal import Decimal


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _approx_text_width(text: str, font_size: float) -> float:
    """Approximate Helvetica glyph width in points for right-aligned columns."""
    narrow = set(".,;:'!|ilI1 ")
    wide = set("MWmw@%")
    total = 0.0
    for ch in text:
        if ch in narrow:
            total += 0.28 * font_size
        elif ch in wide:
            total += 0.78 * font_size
        else:
            total += 0.54 * font_size
    return total


def _format_ch_amount(value: Decimal) -> str:
    return f"{value:,.2f}"


class _SimplePdfBuilder:
    """Minimal pure-Python vector PDF 1.4 generator for coordinate-accurate test fixtures."""

    def __init__(self, width: float = 595.28, height: float = 841.89) -> None:
        self.width = width
        self.height = height
        self._pages: list[list[str]] = []

    def new_page(self) -> None:
        self._pages.append([])

    def _y_pdf(self, top_y: float) -> float:
        return self.height - top_y

    def draw_text(
        self,
        x: float,
        top_y: float,
        text: str,
        *,
        font_size: float = 9.0,
        rgb: tuple[float, float, float] = (0.0, 0.0, 0.0),
        align_right: bool = False,
        narrow_positioned_spaces: bool = False,
    ) -> None:
        if not self._pages:
            self.new_page()
        draw_x = x - _approx_text_width(text, font_size) if align_right else x
        y = self._y_pdf(top_y)
        r, g, b = rgb
        if narrow_positioned_spaces and " " in text:
            # Emulate UBS PDF generators that position words ~2.0pt apart without space glyphs
            parts = text.split(" ")
            tj_tokens: list[str] = []
            # Negative TJ offsets shift right in 1/1000 em (-240 ~ 2.0pt at 8.5pt)
            for idx, part in enumerate(parts):
                if part:
                    tj_tokens.append(f"({_pdf_escape(part)})")
                if idx < len(parts) - 1:
                    tj_tokens.append("-240")
            tj_body = " ".join(tj_tokens)
            cmd = (
                f"BT {r:.2f} {g:.2f} {b:.2f} rg /F1 {font_size:.1f} Tf "
                f"{draw_x:.2f} {y:.2f} Td [{tj_body}] TJ ET"
            )
        else:
            cmd = (
                f"BT {r:.2f} {g:.2f} {b:.2f} rg /F1 {font_size:.1f} Tf "
                f"{draw_x:.2f} {y:.2f} Td ({_pdf_escape(text)}) Tj ET"
            )
        self._pages[-1].append(cmd)

    def draw_hline(
        self,
        top_y: float,
        x0: float = 56.0,
        x1: float = 540.0,
        gray: float = 0.75,
        width: float = 0.6,
    ) -> None:
        if not self._pages:
            self.new_page()
        y = self._y_pdf(top_y)
        cmd = f"q {gray:.2f} G {width:.2f} w {x0:.2f} {y:.2f} m {x1:.2f} {y:.2f} l S Q"
        self._pages[-1].append(cmd)

    def build(self) -> bytes:
        if not self._pages:
            self.new_page()

        objects: list[bytes] = []

        def add_obj(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        catalog_id = add_obj(b"")  # placeholder
        pages_id = add_obj(b"")  # placeholder
        font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

        page_ids: list[int] = []
        for commands in self._pages:
            stream_data = ("\n".join(commands) + "\n").encode("latin-1", errors="replace")
            content_id = add_obj(
                f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
                + stream_data
                + b"endstream"
            )
            page_id = add_obj(
                (
                    f"<< /Type /Page /Parent {pages_id} 0 R "
                    f"/MediaBox [0 0 {self.width:.2f} {self.height:.2f}] "
                    f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                    f"/Contents {content_id} 0 R >>"
                ).encode("ascii")
            )
            page_ids.append(page_id)

        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[pages_id - 1] = (
            f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
        )
        objects[catalog_id - 1] = (
            f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
        )

        out = bytearray(b"%PDF-1.4\n")
        offsets: list[int] = []
        for idx, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(obj)
            out.extend(b"\nendobj\n")

        xref_offset = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for offset in offsets:
            out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)


@dataclass(frozen=True)
class UbsFixtureRow:
    trade_date: str  # DD.MM.YYYY
    booking_date: str  # DD.MM.YYYY
    description_lines: tuple[str, ...]
    grey_subline: str | None
    signed_amount: Decimal  # negative debit, positive credit, or 0.00
    value_date: str  # DD.MM.YYYY
    balance: Decimal | None = None  # auto-computed if None


def build_ubs_statement_pdf(
    rows_newest_first: list[UbsFixtureRow],
    *,
    account_holder: str = "Alex Example",
    salutation: str = "Herr",
    currency: str = "CHF",
    opening_balance: Decimal = Decimal("0.00"),
    rows_per_first_page: int = 6,
    rows_per_next_page: int = 10,
    include_row_dividers: bool = True,
    narrow_positioned_spaces: bool = False,
    include_turnover: bool = True,
    override_tx_count: int | None = None,
    override_total_debit: Decimal | None = None,
    override_total_credit: Decimal | None = None,
    override_opening_balance: Decimal | None = None,
    override_closing_balance: Decimal | None = None,
) -> bytes:
    """
    Build a realistic multi-page UBS Switzerland 'Account transactions' PDF.

    rows_newest_first is ordered newest -> oldest (matching UBS PDF layout).
    If row.balance is None, running balances are computed automatically from
    opening_balance upward.
    """
    # Compute balances from oldest -> newest if not provided
    computed_balances: list[Decimal] = [Decimal("0.00")] * len(rows_newest_first)
    running = opening_balance
    for idx in range(len(rows_newest_first) - 1, -1, -1):
        row = rows_newest_first[idx]
        running = running + row.signed_amount
        computed_balances[idx] = row.balance if row.balance is not None else running

    closing_balance = (
        override_closing_balance
        if override_closing_balance is not None
        else (computed_balances[0] if computed_balances else opening_balance)
    )
    shown_opening = (
        override_opening_balance if override_opening_balance is not None else opening_balance
    )
    total_debit = (
        override_total_debit
        if override_total_debit is not None
        else sum(
            (r.signed_amount for r in rows_newest_first if r.signed_amount < Decimal("0.00")),
            Decimal("0.00"),
        )
    )
    total_credit = (
        override_total_credit
        if override_total_credit is not None
        else sum(
            (r.signed_amount for r in rows_newest_first if r.signed_amount > Decimal("0.00")),
            Decimal("0.00"),
        )
    )
    shown_tx_count = (
        override_tx_count if override_tx_count is not None else len(rows_newest_first)
    )

    # Column geometry modeled directly after UBS A4 layout
    x_date = 56.0
    x_desc = 126.0
    x_debit_right = 334.0
    x_credit_right = 396.0
    x_val_date = 416.0
    x_balance_right = 540.0

    # Paginate rows
    pages_rows: list[list[tuple[UbsFixtureRow, Decimal]]] = []
    paired = list(zip(rows_newest_first, computed_balances, strict=True))
    if paired:
        pages_rows.append(paired[:rows_per_first_page])
        idx = rows_per_first_page
        while idx < len(paired):
            pages_rows.append(paired[idx : idx + rows_per_next_page])
            idx += rows_per_next_page
    else:
        pages_rows.append([])

    total_pages = len(pages_rows)
    pdf = _SimplePdfBuilder()

    def draw_letterhead(page_num: int) -> None:
        pdf.draw_text(56.0, 48.0, "UBS", font_size=18.0)
        pdf.draw_text(335.0, 40.0, "UBS Switzerland AG", font_size=8.5)
        pdf.draw_text(335.0, 51.0, "PO Box, CH-8098 Zurich", font_size=8.5)
        pdf.draw_text(335.0, 62.0, "www.ubs.com", font_size=8.5)
        pdf.draw_text(335.0, 73.0, "For all your questions: ubs.com/help", font_size=8.5)
        pdf.draw_text(
            165.0,
            808.0,
            "Displayed in Assets online on 30.11.2026 10.00.00 CET",
            font_size=8.0,
        )
        pdf.draw_text(
            540.0,
            808.0,
            f"Page {page_num}/{total_pages}",
            font_size=8.0,
            align_right=True,
        )

    for page_idx, page_items in enumerate(pages_rows):
        pdf.new_page()
        draw_letterhead(page_idx + 1)

        if page_idx == 0:
            # Recipient address block
            y_addr = 122.0
            if salutation:
                pdf.draw_text(56.0, y_addr, salutation, font_size=9.0)
                y_addr += 12.0
            pdf.draw_text(56.0, y_addr, account_holder, font_size=9.0)
            pdf.draw_text(56.0, y_addr + 12.0, "Musterstrasse 10", font_size=9.0)
            pdf.draw_text(56.0, y_addr + 24.0, "8000 Zurich", font_size=9.0)

            # Account summary
            pdf.draw_text(56.0, 196.0, "UBS Personal Account", font_size=9.5)
            pdf.draw_text(56.0, 210.0, "IBAN CH93 0076 2011 6238 5295 7", font_size=9.0)
            pdf.draw_text(56.0, 224.0, "BIC UBSWCHZH80A", font_size=9.0)
            pdf.draw_text(
                x_balance_right,
                196.0,
                f"{currency} {_format_ch_amount(closing_balance)}",
                font_size=10.0,
                align_right=True,
            )
            pdf.draw_text(
                x_balance_right,
                212.0,
                "Current balance",
                font_size=8.5,
                align_right=True,
            )
            pdf.draw_text(56.0, 286.0, "Account transactions", font_size=14.0)
            pdf.draw_text(56.0, 310.0, "Filter criteria", font_size=8.5)
            pdf.draw_text(56.0, 324.0, "Booking amount: All", font_size=8.5)

            # Table header
            pdf.draw_hline(346.0, gray=0.25, width=0.8)
            pdf.draw_text(x_date, 358.0, "Trade date", font_size=8.5)
            pdf.draw_text(x_date, 370.0, "Booking date", font_size=8.5)
            pdf.draw_text(x_desc, 370.0, "Description", font_size=8.5)
            pdf.draw_text(x_debit_right, 370.0, "Debit", font_size=8.5, align_right=True)
            pdf.draw_text(x_credit_right, 370.0, "Credit", font_size=8.5, align_right=True)
            pdf.draw_text(x_val_date, 370.0, "Value date", font_size=8.5)
            pdf.draw_text(x_balance_right, 370.0, "Balance", font_size=8.5, align_right=True)
            pdf.draw_hline(378.0, gray=0.25, width=0.8)

            # Closing balance row
            pdf.draw_text(
                x_desc,
                392.0,
                "Closing balance",
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            pdf.draw_text(
                x_balance_right,
                392.0,
                _format_ch_amount(closing_balance),
                font_size=8.5,
                align_right=True,
            )
            if include_row_dividers:
                pdf.draw_hline(400.0)
            y_cursor = 414.0
        else:
            y_cursor = 140.0

        # Transaction rows
        for row, bal in page_items:
            pdf.draw_text(x_date, y_cursor, row.trade_date, font_size=8.5)
            pdf.draw_text(x_date, y_cursor + 11.0, row.booking_date, font_size=8.5)

            desc_y = y_cursor
            for line in row.description_lines:
                pdf.draw_text(
                    x_desc,
                    desc_y,
                    line,
                    font_size=8.5,
                    narrow_positioned_spaces=narrow_positioned_spaces,
                )
                desc_y += 11.0
            if row.grey_subline:
                pdf.draw_text(
                    x_desc,
                    desc_y + 2.0,
                    row.grey_subline,
                    font_size=7.5,
                    rgb=(0.55, 0.55, 0.55),
                    narrow_positioned_spaces=narrow_positioned_spaces,
                )
                desc_y += 12.0

            if row.signed_amount < Decimal("0.00"):
                pdf.draw_text(
                    x_debit_right,
                    y_cursor,
                    _format_ch_amount(row.signed_amount),
                    font_size=8.5,
                    rgb=(0.75, 0.15, 0.15),
                    align_right=True,
                )
            elif row.signed_amount > Decimal("0.00"):
                pdf.draw_text(
                    x_credit_right,
                    y_cursor,
                    _format_ch_amount(row.signed_amount),
                    font_size=8.5,
                    align_right=True,
                )
            else:
                pdf.draw_text(
                    x_debit_right,
                    y_cursor,
                    "0.00",
                    font_size=8.5,
                    align_right=True,
                )

            pdf.draw_text(x_val_date, y_cursor, row.value_date, font_size=8.5)
            pdf.draw_text(
                x_balance_right,
                y_cursor,
                _format_ch_amount(bal),
                font_size=8.5,
                align_right=True,
            )

            row_bottom = max(y_cursor + 20.0, desc_y + 4.0)
            if include_row_dividers:
                pdf.draw_hline(row_bottom)
            y_cursor = row_bottom + 14.0

        # Footer summary on last page
        if page_idx == total_pages - 1:
            pdf.draw_text(
                x_desc,
                y_cursor,
                "Opening balance",
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            pdf.draw_text(
                x_balance_right,
                y_cursor,
                _format_ch_amount(shown_opening),
                font_size=8.5,
                align_right=True,
            )
            if include_row_dividers:
                pdf.draw_hline(y_cursor + 8.0)
            y_cursor += 22.0

            if include_turnover:
                pdf.draw_text(x_desc, y_cursor, "Turnover", font_size=8.5)
                pdf.draw_text(
                    x_desc,
                    y_cursor + 11.0,
                    f"({shown_tx_count} transactions 31.07.2026 -",
                    font_size=8.0,
                )
                pdf.draw_text(x_desc, y_cursor + 22.0, "30.11.2026)", font_size=8.0)
                pdf.draw_text(
                    x_debit_right,
                    y_cursor,
                    _format_ch_amount(total_debit),
                    font_size=8.5,
                    rgb=(0.75, 0.15, 0.15),
                    align_right=True,
                )
                pdf.draw_text(
                    x_debit_right,
                    y_cursor + 11.0,
                    "Total debit",
                    font_size=8.0,
                    align_right=True,
                )
                pdf.draw_text(
                    x_credit_right,
                    y_cursor,
                    _format_ch_amount(total_credit),
                    font_size=8.5,
                    align_right=True,
                )
                pdf.draw_text(
                    x_credit_right,
                    y_cursor + 11.0,
                    "Total credit",
                    font_size=8.0,
                    align_right=True,
                )
                pdf.draw_hline(y_cursor + 30.0)
                y_cursor += 46.0

            pdf.draw_text(
                56.0,
                y_cursor,
                "This printout is for information only and must not be used for official purposes.",
                font_size=7.5,
            )

    return pdf.build()


def build_blank_scanned_pdf() -> bytes:
    """Valid PDF with zero extractable text (simulates an image-only scanned PDF)."""
    pdf = _SimplePdfBuilder()
    pdf.new_page()
    pdf.draw_hline(100.0)
    return pdf.build()


def build_other_bank_pdf() -> bytes:
    """Valid digital PDF from an unsupported bank."""
    pdf = _SimplePdfBuilder()
    pdf.new_page()
    pdf.draw_text(56.0, 60.0, "N26 Bank GmbH", font_size=14.0)
    pdf.draw_text(56.0, 90.0, "Monthly Statement November 2026", font_size=10.0)
    return pdf.build()


@dataclass(frozen=True)
class UbsCcFixtureRow:
    booking_date: str  # DD.MM.YYYY
    merchant: str
    mcc_label: str | None  # e.g. "Grocery stores" (None for surcharge rows)
    tx_date: str  # DD.MM.YYYY
    amount: Decimal  # positive = charge, negative = credit/refund
    fx_currency: str | None = None
    fx_amount: Decimal | None = None
    extra_lines: tuple[str, ...] = ()


def build_ubs_credit_card_pdf(
    rows_chronological: list[UbsCcFixtureRow],
    *,
    account_holder: str = "JORDAN MEYER",
    currency: str = "CHF",
    rows_per_detail_page: int = 5,
    narrow_positioned_spaces: bool = False,
    include_row_dividers: bool = True,
    override_carry_forward_to: Decimal | None = None,
    override_card_total: Decimal | None = None,
    override_page1_card_total: Decimal | None = None,
    include_info_and_qr_pages: bool = True,
) -> bytes:
    """
    Build a realistic 5-page UBS Switzerland Credit Card Billing Statement PDF:
      - Page 1: Billing statement CHF summary
      - Pages 2..K: Detail statement with carry-forward and Card total
      - Optional trailing FX info page + QR-bill receipt page
    """
    detail_pages: list[list[UbsCcFixtureRow]] = []
    if rows_chronological:
        for start in range(0, len(rows_chronological), rows_per_detail_page):
            detail_pages.append(rows_chronological[start : start + rows_per_detail_page])
    else:
        detail_pages.append([])

    actual_total = sum((r.amount for r in rows_chronological), Decimal("0.00"))
    shown_card_total = override_card_total if override_card_total is not None else actual_total
    shown_p1_total = (
        override_page1_card_total if override_page1_card_total is not None else shown_card_total
    )

    total_pages = 1 + len(detail_pages) + (2 if include_info_and_qr_pages else 0)
    pdf = _SimplePdfBuilder()

    x_date = 56.0
    x_detail = 135.0
    x_fx_ccy = 385.0
    x_fx_amt_right = 468.0
    x_amt_right = 540.0

    def draw_cc_letterhead(page_num: int) -> None:
        pdf.draw_text(56.0, 48.0, "UBS", font_size=18.0)
        pdf.draw_text(
            395.0,
            40.0,
            "UBS Switzerland AG",
            font_size=8.5,
            narrow_positioned_spaces=narrow_positioned_spaces,
        )
        pdf.draw_text(395.0, 51.0, "Flughofstrasse 35", font_size=8.0)
        pdf.draw_text(395.0, 61.0, "P.O. Box", font_size=8.0)
        pdf.draw_text(395.0, 71.0, "8152 Glattbrugg", font_size=8.0)
        pdf.draw_text(395.0, 86.0, "Tel. +41-44-828 31 31", font_size=8.0)
        pdf.draw_text(395.0, 102.0, "Questions and answers", font_size=8.0)
        pdf.draw_text(395.0, 112.0, "ubs.com/help", font_size=8.0)
        if page_num > 1:
            pdf.draw_text(
                85.0,
                132.0,
                account_holder,
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            pdf.draw_text(
                85.0,
                143.0,
                "Card account 0000 0000 1234 5678",
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            pdf.draw_text(395.0, 132.0, "Date of invoice", font_size=8.0)
            pdf.draw_text(480.0, 132.0, "09.12.2026", font_size=8.0)
            pdf.draw_text(395.0, 143.0, "Page", font_size=8.0)
            pdf.draw_text(480.0, 143.0, f"{page_num} of {total_pages}", font_size=8.0)

    # --- Page 1: Billing statement summary ---
    pdf.new_page()
    draw_cc_letterhead(1)
    pdf.draw_text(85.0, 125.0, "MS", font_size=9.0)
    pdf.draw_text(
        85.0,
        138.0,
        account_holder,
        font_size=9.0,
        narrow_positioned_spaces=narrow_positioned_spaces,
    )
    pdf.draw_text(85.0, 151.0, "MUSTERSTRASSE 10", font_size=9.0)
    pdf.draw_text(85.0, 164.0, "8000 ZUERICH", font_size=9.0)

    pdf.draw_text(395.0, 130.0, "Card account", font_size=8.0)
    pdf.draw_text(480.0, 130.0, "0000 0000 1234 5678", font_size=8.0)
    pdf.draw_text(395.0, 141.0, "Account limit", font_size=8.0)
    pdf.draw_text(480.0, 141.0, f"{currency} 5'000", font_size=8.0)
    pdf.draw_text(395.0, 152.0, "Account holder", font_size=8.0)
    pdf.draw_text(
        480.0,
        152.0,
        account_holder,
        font_size=8.0,
        narrow_positioned_spaces=narrow_positioned_spaces,
    )
    pdf.draw_text(395.0, 163.0, "Billing period", font_size=8.0)
    pdf.draw_text(480.0, 163.0, "10.11.2026 - 09.12.2026", font_size=8.0)
    pdf.draw_text(395.0, 174.0, "Date of invoice", font_size=8.0)
    pdf.draw_text(480.0, 174.0, "09.12.2026", font_size=8.0)
    pdf.draw_text(395.0, 185.0, "Page", font_size=8.0)
    pdf.draw_text(480.0, 185.0, f"1 of {total_pages}", font_size=8.0)

    pdf.draw_text(
        56.0,
        245.0,
        f"Billing statement {currency}",
        font_size=16.0,
        narrow_positioned_spaces=narrow_positioned_spaces,
    )
    pdf.draw_text(
        x_date,
        290.0,
        "Booking date",
        font_size=8.5,
        narrow_positioned_spaces=narrow_positioned_spaces,
    )
    pdf.draw_text(x_detail, 290.0, "Detail", font_size=8.5)
    pdf.draw_text(
        x_amt_right,
        290.0,
        f"Amount {currency}",
        font_size=8.5,
        align_right=True,
        narrow_positioned_spaces=narrow_positioned_spaces,
    )
    pdf.draw_hline(296.0)
    pdf.draw_text(x_date, 310.0, "10.11.2026", font_size=8.5)
    pdf.draw_text(
        x_detail,
        310.0,
        "Amount of last statement",
        font_size=8.5,
        narrow_positioned_spaces=narrow_positioned_spaces,
    )
    pdf.draw_text(x_amt_right, 310.0, "0.00", font_size=8.5, align_right=True)
    pdf.draw_text(x_date, 326.0, "09.12.2026", font_size=8.5)
    pdf.draw_text(
        x_detail,
        326.0,
        f"Card total {account_holder}, UBS Visa Card Classic",
        font_size=8.5,
        narrow_positioned_spaces=narrow_positioned_spaces,
    )
    pdf.draw_text(
        x_amt_right,
        326.0,
        _format_ch_amount(shown_p1_total),
        font_size=8.5,
        align_right=True,
    )
    pdf.draw_text(x_date, 342.0, "09.12.2026", font_size=8.5)
    pdf.draw_text(x_detail, 342.0, "Statement amount", font_size=8.5)
    pdf.draw_text(
        x_amt_right,
        342.0,
        _format_ch_amount(shown_p1_total),
        font_size=8.5,
        align_right=True,
    )

    # --- Pages 2..K: Detail statement ---
    running_sum = Decimal("0.00")
    for idx, page_rows in enumerate(detail_pages):
        page_num = 2 + idx
        pdf.new_page()
        draw_cc_letterhead(page_num)

        if idx == 0:
            pdf.draw_text(
                56.0,
                178.0,
                "Detail statement",
                font_size=16.0,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            header_y = 206.0
        else:
            header_y = 172.0

        pdf.draw_hline(header_y - 12.0)
        pdf.draw_text(
            x_date,
            header_y,
            "Booking date",
            font_size=8.5,
            narrow_positioned_spaces=narrow_positioned_spaces,
        )
        pdf.draw_text(x_detail, header_y, "Detail", font_size=8.5)
        pdf.draw_text(
            x_amt_right,
            header_y,
            f"Amount {currency}",
            font_size=8.5,
            align_right=True,
            narrow_positioned_spaces=narrow_positioned_spaces,
        )
        pdf.draw_hline(header_y + 6.0)
        y_cursor = header_y + 22.0

        if idx == 0:
            pdf.draw_text(
                x_detail,
                y_cursor,
                f"{account_holder}, UBS Visa Card Classic, 4000 00XX XXXX 0000",
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            if include_row_dividers:
                pdf.draw_hline(y_cursor + 10.0)
            y_cursor += 24.0
        else:
            pdf.draw_text(
                x_detail,
                y_cursor,
                f"Amount carried forward from page {page_num - 1}",
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            pdf.draw_text(
                x_amt_right,
                y_cursor,
                _format_ch_amount(running_sum),
                font_size=8.5,
                align_right=True,
            )
            if include_row_dividers:
                pdf.draw_hline(y_cursor + 8.0)
            y_cursor += 22.0

        for row in page_rows:
            pdf.draw_text(x_date, y_cursor, row.booking_date, font_size=8.5)
            pdf.draw_text(
                x_detail,
                y_cursor,
                row.merchant,
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            if row.fx_currency and row.fx_amount is not None:
                pdf.draw_text(x_fx_ccy, y_cursor, row.fx_currency, font_size=8.5)
                pdf.draw_text(
                    x_fx_amt_right,
                    y_cursor,
                    _format_ch_amount(row.fx_amount),
                    font_size=8.5,
                    align_right=True,
                )
            pdf.draw_text(
                x_amt_right,
                y_cursor,
                _format_ch_amount(row.amount),
                font_size=8.5,
                align_right=True,
            )

            sub_y = y_cursor + 11.0
            if row.mcc_label:
                pdf.draw_text(
                    x_detail,
                    sub_y,
                    row.mcc_label,
                    font_size=8.0,
                    narrow_positioned_spaces=narrow_positioned_spaces,
                )
                sub_y += 11.0
            pdf.draw_text(x_detail, sub_y, row.tx_date, font_size=8.0)
            sub_y += 11.0
            for extra in row.extra_lines:
                pdf.draw_text(
                    x_detail,
                    sub_y,
                    extra,
                    font_size=8.0,
                    narrow_positioned_spaces=narrow_positioned_spaces,
                )
                sub_y += 11.0

            running_sum += row.amount
            row_bottom = sub_y + 2.0
            if include_row_dividers:
                pdf.draw_hline(row_bottom)
            y_cursor = row_bottom + 14.0

        if idx < len(detail_pages) - 1:
            carried_to = (
                override_carry_forward_to
                if override_carry_forward_to is not None
                else running_sum
            )
            pdf.draw_text(
                x_detail,
                y_cursor,
                f"Amount carried forward to page {page_num + 1}",
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            pdf.draw_text(
                x_amt_right,
                y_cursor,
                _format_ch_amount(carried_to),
                font_size=8.5,
                align_right=True,
            )
            if include_row_dividers:
                pdf.draw_hline(y_cursor + 8.0)
        else:
            pdf.draw_text(
                x_detail,
                y_cursor,
                "Card total",
                font_size=8.5,
                narrow_positioned_spaces=narrow_positioned_spaces,
            )
            pdf.draw_text(
                x_amt_right,
                y_cursor,
                _format_ch_amount(shown_card_total),
                font_size=8.5,
                align_right=True,
            )
            if include_row_dividers:
                pdf.draw_hline(y_cursor + 8.0)

    if include_info_and_qr_pages:
        # Page N-1: FX conversion info page
        pdf.new_page()
        draw_cc_letterhead(total_pages - 1)
        pdf.draw_text(
            56.0,
            180.0,
            "Foreign currency conversion and surcharge for transactions abroad",
            font_size=9.5,
            narrow_positioned_spaces=narrow_positioned_spaces,
        )
        pdf.draw_text(
            56.0,
            196.0,
            "A surcharge of 1.75% is also charged for foreign currency transactions.",
            font_size=8.5,
        )

        # Page N: QR-bill receipt
        pdf.new_page()
        pdf.draw_text(56.0, 560.0, "Receipt", font_size=11.0)
        pdf.draw_text(210.0, 560.0, "Payment part", font_size=11.0)
        pdf.draw_text(130.0, 760.0, "Acceptance point", font_size=7.5)

    return pdf.build()
