import os
import time
from datetime import timedelta

import requests
from django.db import close_old_connections
from django.utils import timezone

from app.acting import is_admin_user
from orders.models import Order
from .models import Delivery, Pairing, Subscription
from .reports import balance_text, document, money, queue_daily, records
from .views import new_code


class BotError(Exception):
    pass


def api(method, files=None, **data):
    # Never propagate HTTP exception strings containing the bot token.
    try:
        url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}"
        result = requests.post(url, data=data, files=files, timeout=(6, 25)).json()
    except (requests.RequestException, ValueError):
        raise BotError("network") from None
    if not result.get("ok"):
        if method == "editMessageText" and result.get("error_code") == 400:
            reason = result.get("description", "").lower()
            if "message is not modified" in reason:
                return True
            if "message to edit not found" in reason or "message can't be edited" in reason:
                raise BotError("missing_message")
        raise BotError(result.get("error_code"))
    return result["result"]


def handle(message):
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    if chat.get("type") != "private" or not chat_id or chat_id != message.get("from", {}).get("id"):
        return
    cmd = message.get("text", "").split(" ")[0].split("@")[0].lower()
    if not cmd.startswith("/"):
        return

    def reply(text):
        api("sendMessage", chat_id=chat_id, text=text[:4000], link_preview_options='{"is_disabled":true}')

    sub = Subscription.objects.select_related("user").filter(chat_id=chat_id).first()
    if cmd == "/stop":
        Pairing.objects.filter(chat_id=chat_id).delete()
        if sub:
            sub.delete()
        return reply("Xabarlar to‘xtatildi. Qayta ulash: /start")
    if not sub:
        if cmd != "/start":
            return reply("Ulanish uchun /start ni bosing.")
        code = new_code(chat_id)
        return reply(f"MSDN • Bir martalik kod:\n{code}\n\n10 daqiqa ichida "
                     "https://msdn.uz/dashboard/telegram/ sahifasiga kiriting. Kodni hech kimga bermang.")
    user = sub.user
    if not user.is_active:
        return reply("Hisob faol emas.")
    if cmd == "/balans":
        return reply(balance_text(user))
    if cmd in ("/pdf", "/excel"):
        kind = "pdf" if cmd == "/pdf" else "xlsx"
        return api("sendDocument", chat_id=chat_id,
                   files={"document": (f"msdn.{kind}", document(user, kind))})
    if cmd == "/buyurtmalar":
        orders = Order.objects.select_related("product", "color", "user")
        if not is_admin_user(user):
            orders = orders.filter(user=user)
        rows = [f"#{o.pk} {o.user} • {o.product.name} • {o.color} × {o.count}" for o in orders[:5]]
    elif cmd in ("/tovarlar", "/tolovlar"):
        goods, payments = records(user)
        if cmd == "/tovarlar":
            rows = [f"{t.date:%d.%m} {t.client} • {t.product.name} × {t.quantity}" for t in goods[:5]]
        else:
            rows = [f"{p.date:%d.%m} {p.client} • {money(p.amount)}" for p in payments[:5]]
    else:
        return reply("MSDN • msdn.uz\n/balans — balans\n/tovarlar — tovarlar\n/tolovlar — to‘lovlar"
                     "\n/buyurtmalar — buyurtmalar\n/pdf — PDF hisobot\n/excel — Excel hisobot")
    reply("\n".join(rows) or "Hozircha ma’lumot yo‘q.")


def send_delivery(item):
    data = {"chat_id": item.subscription.chat_id, "text": item.text,
            "link_preview_options": '{"is_disabled":true}'}
    if item.message_id is not None:
        try:
            api("editMessageText", message_id=item.message_id, **data)
            return
        except BotError as exc:
            if exc.args[0] != "missing_message":
                raise
    result = api("sendMessage", **data)
    if item.event.startswith("orders.Order:"):
        # Keep the ID even if another edit arrived during the HTTP request.
        Delivery.objects.filter(pk=item.pk).update(message_id=result["message_id"])


def deliver():
    for item in Delivery.objects.filter(due__lte=timezone.now()).select_related(
            "subscription__user").order_by("due")[:20]:
        sub = item.subscription
        if not sub.user.is_active or (item.admin_only and not is_admin_user(sub.user)):
            item.delete()
            continue
        queued_at = item.due
        try:
            send_delivery(item)
        except BotError as exc:
            if exc.args[0] == 403:
                sub.delete()
                continue
            item.attempts += 1
            item.due = timezone.now() + timedelta(seconds=10 * 2**item.attempts) if item.attempts < 6 else None
        else:
            item.sent_at = timezone.now()
            item.due = None
            item.text = ""
        Delivery.objects.filter(pk=item.pk, due=queued_at).update(
            due=item.due, sent_at=item.sent_at, attempts=item.attempts, text=item.text)


def run():
    if api("getMe")["username"].lower() != "multisoft_bot":
        raise BotError("Unexpected bot")
    offset = 0
    next_daily_check = 0
    while True:
        close_old_connections()
        if time.monotonic() >= next_daily_check:
            queue_daily(timezone.now())
            Pairing.objects.filter(expires__lte=timezone.now()).delete()
            next_daily_check = time.monotonic() + 60
        deliver()
        try:
            updates = api("getUpdates", offset=offset, timeout=5, allowed_updates='["message"]')
        except BotError:
            time.sleep(10)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message", {})
            if message.get("date", 0) < time.time() - 300:
                continue
            try:
                handle(message)
            except BotError:
                continue
