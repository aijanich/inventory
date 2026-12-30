from decimal import Decimal

from django.utils import timezone
from xlsxwriter import Workbook


def write_transaction_excel(output, transactions, payments, client_name, period):
    with Workbook(output, {"strings_to_formulas": False, "strings_to_urls": False}) as book:
        products = book.add_worksheet("Tovarlar")
        receipts = book.add_worksheet("Tolovlar")

        def style(**options):
            return book.add_format({"font_name": "Calibri", "font_size": 11,
                                    "font_color": "#183440", "valign": "vcenter", **options})

        title = style(bold=True, font_size=18)
        label = style(bold=True, font_color="#086B63")
        meta = style(align="right", font_color="#526B77")
        client_style = style(bold=True, text_wrap=True, font_color="#086B63")
        header = style(bold=True, bg_color="#086B63", font_color="white")
        number = "#,##0.00"
        total = dict(bold=True, bg_color="#DCF2EC", top=1, top_color="#086B63")
        total_num = style(**total, num_format=number)
        bands = []
        for color in ("#FFFFFF", "#F3F8F9"):
            base = dict(bg_color=color, border=1, border_color="#D3E1E5")
            bands.append((style(**base, num_format="dd.mm.yyyy", align="center"),
                          style(**base, text_wrap=True),
                          style(**base, num_format=number, align="right")))

        generated = timezone.localtime().strftime("Yaratilgan: %d.%m.%Y  %H:%M")

        def setup(sheet, widths, heading):
            sheet.hide_gridlines(2)
            sheet.set_landscape()
            sheet.set_paper(9)
            sheet.fit_to_pages(1, 0)
            sheet.repeat_rows(0, 3)
            sheet.set_footer("&LInventar tizimi&RSahifa &P / &N")
            sheet.freeze_panes(4, 0)
            sheet.set_tab_color("#086B63")
            for col, width in enumerate(widths):
                sheet.set_column(col, col, width)
            for row, height in enumerate([21, 30, 22 + 16 * (len(client_name) // 25), 26]):
                sheet.set_row(row, height)
            sheet.merge_range("A1:B1", "INVENTAR TIZIMI", label)
            sheet.merge_range("C1:D1", generated, meta)
            sheet.merge_range("A2:D2", heading, title)
            sheet.merge_range("A3:B3", f"Mijoz: {client_name}", client_style)
            sheet.merge_range("C3:D3", f"Davr: {period}", meta)

        def finish(sheet, row, headers, name, totals):
            last = len(headers) - 1
            if row == 4:
                sheet.write_row(3, 0, headers, header)
                sheet.merge_range(4, 0, 4, last, "Ma'lumot topilmadi", style(align="center"))
                return
            sheet.add_table(3, 0, row - 1, last, {
                "name": name,
                "style": None,
                "columns": [{"header": field, "header_format": header} for field in headers],
            })
            sheet.set_row(row, 26)
            sheet.merge_range(row, 0, row, min(totals) - 1, "Jami", style(**total))
            for col in range(min(totals), last + 1):
                if col in totals:
                    formula = f"=SUBTOTAL(109,{name}[{headers[col]}])"
                    sheet.write_formula(row, col, formula, total_num, float(totals[col]))
                else:
                    sheet.write_blank(row, col, None, total_num)

        setup(products, [16, 23, 38, 20, 21, 22, 24], "Tovarlar hisoboti")
        quantity = amount = paid = Decimal("0")
        row = 4
        for item in transactions:
            date_fmt, text_fmt, num_fmt = bands[row % 2]
            products.write_datetime(row, 0, item.date, date_fmt)
            products.write_row(row, 1, [str(item.client), item.product.name, str(item.color or "-")], text_fmt)
            products.write_row(row, 4, [item.quantity, item.price, item.total_amount], num_fmt)
            quantity += item.quantity
            amount += item.total_amount or 0
            row += 1
        finish(products, row, ["Sana", "Mijoz", "Tovar", "Rang", "Soni", "Narxi", "Summasi"],
               "TovarlarHisoboti", {4: quantity, 6: amount})
        product_total = f"=G{row + 1}" if row > 4 else "=0"

        setup(receipts, [16, 28, 65, 24], "To‘lovlar hisoboti")
        row = 4
        for payment in payments:
            date_fmt, text_fmt, num_fmt = bands[row % 2]
            receipts.write_datetime(row, 0, payment.date, date_fmt)
            receipts.write_row(row, 1, [str(payment.client), payment.note or "-"], text_fmt)
            receipts.write_number(row, 3, payment.amount, num_fmt)
            paid += payment.amount
            row += 1
        finish(receipts, row, ["Sana", "Mijoz", "Izoh", "Summasi"], "TolovlarHisoboti", {3: paid})
        payment_total = f"=Tolovlar!D{row + 1}" if row > 4 else "=0"

        products.write_row("E1", ["Jami tovar", "Jami to‘lov", "Balans"], header)
        products.write_formula("E2", product_total, total_num, float(amount))
        products.write_formula("F2", payment_total, total_num, float(paid))
        products.write_formula("G2", "=E2-F2", style(**total, num_format=number, font_size=13),
                               float(amount - paid))
