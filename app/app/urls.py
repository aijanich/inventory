from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect
from users.google_login import InventoryLoginView, google_login
from notifications.views import telegram
from .acting import admin_needs_user_choice


def home_redirect(request):
    if request.user.is_authenticated:
        if admin_needs_user_choice(request):
            return redirect("admin_user_select")
        if hasattr(request.user, "profile"):
            return redirect("client_dashboard")
        if request.user.is_staff or getattr(request.user, "role", "") == "admin":
            return redirect("client_dashboard")
        return redirect("login")
    return redirect("login")


urlpatterns = [
    path("", home_redirect),
    path("dashboard/telegram/", telegram, name="telegram"),
    path("admin/", admin.site.urls),
    path("login/", InventoryLoginView.as_view(), name="login"),
    path("login/google/", google_login, name="google_login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("users.urls")),
    path("", include("expenses.urls")),
    path("", include("products.urls")),
    path("", include("orders.urls")),
    path("transactions/", include("transactions.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
