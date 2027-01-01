from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from app.acting import ACTING_USER_SESSION_KEY, acting_context, get_effective_user
from colors.models import Color
from orders.models import Order
from users.admin import ClientProfileAdmin
from users.models import ClientProfile
from products.models import Product
from transactions.models import Payment, ProductTransaction
from users.models import User


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user("staff", is_staff=True)
        cls.root = User.objects.create_superuser("root")
        cls.member = User.objects.create_user("member", password="Old!Pass82")
        cls.other = User.objects.create_user("other")
        cls.permission = Permission.objects.get(
            content_type__app_label="users", codename="change_user"
        )

    def select(self, user):
        response = self.client.post(reverse("admin_user_select"), {"user_id": user.pk})
        self.assertRedirects(response, reverse("client_dashboard"), fetch_redirect_response=False)

    def submit(self, target, **extra):
        return self.client.post(reverse("change_password"), {
            "target_user_id": target.pk,
            "new_password1": "New!Pass83",
            "new_password2": "New!Pass83",
            **extra,
        })

    def test_catalog_create_success_and_repeat(self):
        self.client.force_login(self.root)
        self.select(self.root)
        for kind, model in (("product", Product), ("color", Color)):
            with self.subTest(kind=kind):
                url = reverse(f"dashboard_{kind}_create")
                listing = reverse(f"dashboard_{kind}s")
                data = {"name": "Atlas", "code": "A12", "price": "1200"}
                self.assertContains(self.client.get(url), "save-once.js", count=1)
                response = self.client.post(url, data, follow=True)
                self.assertRedirects(response, listing)
                self.assertContains(response, "«Atlas» (A12) muvaffaqiyatli saqlandi.", count=1)
                self.assertNotContains(self.client.get(listing), "muvaffaqiyatli saqlandi")
                repeat = self.client.post(url, data)
                self.assertContains(repeat, "allaqachon saqlangan")
                self.assertNotContains(repeat, "muvaffaqiyatli saqlandi")
                self.assertEqual(model.objects.filter(code="A12").count(), 1)

                item = model.objects.get(code="A12")
                edit = reverse(f"dashboard_{kind}_edit", args=[item.pk])
                self.assertContains(self.client.get(edit), "data-save-once")
                response = self.client.post(edit, dict(data, name="Atlas 2"), follow=True)
                self.assertContains(response, "muvaffaqiyatli saqlandi.", count=1)
                self.assertNotContains(self.client.get(listing), "muvaffaqiyatli saqlandi")
                item.refresh_from_db()
                self.assertEqual(item.name, "Atlas 2")

    def test_dashboard_product_and_color_thumbnails(self):
        profile = ClientProfile.objects.create(user=self.member)
        product = Product.objects.create(name="Atlas", code="A", price=10, image="products/atlas.jpg")
        color = Color.objects.create(name="Oq", code="W", image="colors/oq.jpg")
        transaction = ProductTransaction.objects.create(client=profile, product=product, color=color, quantity=1)
        self.client.force_login(self.root)
        for user in (self.root, self.member):
            with self.subTest(user=user.username):
                self.select(user)
                response = self.client.get(reverse("client_dashboard"))
                for item in (product, color):
                    self.assertContains(response, f'src="{item.image.url}"', count=1)
                    self.assertContains(response, f'{item.name} rasmini kattalashtirish')
                self.assertContains(response, 'id="image-viewer"', count=1)
                self.assertContains(response, "thumbnail-hover.js", count=1)

        transaction.color = None
        transaction.save(update_fields=["color"])
        response = self.client.get(reverse("client_dashboard"))
        self.assertContains(response, "<span>-</span>")
        self.assertNotContains(response, 'class="empty-thumb"')
        self.assertContains(response, 'class="thumb-wrap"', count=1)

    def test_order_product_and_color_thumbnails(self):
        product = Product.objects.create(name="Atlas", code="A", price=10, image="products/atlas.jpg")
        color = Color.objects.create(name="Oq", code="W", image="colors/oq.jpg")
        Order.objects.create(user=self.member, product=product, color=color, count=1, sizes="XL")
        self.client.force_login(self.member)
        response = self.client.get(reverse("dashboard_orders"))
        for item in (product, color):
            self.assertContains(response, f'src="{item.image.url}"')
            self.assertContains(response, f'{item.name} rasmini kattalashtirish')
        self.assertContains(response, 'id="image-viewer"', count=1)
        self.assertContains(response, "thumbnail-hover.js", count=1)

        color.image = ""
        color.save(update_fields=["image"])
        response = self.client.get(reverse("dashboard_orders"))
        self.assertContains(response, "<span>Oq</span>")
        self.assertContains(response, 'class="thumb-wrap"', count=1)

    def test_missing_product_and_color_images_keep_empty_cells(self):
        profile = ClientProfile.objects.create(user=self.member)
        product = Product.objects.create(client=profile, name="Atlas", code="A", price=10)
        color = Color.objects.create(name="Oq", code="W")
        Order.objects.create(user=self.member, product=product, color=color, count=1, sizes="XL")
        ProductTransaction.objects.create(client=profile, product=product, color=color, quantity=1)
        self.client.force_login(self.root)
        self.select(self.root)
        for url, names in (
            (reverse("dashboard_products"), ["Atlas"]),
            (reverse("dashboard_product_edit", args=[product.pk]), ["Atlas"]),
            (reverse("dashboard_colors"), ["Oq"]),
            (reverse("dashboard_color_edit", args=[color.pk]), ["Oq"]),
            (reverse("dashboard_orders"), ["Atlas", "Oq"]),
            (reverse("client_dashboard"), ["Atlas", "Oq", "Atlas", "Oq"]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'class="empty-thumb"', count=len(names))
                for name in names:
                    self.assertContains(response, name)
                    self.assertNotContains(response, f"{name} rasmini kattalashtirish")

    def test_record_menus_and_client_scope(self):
        profile = ClientProfile.objects.create(user=self.member)
        other = ClientProfile.objects.create(user=self.other)
        product = Product.objects.create(name="Atlas", code="A", price=10)
        for client in (profile, other):
            Payment.objects.create(client=client, amount=10)
            ProductTransaction.objects.create(client=client, product=product, quantity=1)
        self.client.force_login(self.root)
        for name, label in (("payments", "To‘lovlar"), ("transactions", "Tovarlar")):
            self.select(self.root)
            url = reverse("dashboard_" + name)
            self.assertContains(self.client.get(reverse("client_dashboard")), f'href="{url}">{label}</a>')
            response = self.client.get(url, {"client": other.pk})
            self.assertContains(response, f'class="menu-link active" href="{url}"')
            self.assertEqual([r.client_id for r in response.context[name]], [other.pk])
            self.select(self.member)
            response = self.client.get(url, {"client": other.pk})
            self.assertNotContains(response, 'name="client"')
            self.assertEqual([r.client_id for r in response.context[name]], [profile.pk])

    def test_order_client_filter(self):
        other = ClientProfile.objects.create(user=self.other)
        profile = ClientProfile.objects.create(user=self.member)
        product = Product.objects.create(client=other, name="Atlas", code="A", price=10)
        color = Color.objects.create(name="Oq", code="W")
        Order.objects.bulk_create([
            Order(user=self.member, product=product, color=color, count=1, sizes="XL")
            for _ in range(21)
        ])
        Order.objects.create(user=self.other, product=product, color=color, count=2, sizes="XXL")
        url = reverse("dashboard_orders")
        self.client.force_login(self.root)
        self.select(self.root)
        response = self.client.get(url, {"client": profile.pk})
        self.assertContains(response, f'value="{profile.pk}" selected>member')
        dashboard = reverse("client_dashboard")
        recent = self.client.get(dashboard, {"client": profile.pk, "date_preset": "today"})
        self.assertContains(recent, "Oxirgi buyurtmalar")
        self.assertContains(recent, f'{url}?client={profile.pk}"')
        self.assertEqual(len(recent.context["orders"]), 10)
        self.assertNotContains(recent, "XXL")
        self.assertContains(self.client.get(dashboard), "XXL")
        self.assertContains(self.client.get(dashboard, {"date_preset": "yesterday"}), "Buyurtmalar topilmadi")
        self.assertEqual(response.context["page_obj"].paginator.count, 21)
        self.assertNotContains(response, "XXL")
        self.assertContains(response, f'client={profile.pk}&amp;page=2')
        page = self.client.get(url, {"client": profile.pk, "page": 2})
        self.assertContains(page, f'client={profile.pk}&amp;page=1')
        self.assertContains(self.client.get(url, {"client": ""}), "XXL")

        self.select(self.member)
        recent = self.client.get(dashboard, {"client": other.pk})
        self.assertNotContains(recent, "XXL")
        self.assertEqual(len(recent.context["orders"]), 10)
        response = self.client.get(url, {"client": other.pk})
        self.assertNotContains(response, 'name="client"')
        self.assertNotContains(response, "XXL")
        self.assertContains(response, "Atlas")

    def test_product_client_filter(self):
        profile = ClientProfile.objects.create(user=self.member)
        other = ClientProfile.objects.create(user=self.other)
        Product.objects.bulk_create([
            Product(client=profile, name="Atlas", code=str(i), price=10)
            for i in range(21)
        ])
        Product.objects.create(client=other, name="Silk", code="S", price=20)
        url = reverse("dashboard_products")
        self.client.force_login(self.root)
        self.select(self.root)
        response = self.client.get(url, {"client": profile.pk})
        self.assertContains(response, f'value="{profile.pk}" selected>member')
        self.assertNotContains(response, "Silk")
        self.assertContains(response, f'client={profile.pk}&amp;page=2')
        page = self.client.get(url, {"client": profile.pk, "page": 2})
        self.assertContains(page, f'client={profile.pk}&amp;page=1')
        self.assertEqual(page.context["page_obj"].paginator.count, 21)
        self.assertContains(self.client.get(url, {"client": ""}), "Silk")

        self.select(self.member)
        response = self.client.get(url, {"client": other.pk})
        self.assertNotContains(response, 'name="client"')
        self.assertNotContains(response, "Silk")
        self.assertContains(response, "Atlas")

    def test_excel_table_and_totals(self):
        profile = ClientProfile.objects.create(user=self.member)
        other = ClientProfile.objects.create(user=self.other)
        self.client.force_login(self.member)
        url = reverse("dashboard_transactions_export_xlsx")
        with ZipFile(BytesIO(self.client.get(url).content)) as book:
            self.assertIn(b"Ma'lumot topilmadi", book.read("xl/sharedStrings.xml"))
            self.assertIn(b"Mijoz: member", book.read("xl/sharedStrings.xml"))
            self.assertIn(b"Davr: Barcha sanalar", book.read("xl/sharedStrings.xml"))

        product = Product.objects.create(name="=1+2", code="XL", price=10)
        for client in (profile, other):
            ProductTransaction.objects.create(client=client, product=product, quantity=2)
            Payment.objects.create(client=client, amount=7, note=client.user.username)
        response = self.client.get(url, {"client": other.pk})
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="transactions.xlsx"')
        with ZipFile(BytesIO(response.content)) as book:
            self.assertIsNone(book.testzip())
            table = ElementTree.fromstring(book.read("xl/tables/table1.xml"))
            self.assertEqual(table.get("ref"), "A4:G5")
            sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
            cells = {cell.get("r"): cell for cell in sheet.iterfind(".//{*}c")}
            self.assertEqual(cells["C5"].get("t"), "s")
            self.assertEqual(float(cells["G6"].findtext("{*}v")), 20)
            self.assertEqual(float(cells["F2"].findtext("{*}v")), 7)
            self.assertEqual(float(cells["G2"].findtext("{*}v")), 13)
            self.assertEqual(cells["G2"].findtext("{*}f"), "E2-F2")
            self.assertEqual(cells["F2"].findtext("{*}f"), "Tolovlar!D6")
            self.assertIn("SUBTOTAL", cells["G6"].findtext("{*}f"))
            self.assertNotIn(b">other<", book.read("xl/sharedStrings.xml"))
            self.assertNotIn(b"Mijoz: other", book.read("xl/sharedStrings.xml"))

    def test_report_headers_on_both_sheets(self):
        profile = ClientProfile.objects.create(user=self.member)
        self.client.force_login(self.root)
        self.select(self.root)
        url = reverse("dashboard_transactions_export_xlsx")
        today = timezone.localdate()
        cases = [
            ({"date_preset": "month"}, "Barcha mijozlar", f"{today.replace(day=1):%d.%m.%Y} – {today:%d.%m.%Y}"),
            ({"client": profile.pk, "end_date": "2026-12-30"}, "member", "30.12.2026 gacha"),
            ({"client": profile.pk, "date_preset": "today", "start_date": "2026-01-01",
              "end_date": "2026-01-31"}, "member", "01.01.2026 – 31.01.2026"),
        ]
        for params, name, period in cases:
            with self.subTest(params=params), ZipFile(BytesIO(self.client.get(url, params).content)) as book:
                strings = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
                for index in (1, 2):
                    sheet = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))
                    for cell, expected in (("A3", f"Mijoz: {name}"), ("C3", f"Davr: {period}")):
                        ref = sheet.findtext(f".//{{*}}c[@r='{cell}']/{{*}}v")
                        self.assertEqual(strings[int(ref)].findtext("{*}t"), expected)

    def test_payment_only_exports_respect_date_and_client(self):
        profile = ClientProfile.objects.create(user=self.member)
        other = ClientProfile.objects.create(user=self.other)
        payment = Payment.objects.create(client=profile, amount=15, note="Bank")
        old = Payment.objects.create(client=profile, amount=40, note="Excluded")
        Payment.objects.filter(pk=old.pk).update(date="2001-01-01")
        Payment.objects.create(client=other, amount=30, note="Private")
        self.client.force_login(self.root)
        self.select(self.root)
        filters = {"client": profile.pk, "start_date": payment.date.isoformat()}
        response = self.client.get(reverse("dashboard_transactions_export_xlsx"), filters)
        with ZipFile(BytesIO(response.content)) as book:
            strings = book.read("xl/sharedStrings.xml")
            self.assertIn(b"Bank", strings)
            self.assertNotIn(b"Excluded", strings)
            self.assertNotIn(b"Private", strings)
            sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
            self.assertEqual(float(sheet.findtext(".//{*}c[@r='G2']/{*}v")), -15)
        pdf = self.client.get(reverse("dashboard_transactions_export_pdf"), filters)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))

    def test_transaction_pdf_download(self):
        profile = ClientProfile.objects.create(user=self.member)
        product = Product.objects.create(name="Item", code="PDF", price=10)
        ProductTransaction.objects.create(client=profile, product=product, quantity=2)
        Payment.objects.create(client=profile, amount=5, note="Cash & card")
        self.client.force_login(self.member)
        response = self.client.get(reverse("dashboard_transactions_export_pdf"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="transactions.pdf"')
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertTrue(response.content.rstrip().endswith(b"%%EOF"))

    def test_pdf_empty_and_multipage(self):
        profile = ClientProfile.objects.create(user=self.member)
        self.client.force_login(self.member)
        url = reverse("dashboard_transactions_export_pdf")
        empty = self.client.get(url)
        self.assertTrue(empty.content.startswith(b"%PDF-"))
        product = Product.objects.create(name="Atlas & <silk> " * 12, code="LONG", price=10)
        ProductTransaction.objects.bulk_create([
            ProductTransaction(client=profile, product=product, quantity=2, price=10, total_amount=20)
            for _ in range(25)
        ])
        report = self.client.get(url)
        self.assertGreater(report.content.count(b"/Type /Page\n"), 1)

    def test_admin_without_profile(self):
        self.client.force_login(self.root)
        self.select(self.root)
        self.assertEqual(self.client.get(reverse("client_dashboard")).status_code, 200)

    def test_staff_reset_requires_permission_and_unprivileged_target(self):
        self.client.force_login(self.staff)
        self.select(self.member)
        self.assertEqual(self.submit(self.member).status_code, 403)
        self.staff.user_permissions.add(self.permission)
        for target in (self.root, User.objects.create_user("manager", role="admin"),
                       User.objects.create_user("employee", is_staff=True)):
            self.select(target)
            self.assertEqual(self.submit(target).status_code, 403)
        self.select(self.member)
        self.assertEqual(self.submit(self.member).status_code, 302)
        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password("New!Pass83"))

    def test_stale_form_cannot_reset_another_account(self):
        self.client.force_login(self.root)
        self.select(self.member)
        response = self.client.get(reverse("change_password"))
        self.assertContains(response, f'name="target_user_id" value="{self.member.pk}"')
        self.select(self.other)
        self.assertEqual(self.submit(self.member).status_code, 400)
        for user in (self.member, self.other):
            self.assertEqual(User.objects.get(pk=user.pk).password, user.password)

    def test_own_password_requires_old_password_and_keeps_session(self):
        self.client.force_login(self.member)
        self.assertEqual(self.submit(self.member, old_password="wrong").status_code, 200)
        self.assertEqual(self.submit(self.member, old_password="Old!Pass82").status_code, 302)
        self.member.refresh_from_db()
        self.assertTrue(self.member.check_password("New!Pass83"))
        self.assertEqual(self.client.get(reverse("change_password")).status_code, 200)

    def test_acting_user_loaded_once_per_request(self):
        request = RequestFactory().get("/")
        request.user = self.root
        request.session = {ACTING_USER_SESSION_KEY: self.member.pk}
        with self.assertNumQueries(1):
            self.assertEqual(get_effective_user(request), self.member)
            self.assertEqual(acting_context(request)["effective_user"], self.member)

    def test_admin_balances_in_one_query(self):
        profile = ClientProfile.objects.create(user=self.member)
        ClientProfile.objects.create(user=self.other)
        product = Product.objects.create(name="Item", code="A", price=10)
        for quantity in (1, 2):
            ProductTransaction.objects.create(client=profile, product=product, quantity=quantity)
            Payment.objects.create(client=profile, amount=4)
        model_admin = ClientProfileAdmin(ClientProfile, admin.site)
        with self.assertNumQueries(1):
            balances = {
                obj.user.username: model_admin.colored_balance(obj)
                for obj in model_admin.get_queryset(RequestFactory().get("/"))
            }
        self.assertIn(">22.00<", balances["member"])
        self.assertIn(">0<", balances["other"])
