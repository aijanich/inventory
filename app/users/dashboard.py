from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.utils import timezone
from datetime import timedelta, date
from typing import NamedTuple, Optional
from urllib.parse import urlencode
import csv
from transactions.models import ProductTransaction, Payment
from users.filters import client_filter
from users.models import ClientProfile
from transactions.forms import ClientPaymentForm
from orders.models import Order
from products.models import Product
from colors.models import Color
from products.forms import ProductForm
from colors.forms import ColorForm
from app.acting import (
    ACTING_USER_SESSION_KEY,
    get_effective_user,
    is_effective_admin,
    is_real_admin,
    redirect_admin_to_user_choice,
    selectable_users,
)


def _has_dashboard_access(user):
    return hasattr(user, "profile") or user.is_staff or getattr(user, "role", "") == "admin"


def _effective_context(request):
    effective_user = get_effective_user(request)
    return effective_user, is_effective_admin(request)


@login_required
def admin_user_select(request):
    if not is_real_admin(request.user):
        return redirect("client_dashboard")

    users = selectable_users()
    if request.method == "POST":
        user_id = request.POST.get("user_id")
        selected_user = users.filter(pk=user_id).first()
        if selected_user:
            request.session[ACTING_USER_SESSION_KEY] = selected_user.pk
            return redirect("client_dashboard")
        return render(
            request,
            "users/select_user.html",
            {
                "users": users,
                "selected_user_id": request.user.pk,
                "error": "Iltimos, foydalanuvchini tanlang.",
            },
        )

    return render(
        request,
        "users/select_user.html",
        {"users": users, "selected_user_id": request.user.pk},
    )


@login_required
def admin_user_clear(request):
    if is_real_admin(request.user):
        request.session.pop(ACTING_USER_SESSION_KEY, None)
        return redirect("admin_user_select")
    return redirect("client_dashboard")


class ReportPeriod(NamedTuple):
    start: Optional[date]
    end: Optional[date]

    def filter(self, queryset, field="date"):
        if self.start:
            queryset = queryset.filter(**{f"{field}__gte": self.start})
        if self.end:
            queryset = queryset.filter(**{f"{field}__lte": self.end})
        return queryset

    @property
    def label(self):
        if self.start and self.end:
            return f"{self.start:%d.%m.%Y} – {self.end:%d.%m.%Y}"
        if self.start:
            return f"{self.start:%d.%m.%Y} dan"
        if self.end:
            return f"{self.end:%d.%m.%Y} gacha"
        return "Barcha sanalar"


def _report_period(params):
    def parse(key):
        try:
            return date.fromisoformat(params.get(key, ""))
        except ValueError:
            return None

    explicit = ReportPeriod(parse("start_date"), parse("end_date"))
    if explicit.start or explicit.end:
        return explicit

    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    return {
        "today": ReportPeriod(today, today),
        "yesterday": ReportPeriod(yesterday, yesterday),
        "week": ReportPeriod(today - timedelta(days=today.weekday()), today),
        "month": ReportPeriod(today.replace(day=1), today),
        "year": ReportPeriod(today.replace(month=1, day=1), today),
    }.get(params.get("date_preset"), explicit)


