from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render

from app.acting import can_change_password, get_effective_user, is_effective_admin, redirect_admin_to_user_choice
from .forms import ClientUserCreateForm, ClientUserUpdateForm
from .models import ClientProfile, User


def _require_admin(request):
    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect
    if not is_effective_admin(request):
        raise PermissionDenied()
    return None


@login_required
def dashboard_users(request):
    redirect_response = _require_admin(request)
    if redirect_response:
        return redirect_response

    qs = (
        User.objects.filter(role="client")
        .select_related("profile")
        .order_by("-id")
    )
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "users/users.html",
        {"users": page_obj.object_list, "page_obj": page_obj},
    )


@login_required
def dashboard_user_create(request):
    redirect_response = _require_admin(request)
    if redirect_response:
        return redirect_response

    if request.method == "POST":
        form = ClientUserCreateForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Foydalanuvchi muvaffaqiyatli saqlandi.")
            return redirect("dashboard_users")
    else:
        form = ClientUserCreateForm()
    return render(request, "users/user_form.html", {"form": form, "mode": "create"})


@login_required
def dashboard_user_edit(request, pk: int):
    redirect_response = _require_admin(request)
    if redirect_response:
        return redirect_response

    user = get_object_or_404(User, pk=pk, role="client")
    profile = getattr(user, "profile", None)
    if profile is None:
        # Be defensive: in case legacy users exist without a profile row.
        profile = ClientProfile.objects.create(user=user, phone="", address="")

    if request.method == "POST":
        form = ClientUserUpdateForm(request.POST, instance=user, profile=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Foydalanuvchi muvaffaqiyatli saqlandi.")
            return redirect("dashboard_users")
    else:
        form = ClientUserUpdateForm(instance=user, profile=profile)

    return render(
        request,
        "users/user_form.html",
        {"form": form, "mode": "edit", "user_obj": user},
    )


@login_required
def change_password(request):
    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    target_user = get_effective_user(request)
    if not can_change_password(request.user, target_user):
        raise PermissionDenied()

    is_setting_other_user_password = target_user.pk != request.user.pk
    form_class = SetPasswordForm if is_setting_other_user_password else PasswordChangeForm

    if request.method == "POST":
        if request.POST.get("target_user_id") != str(target_user.pk):
            return HttpResponseBadRequest("Foydalanuvchi o‘zgardi. Sahifani yangilang.")
        form = form_class(target_user, request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Parol muvaffaqiyatli saqlandi.")
            if not is_setting_other_user_password:
                update_session_auth_hash(request, request.user)
            return redirect("client_dashboard")
    else:
        form = form_class(target_user)

    return render(
        request,
        "users/change_password.html",
        {
            "form": form,
            "target_user": target_user,
            "is_setting_other_user_password": is_setting_other_user_password,
        },
    )
