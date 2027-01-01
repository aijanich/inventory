import hashlib
import secrets
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction, IntegrityError
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from app.acting import get_effective_user
from .models import Delivery, Pairing, Subscription


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


def new_code(chat_id):
    code = secrets.token_hex(8)
    Pairing.objects.update_or_create(chat_id=chat_id, defaults={
        "digest": digest(code), "expires": timezone.now() + timedelta(minutes=10),
    })
    return code


@transaction.atomic
def link(user, code):
    pair = Pairing.objects.select_for_update().get(digest=digest(code), expires__gt=timezone.now())
    subscription = Subscription.objects.create(user=user, chat_id=pair.chat_id)
    pair.delete()
    Delivery.objects.create(subscription=subscription, event="linked",
                            text=f"✅ {user.username} hisobi ulandi. /start — menyu.")


@login_required
@sensitive_post_parameters("code")
@require_http_methods(["GET", "POST"])
def telegram(request):
    if get_effective_user(request).pk != request.user.pk:
        raise PermissionDenied
    subscription = Subscription.objects.filter(user=request.user).first()
    error = None
    if request.method == "POST":
        if request.POST.get("action") == "unlink":
            if subscription:
                subscription.delete()
                messages.success(request, "Telegram hisobi uzildi.")
            return redirect("telegram")
        if not subscription:
            try:
                link(request.user, request.POST.get("code", "").strip().lower())
            except (Pairing.DoesNotExist, IntegrityError):
                error = "Kod noto‘g‘ri yoki eskirgan. Botda /start buyrug‘ini qayta yuboring."
            else:
                messages.success(request, "Telegram hisobi muvaffaqiyatli ulandi.")
                return redirect("telegram")
    return render(request, "users/telegram.html", {"subscription": subscription, "error": error})