@login_required
def client_dashboard(request):

    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)

    if not _has_dashboard_access(effective_user):
        return redirect("login")

    date_preset = request.GET.get("date_preset", "")
    start_date_raw = request.GET.get("start_date", "")
    end_date_raw = request.GET.get("end_date", "")

    period = _report_period(request.GET)
    orders = Order.objects.select_related("user", "product", "color")

    if is_admin:
        clients, selected_client_id = client_filter(request)
        transactions = ProductTransaction.objects.select_related("client", "product", "color").all()
        payments = Payment.objects.select_related("client", "client__user").all()
        if selected_client_id:
            orders = orders.filter(user__profile__pk=selected_client_id)
            transactions = transactions.filter(client_id=selected_client_id)
            payments = payments.filter(client_id=selected_client_id)
    else:
        profile = effective_user.profile
        orders = orders.filter(user=effective_user)
        transactions = ProductTransaction.objects.filter(client=profile).select_related("product", "color")
        payments = Payment.objects.filter(client=profile).select_related("client")

    transactions = period.filter(transactions)
    payments = period.filter(payments)

    total_products = transactions.aggregate(
        total=Sum("total_amount")
    )["total"] or 0

    total_payments = payments.aggregate(
        total=Sum("amount")
    )["total"] or 0

    balance = total_products - total_payments

    context = {
        "orders": period.filter(orders, "created_at__date").order_by("-id")[:10],
        "transactions": transactions.order_by("-id")[:10],
        "payments": payments.order_by("-id")[:10],
        "total_products": total_products,
        "total_payments": total_payments,
        "balance": balance,
    }
    if is_admin:
        context["clients"] = clients
        context["selected_client_id"] = selected_client_id
    context["date_preset"] = date_preset
    context["start_date"] = start_date_raw
    context["end_date"] = end_date_raw
    export_params = {}
    if is_admin and selected_client_id:
        export_params["client"] = selected_client_id
    if date_preset:
        export_params["date_preset"] = date_preset
    if start_date_raw:
        export_params["start_date"] = start_date_raw
    if end_date_raw:
        export_params["end_date"] = end_date_raw
    context["export_query"] = urlencode(export_params)

    return render(request, "users/dashboard.html", context)


@login_required
def dashboard_products(request):

    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not _has_dashboard_access(effective_user):
        return redirect("login")

    products = Product.objects.select_related("client", "client__user").order_by("-id")
    clients, selected_client_id = client_filter(request) if is_admin else (None, None)
    if not is_admin:
        products = products.filter(client=effective_user.profile)
    elif selected_client_id:
        products = products.filter(client_id=selected_client_id)
    paginator = Paginator(products, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "users/products.html",
        {
            "products": page_obj.object_list,
            "page_obj": page_obj,
            "clients": clients,
            "selected_client_id": selected_client_id,
        },
    )


@login_required
def dashboard_colors(request):

    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not _has_dashboard_access(effective_user):
        return redirect("login")

    colors = Color.objects.order_by("-id")
    paginator = Paginator(colors, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "users/colors.html",
        {"colors": page_obj.object_list, "page_obj": page_obj},
    )


def _create_catalog_item(request, form_class, template, list_view, label):
    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not _has_dashboard_access(effective_user):
        return redirect("login")
    if not is_admin:
        raise PermissionDenied()

    form = form_class(request.POST, request.FILES) if request.method == "POST" else form_class()
    if form.is_valid():
        try:
            with transaction.atomic():
                item = form.save()
        except IntegrityError:
            # Another request may have saved this code after form validation.
            if not form_class.Meta.model.objects.filter(code=form.cleaned_data["code"]).exists():
                raise
            form.add_error("code", form.fields["code"].error_messages["unique"])
        else:
            messages.success(request, f"{label} «{item.name}» ({item.code}) muvaffaqiyatli saqlandi.")
            return redirect(list_view)
    return render(request, template, {"form": form})


@login_required
def dashboard_product_create(request):
    return _create_catalog_item(
        request, ProductForm, "users/create_product.html", "dashboard_products", "Mahsulot"
    )


@login_required
def dashboard_color_create(request):
    return _create_catalog_item(
        request, ColorForm, "users/create_color.html", "dashboard_colors", "Rang"
    )


@login_required
def dashboard_payments(request):
    return _record_list(request, Payment.objects.all(), "payments")


@login_required
def dashboard_transactions(request):
    return _record_list(request, ProductTransaction.objects.select_related("product", "color"), "transactions")


def _record_list(request, records, name):
    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not _has_dashboard_access(effective_user):
        return redirect("login")

    clients, selected_client_id = client_filter(request) if is_admin else (None, None)
    if not is_admin:
        records = records.filter(client__user=effective_user)
    elif selected_client_id:
        records = records.filter(client_id=selected_client_id)
    records = records.select_related("client__user").order_by("-id")
    page = Paginator(records, 20).get_page(request.GET.get("page"))
    return render(request, f"users/{name}.html", {
        name: page.object_list, "page_obj": page,
        "clients": clients, "selected_client_id": selected_client_id,
    })


