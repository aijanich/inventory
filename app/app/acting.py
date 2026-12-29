from django.contrib.auth import get_user_model
from django.shortcuts import redirect


ACTING_USER_SESSION_KEY = "acting_user_id"


def is_real_admin(user):
    return user.is_authenticated and (
        user.is_staff or getattr(user, "role", "") == "admin"
    )


def is_admin_user(user):
    return user.is_staff or getattr(user, "role", "") == "admin"


def selectable_users():
    return (
        get_user_model()
        .objects.filter(is_active=True)
        .order_by("username")
    )


def get_effective_user(request):
    if not request.user.is_authenticated:
        return request.user

    if not is_real_admin(request.user):
        return request.user

    acting_user_id = request.session.get(ACTING_USER_SESSION_KEY)
    if not acting_user_id:
        return request.user

    if acting_user_id == request.user.pk:
        return request.user

    cached = getattr(request, "_acting_user", None)
    if cached is not None and cached.pk == acting_user_id:
        return cached

    try:
        request._acting_user = selectable_users().get(pk=acting_user_id)
        return request._acting_user
    except get_user_model().DoesNotExist:
        request.session.pop(ACTING_USER_SESSION_KEY, None)
        return request.user


def can_change_password(actor, target):
    if not actor.is_authenticated:
        return False
    if actor.pk == target.pk:
        return True
    if not is_real_admin(actor):
        return False
    return actor.is_superuser or (
        target.role == "client"
        and not target.is_staff
        and not target.is_superuser
        and actor.has_perm("users.change_user")
    )


def is_effective_admin(request):
    return is_admin_user(get_effective_user(request))


def admin_needs_user_choice(request):
    return is_real_admin(request.user) and not request.session.get(ACTING_USER_SESSION_KEY)


def redirect_admin_to_user_choice(request):
    if admin_needs_user_choice(request):
        return redirect("admin_user_select")
    return None


def acting_context(request):
    effective_user = get_effective_user(request)
    return {
        "effective_user": effective_user,
        "can_change_password": can_change_password(request.user, effective_user),
        "effective_is_admin": is_admin_user(effective_user),
        "is_acting_user": (
            request.user.is_authenticated
            and effective_user.is_authenticated
            and request.user.pk != effective_user.pk
        ),
    }
