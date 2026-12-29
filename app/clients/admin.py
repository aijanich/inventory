from django.contrib import admin
from django.db.models import OuterRef, Sum
from transactions.models import Payment, ProductTransaction
from django.utils.html import format_html
from .models import ClientProfile


@admin.register(ClientProfile)
class ClientProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "colored_balance")
    search_fields = ("user__username", "phone")

    def get_queryset(self, request):
        # Separate sums prevent multiple payments from multiplying transaction rows.
        def total(model, field):
            return (
                model.objects.filter(client_id=OuterRef("pk"))
                .values("client_id")
                .annotate(amount_sum=Sum(field))
                .values("amount_sum")
            )

        return super().get_queryset(request).select_related("user").annotate(
            product_sum=total(ProductTransaction, "total_amount"),
            payment_sum=total(Payment, "amount"),
        )

    def colored_balance(self, obj):
        balance = (obj.product_sum or 0) - (obj.payment_sum or 0)
        if balance > 0:
            color = "red"
        else:
            color = "green"

        return format_html(
            '<strong style="color:{};">{}</strong>',
            color,
            balance,
        )

    colored_balance.short_description = "Balance"
