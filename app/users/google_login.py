import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.http import Http404
from django.shortcuts import redirect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from app.acting import ACTING_USER_SESSION_KEY
from .models import User


NONCE_KEY = "google_login_nonce"


class InventoryLoginView(LoginView):
    template_name = "users/login.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if settings.GOOGLE_CLIENT_ID:
            context["google_client_id"] = settings.GOOGLE_CLIENT_ID
            context["google_nonce"] = self.request.session.setdefault(NONCE_KEY, secrets.token_urlsafe(32))
        return context

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        if settings.GOOGLE_CLIENT_ID:
            response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
            # Google's button iframe checks the referring origin.
            response["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response


def verify_credential(credential):
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import verify_oauth2_token

    try:
        return verify_oauth2_token(credential, Request(), settings.GOOGLE_CLIENT_ID)
    except (ValueError, GoogleAuthError):
        return None


@sensitive_post_parameters("credential")
@require_POST
def google_login(request):
    if not settings.GOOGLE_CLIENT_ID:
        raise Http404
    nonce = request.session.pop(NONCE_KEY, None)
    credential = request.POST.get("credential", "")
    claims = verify_credential(credential) if nonce and 0 < len(credential) <= 8192 else None
    if not claims or claims.get("nonce") != nonce:
        messages.error(request, "Google orqali kirish tasdiqlanmadi. Qayta urinib ko‘ring.")
        return redirect("login")

    email = claims.get("email")
    if (claims.get("email_verified") is True and isinstance(email, str)
            and email.lower().endswith("@gmail.com") and email.count("@") == 1):
        try:
            user = User.objects.get(email__iexact=email)
        except (User.DoesNotExist, User.MultipleObjectsReturned):
            user = None
        if user and user.is_active:
            login(request, user)
            request.session.pop(ACTING_USER_SESSION_KEY, None)
            return redirect("client_dashboard")

    messages.error(request, "Bu Gmail manzili uchun kirishga ruxsat berilmagan. Administratorga murojaat qiling.")
    return redirect("login")
