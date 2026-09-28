"""Small PDF documents (receipts and reports) with fpdf2's built-in fonts.

Built-in fonts are Latin-1 only, so amounts are written "INR 199.00" and any text is made
Latin-1 safe before it's drawn.
"""

from collections.abc import Sequence
from datetime import datetime

from fpdf import FPDF

LEAF = (31, 81, 53)
INK = (22, 32, 28)
MUTED = (91, 102, 100)


# Typographic characters that built-in fonts can't draw, by code point.
_ASCII = str.maketrans(
    {
        0x2013: "-",
        0x2014: "-",
        0x2212: "-",
        0x2018: "'",
        0x2019: "'",
        0x201C: '"',
        0x201D: '"',
        0x2026: "...",
        0x00D7: "x",
        0x20B9: "INR ",
    }
)


def safe(text: object) -> str:
    return str(text).translate(_ASCII).encode("latin-1", "replace").decode("latin-1")


def money(minor: int, currency: str) -> str:
    return f"{currency} {minor / 100:,.2f}"


class Document(FPDF):
    def __init__(self, title: str) -> None:
        super().__init__(format="A4")
        self.doc_title = title
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(18, 18, 18)
        self.add_page()
        self.set_font("Helvetica", "B", 18)
        self.set_text_color(*LEAF)
        self.cell(0, 10, "FitTrack AI", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(*INK)
        self.cell(0, 8, safe(title), new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, safe(f"{self.doc_title}  |  page {self.page_no()}"), align="C")

    def heading(self, text: str) -> None:
        self.ln(3)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(*INK)
        self.cell(0, 8, safe(text), new_x="LMARGIN", new_y="NEXT")

    def para(self, text: str, *, muted: bool = False, size: int = 10) -> None:
        self.set_font("Helvetica", "", size)
        self.set_text_color(*(MUTED if muted else INK))
        self.multi_cell(0, 5, safe(text), new_x="LMARGIN", new_y="NEXT")

    def pairs(self, rows: Sequence[tuple[str, str]]) -> None:
        for label, value in rows:
            self.set_font("Helvetica", "", 10)
            self.set_text_color(*MUTED)
            self.cell(55, 6, safe(label))
            self.set_text_color(*INK)
            self.cell(0, 6, safe(value), new_x="LMARGIN", new_y="NEXT")

    def grid(
        self, header: Sequence[str], rows: Sequence[Sequence[object]], widths: Sequence[float]
    ) -> None:
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(*INK)
        self.set_fill_color(227, 238, 231)
        for text, w in zip(header, widths, strict=True):
            self.cell(w, 7, safe(text), border=0, fill=True)
        self.ln()
        self.set_font("Helvetica", "", 9)
        for row in rows:
            for value, w in zip(row, widths, strict=True):
                self.cell(w, 6, safe("-" if value is None else value))
            self.ln()

    def bytes(self) -> bytes:
        return bytes(self.output())


def receipt_pdf(
    *,
    number: str,
    issued_at: datetime,
    customer_name: str | None,
    customer_email: str,
    description: str,
    amount_minor: int,
    currency: str,
    method: str | None,
    provider_payment_id: str,
) -> bytes:
    doc = Document("Payment receipt")
    doc.pairs(
        [
            ("Receipt number", number),
            ("Date", issued_at.strftime("%d %B %Y")),
            ("Billed to", f"{customer_name or ''} <{customer_email}>".strip()),
            ("Payment method", (method or "online").upper()),
            ("Payment reference", provider_payment_id),
        ]
    )
    doc.heading("Items")
    doc.grid(["Description", "Amount"], [[description, money(amount_minor, currency)]], [120, 54])
    doc.ln(2)
    doc.set_font("Helvetica", "B", 11)
    doc.cell(120, 8, "Total paid")
    doc.cell(54, 8, safe(money(amount_minor, currency)), new_x="LMARGIN", new_y="NEXT")
    doc.ln(4)
    doc.para(
        "This is a receipt for a payment made to FitTrack AI. It is not a GST tax invoice.",
        muted=True,
        size=9,
    )
    return doc.bytes()
