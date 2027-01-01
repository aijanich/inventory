from datetime import timedelta, timezone as tz
from io import BytesIO

from django.db.models import Sum

from app.acting import is_admin_user
from expenses.models import Expense
from orders.models import Order
from transactions.models import Payment, ProductTransaction
from .models import Delivery, Subscription


TASHKENT = tz(timedelta(hours=5))


def money(value):
    return f"{value:,.2f} so‘m"


def total(queryset, field):
    return queryset.aggregate(value=Sum(field))["value"] or 0


def records(user):
    goods = ProductTransaction.objects.select_related("client__user", "product", "color").order_by("-id")
    payments = Payment.objects.select_related("client__user").order_by("-id")
    if not is_admin_user(user):
        goods = goods.filter(client__user=user)
        payments = payments.filter(client__user=user)
    return goods, payments


def balance_text(user):
    goods, payments = records(user)
    amount = total(goods, "total_amount")
    paid = total(payments, "amount")
    scope = "Barcha mijozlar" if is_admin_user(user) else user.username
    return (f"{scope}\nJami tovar: {money(amount)}\nJami to‘lov: {money(paid)}"
            f"\nBalans: {money(amount - paid)}")


def document(user, kind):
    from users.transaction_excel import write_transaction_excel
    from users.transaction_pdf import write_transaction_pdf

    out = BytesIO()
    writer = write_transaction_pdf if kind == "pdf" else write_transaction_excel
    scope = "Barcha mijozlar" if is_admin_user(user) else user.username
    writer(out, *records(user), scope, "Barcha sanalar")
    return out.getvalue()


def queue_daily(now):
    local = now.astimezone(TASHKENT)
    if local.hour < 21:
        return
    day = local.date()
    key = f"daily:{day}"
    admins = [s for s in Subscription.objects.filter(user__is_active=True)
              .exclude(delivery__event=key).select_related("user") if is_admin_user(s.user)]
    if not admins:
        return
    amount = total(ProductTransaction.objects.filter(date=day), "total_amount")
    paid = total(Payment.objects.filter(date=day), "amount")
    expenses = total(Expense.objects.filter(date=day), "amount")
    orders = Order.objects.filter(created_at__date=day).count()
    balance = total(ProductTransaction.objects.all(), "total_amount") - total(Payment.objects.all(), "amount")
    text = (f"📊 Kunlik hisobot • {day:%d.%m.%Y}\nTovarlar: {money(amount)}"
            f"\nTo‘lovlar: {money(paid)}\nXarajatlar: {money(expenses)}"
            f"\nBuyurtmalar: {orders}\nUmumiy balans: {money(balance)}")
    for admin in admins:
        Delivery.objects.get_or_create(subscription=admin, event=key, defaults={"text": text, "admin_only": True})
