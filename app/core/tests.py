from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase
from django.urls import reverse

from app.acting import ACTING_USER_SESSION_KEY, acting_context, get_effective_user
from clients.admin import ClientProfileAdmin
from clients.models import ClientProfile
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