@login_required
def dashboard_payment_create(request):

    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not _has_dashboard_access(effective_user):
        return redirect("login")

    if getattr(effective_user, "role", "") != "client":
        raise PermissionDenied()

    if request.method == "POST":
        form = ClientPaymentForm(request.POST)

        if form.is_valid():
            payment = form.save(commit=False)
            payment.client = effective_user.profile
            payment.save()
            messages.success(request, "To‘lov muvaffaqiyatli saqlandi.")
            return redirect("dashboard_payments")

    else:
        form = ClientPaymentForm()

    return render(request, "users/create_payment.html", {"form": form})


@login_required
def dashboard_product_edit(request, pk):

    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not _has_dashboard_access(effective_user):
        return redirect("login")

    if not is_admin:
        raise PermissionDenied()

    product = get_object_or_404(Product, pk=pk)

    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=product)

        if form.is_valid():
            form.save()
            messages.success(request, "Mahsulot muvaffaqiyatli saqlandi.")
            return redirect("dashboard_products")

    else:
        form = ProductForm(instance=product)

    return render(request, "users/edit_product.html", {"form": form, "product": product})


@login_required
def dashboard_color_edit(request, pk):

    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not _has_dashboard_access(effective_user):
        return redirect("login")

    if not is_admin:
        raise PermissionDenied()

    color = get_object_or_404(Color, pk=pk)

    if request.method == "POST":
        form = ColorForm(request.POST, request.FILES, instance=color)

        if form.is_valid():
            form.save()
            messages.success(request, "Rang muvaffaqiyatli saqlandi.")
            return redirect("dashboard_colors")

    else:
        form = ColorForm(instance=color)

    return render(request, "users/edit_color.html", {"form": form, "color": color})


@login_required
def export_transactions(request, file_type):

    choice_redirect = redirect_admin_to_user_choice(request)
    if choice_redirect:
        return choice_redirect

    effective_user, is_admin = _effective_context(request)
    if not is_admin and not hasattr(effective_user, "profile"):
        return redirect("login")

    selected_client_id = request.GET.get("client")
    period = _report_period(request.GET)
    client = None
    if not is_admin:
        client = effective_user.profile
    elif selected_client_id:
        client = get_object_or_404(ClientProfile.objects.select_related("user"), pk=selected_client_id)

    def filtered(queryset):
        if client is not None:
            queryset = queryset.filter(client=client)
        return period.filter(queryset).order_by("-id")

    client_name = str(client) if client is not None else "Barcha mijozlar"
    transactions = filtered(ProductTransaction.objects.select_related("client__user", "product", "color"))
    payments = filtered(Payment.objects.select_related("client__user"))

    if file_type == "xlsx":
        from .transaction_excel import write_transaction_excel

        response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = 'attachment; filename="transactions.xlsx"'
        write_transaction_excel(response, transactions, payments, client_name, period.label)
        return response

    if file_type == "pdf":
        from .transaction_pdf import write_transaction_pdf

        response = HttpResponse(content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="transactions.pdf"'
        write_transaction_pdf(response, transactions, payments, client_name, period.label)
        return response

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="transactions.csv"'
    writer = csv.writer(response)
    writer.writerow(["Sana", "Mijoz", "Tovar", "Rang", "Soni", "Narxi", "Summasi"])
    for t in transactions:
        writer.writerow([
            t.date.strftime("%d.%m.%Y") if t.date else "",
            str(t.client),
            t.product.name if t.product else "",
            str(t.color) if t.color else "",
            f"{t.quantity:.2f}",
            f"{t.price:.2f}" if t.price is not None else "",
            f"{t.total_amount:.2f}" if t.total_amount is not None else "",
        ])
    return response
