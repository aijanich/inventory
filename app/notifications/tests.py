from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.acting import ACTING_USER_SESSION_KEY
from colors.models import Color
from orders.models import Order
from products.models import Product
from transactions.models import Payment, ProductTransaction
from users.models import ClientProfile, User

from .bot import BotError, deliver, handle
from .models import Delivery, Pairing, Subscription
from .reports import queue_daily, records
from .views import new_code


def message(text, chat=100, kind="private"):
    return {"text": text, "from": {"id": chat}, "chat": {"type": kind, "id": chat}}


class TelegramTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("buyer")
        self.client_profile = ClientProfile.objects.create(user=self.user)
        self.admin = User.objects.create_superuser("manager")
        self.other = User.objects.create_user("another")
        self.other_profile = ClientProfile.objects.create(user=self.other)
        self.url = reverse("telegram")
        self.client.force_login(self.user)

    @patch("notifications.bot.api")
    def test_private_link_replay_and_stop(self, api):
        handle(message("/start", kind="group"))
        api.assert_not_called()
        handle(message("/start link"))
        code = api.call_args.kwargs["text"].splitlines()[1]
        self.assertNotEqual(Pairing.objects.get().digest, code)
        self.assertRedirects(self.client.post(self.url, {"code": code}), self.url)
        self.assertEqual(Subscription.objects.get().user, self.user)
        self.assertNotIn("/stop", Delivery.objects.get().text)
        handle(message("/start"))
        self.assertNotIn("/stop", api.call_args.kwargs["text"])
        self.client.force_login(self.other)
        self.client.post(self.url, {"code": code})
        self.assertEqual(Subscription.objects.count(), 1)
        handle(message("/stop"))
        self.assertFalse(Subscription.objects.exists())
        self.assertFalse(Delivery.objects.exists())

    def test_expired_code_and_impersonation(self):
        code = new_code(100)
        Pairing.objects.update(expires=timezone.now() - timedelta(seconds=1))
        self.client.post(self.url, {"code": code})
        self.assertFalse(Subscription.objects.exists())
        self.client.force_login(self.admin)
        session = self.client.session
        session[ACTING_USER_SESSION_KEY] = self.other.pk
        session.save()
        self.assertEqual(self.client.post(self.url, {"code": new_code(200)}).status_code, 403)

    def subscribe(self):
        for chat, user in enumerate([self.user, self.admin, self.other], 100):
            Subscription.objects.create(chat_id=chat, user=user)

    @patch("notifications.bot.api")
    def test_payment_and_product_edit_notifications(self, api):
        self.subscribe()
        product = Product.objects.create(client=self.client_profile, name="Atlas", code="A", price=10)
        payment = Payment.objects.create(client=self.client_profile, amount=5)
        goods = ProductTransaction.objects.create(client=self.client_profile, product=product, quantity=2)
        deliver()
        api.reset_mock()
        payment.amount = 7
        payment.save()
        payment.save()
        goods.quantity = 3
        goods.save()
        product.price = 12
        product.save()
        deliver()
        self.assertEqual(api.call_count, 6)
        for chat in (100, 101):
            texts = [c.kwargs["text"] for c in api.call_args_list if c.kwargs["chat_id"] == chat]
            self.assertEqual(len(texts), 3)
            self.assertTrue(any("To‘lov yangilandi" in t and "7.00" in t for t in texts))
            self.assertTrue(any("Tovar yangilandi" in t and "Balans: 23.00" in t for t in texts))
            self.assertTrue(any("Mahsulot yangilandi" in t and "12.00" in t for t in texts))
        api.reset_mock()
        product.client = None
        product.save()
        deliver()
        api.assert_called_once()
        self.assertEqual(api.call_args.kwargs["chat_id"], 101)

    @patch("notifications.bot.api")
    def test_order_edits(self, api):
        self.subscribe()
        order = Order.objects.create(
            user=self.user, product=Product.objects.create(name="Atlas", code="A", price=10),
            color=Color.objects.create(name="Oq", code="W"), count=3, sizes="XL",
        )
        api.side_effect = lambda method, **data: {"message_id": data["chat_id"] + 10}
        deliver()
        api.reset_mock()
        order.count = 5
        order.save()
        order.sizes = "XXL"
        order.save()
        deliver()
        self.assertEqual(api.call_count, 2)
        for call in api.call_args_list:
            self.assertEqual(call.args, ("editMessageText",))
            self.assertEqual(call.kwargs["message_id"], call.kwargs["chat_id"] + 10)
            self.assertIn("Soni: 5", call.kwargs["text"])
            self.assertIn("XXL", call.kwargs["text"])
        Delivery.objects.update(message_id=None)
        api.reset_mock()
        order.save()
        deliver()
        self.assertEqual([c.args[0] for c in api.call_args_list], ["sendMessage"] * 2)
        self.assertFalse(Delivery.objects.filter(message_id=None).exists())

    @patch("notifications.bot.api")
    def test_events_and_scope(self, api):
        api.return_value = {"message_id": 42}
        self.subscribe()
        product = Product.objects.create(name="Atlas", code="A", price=10)
        color = Color.objects.create(name="Oq", code="W")
        ProductTransaction.objects.create(client=self.client_profile, product=product, quantity=3)
        payment = Payment.objects.create(client=self.client_profile, amount=10)
        payment.save()
        Order.objects.create(user=self.user, product=product, color=color, count=3, sizes="XL")
        api.assert_not_called()
        self.assertEqual(Delivery.objects.count(), 6)
        deliver()
        self.assertEqual(api.call_count, 6)
        self.assertEqual({c.kwargs["chat_id"] for c in api.call_args_list}, {100, 101})
        deliver()
        self.assertEqual(api.call_count, 6)
        Payment.objects.create(client=self.other_profile, amount=90)
        handle(message("/balans"))
        self.assertIn("Balans: 20.00", api.call_args.kwargs["text"])
        self.assertEqual(records(self.user)[1].count(), 1)
        for cmd, signature in [("/pdf", b"%PDF"), ("/excel", b"PK")]:
            handle(message(cmd))
            self.assertTrue(api.call_args.kwargs["files"]["document"][1].startswith(signature))

    @patch("notifications.bot.api")
    def test_retry_and_disabled_accounts(self, api):
        self.subscribe()
        Payment.objects.create(client=self.client_profile, amount=10)
        User.objects.filter(pk=self.admin.pk).update(role="client", is_staff=False, is_superuser=False)
        api.side_effect = BotError(429)
        deliver()
        self.assertEqual(api.call_count, 1)
        self.assertEqual(Delivery.objects.get().attempts, 1)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        Delivery.objects.update(due=timezone.now())
        deliver()
        self.assertEqual(api.call_count, 1)

    def test_daily_report_once_at_21_tashkent(self):
        self.subscribe()
        now = timezone.now().replace(hour=16, minute=0, second=0)
        queue_daily(now - timedelta(minutes=1))
        self.assertFalse(Delivery.objects.exists())
        queue_daily(now)
        queue_daily(now)
        self.assertEqual(Delivery.objects.get().subscription.user, self.admin)
