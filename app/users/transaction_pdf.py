from decimal import Decimal
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, TableStyle


TEAL = HexColor("#086B63")
INK = HexColor("#183440")
MUTED = HexColor("#526B77")
RULE = HexColor("#D3E1E5")
TITLE = "Tovarlar va to‘lovlar hisoboti"
CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12, textColor=INK)


def number(value):
    return f"{value:,.2f}" if value is not None else "-"


def text_cell(value):
    return Paragraph(escape(str(value)), CELL)


def report_table(rows, widths, numeric_start, total):
    style = TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (numeric_start, 0), (-1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, HexColor("#F3F8F9")]),
        ("GRID", (0, 1), (-1, -1), 0.4, RULE),
    ])
    if len(rows) > 1:
        rows.append(total)
        style.add("SPAN", (0, -1), (numeric_start - 1, -1))

        style.add("BACKGROUND", (0, -1), (-1, -1), HexColor("#DCF2EC"))
        style.add("LINEABOVE", (0, -1), (-1, -1), 1, TEAL)
        style.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    else:
        rows.append(["Ma'lumot topilmadi"] + [""] * (len(widths) - 1))
        style.add("SPAN", (0, 1), (-1, 1))
        style.add("ALIGN", (0, 1), (-1, 1), "CENTER")

    return LongTable(rows, colWidths=widths, repeatRows=1, splitInRow=1, style=style)


def write_transaction_pdf(output, transactions, payments, client_name, period):
    client_line = Paragraph(f"<b>Mijoz:</b> {escape(client_name)}", CELL)
    _, client_height = client_line.wrap(510, 100)
    header_extra = client_height + 8
    doc = SimpleDocTemplate(
        output, pagesize=landscape(A4), title=TITLE, author="Inventar tizimi",
        leftMargin=26, rightMargin=26, topMargin=111 + header_extra, bottomMargin=44,
    )
    generated = timezone.localtime().strftime("%d.%m.%Y  %H:%M")
    rows = [["Sana", "Mijoz", "Tovar", "Rang", "Soni", "Narxi", "Summasi"]]
    quantity = amount = Decimal("0")
    for item in transactions:
        rows.append([
            item.date.strftime("%d.%m.%Y"), text_cell(item.client),
            text_cell(item.product.name), text_cell(item.color or "-"),
            number(item.quantity), number(item.price), number(item.total_amount),
        ])
        quantity += item.quantity
        amount += item.total_amount or 0

    count = len(rows) - 1
    payment_rows = [["Sana", "Mijoz", "Izoh", "To‘lov summasi"]]
    paid = Decimal("0")
    for payment in payments:
        payment_rows.append([
            payment.date.strftime("%d.%m.%Y"), text_cell(payment.client),
            text_cell(payment.note or "-"), number(payment.amount),
        ])
        paid += payment.amount
    payment_count = len(payment_rows) - 1
    balance = amount - paid

    def draw_page(canvas, document):
        width, height = document.pagesize
        left, right = document.leftMargin + 6, width - document.rightMargin - 6
        canvas.saveState()
        canvas.setFillColor(white)
        canvas.rect(0, 0, width, height, stroke=0, fill=1)
        canvas.setFillColor(TEAL)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(left, height - 33, "INVENTAR TIZIMI")
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 21)
        canvas.drawString(left, height - 59, TITLE)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawRightString(right, height - 38, f"{count} ta tovar  /  {payment_count} ta to‘lov")
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(right, height - 57, f"Yaratilgan: {generated}")
        client_line.drawOn(canvas, left, height - 68 - client_height)
        canvas.drawRightString(right, height - 77, f"Davr: {period}")
        gap = 8
        box = (right - left - 2 * gap) / 3
        for index, (label, value) in enumerate([
            ("Jami tovar", amount), ("Jami to‘lov", paid), ("Balans", balance),
        ]):
            x = left + index * (box + gap)
            canvas.setFillColor(TEAL if index == 2 else HexColor("#EAF3F4"))
            canvas.roundRect(x, height - 101 - header_extra, box, 29, 4, stroke=0, fill=1)
            canvas.setFillColor(white if index == 2 else INK)
            canvas.setFont("Helvetica", 10)
            canvas.drawString(x + 10, height - 90 - header_extra, label)
            canvas.setFont("Helvetica-Bold", 12)
            canvas.drawRightString(x + box - 10, height - 90 - header_extra, number(value))
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(MUTED)
        canvas.setStrokeColor(RULE)
        canvas.line(left, 37, right, 37)
        canvas.drawString(left, 21, "Inventar tizimi   /   " + TITLE)
        canvas.drawRightString(right, 21, f"Sahifa {document.page}")
        canvas.restoreState()

    # SimpleDocTemplate adds 6 pt of frame padding on each side.
    widths = [65, 104, None, 90, 86, 112, 124]
    widths[2] = doc.width - 12 - sum(w for w in widths if w)
    heading = ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=12,
                             leading=15, spaceBefore=14, spaceAfter=6, keepWithNext=True, textColor=INK)
    story = [
        Paragraph("Tovarlar", heading),
        report_table(rows, widths, 4, ["Jami", "", "", "", number(quantity), "", number(amount)]),
        Paragraph("To‘lovlar", heading),
        report_table(payment_rows, [65, 150, doc.width - 351, 124], 3,
                     ["Jami", "", "", number(paid)]),
    ]
    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
