from django.urls import path
from .dashboard import (
    client_dashboard,
    dashboard_products,
    dashboard_payments,
    dashboard_transactions,
    dashboard_payment_create,
    dashboard_product_create,
    dashboard_product_edit,
    dashboard_colors,
    dashboard_color_create,
    dashboard_color_edit,
    admin_user_select,
    admin_user_clear,
    export_transactions,
)

from .views import change_password, dashboard_users, dashboard_user_create, dashboard_user_edit

urlpatterns = [
    path("dashboard/", client_dashboard, name="client_dashboard"),
    path("select-user/", admin_user_select, name="admin_user_select"),
    path("select-user/clear/", admin_user_clear, name="admin_user_clear"),
    path("dashboard/products/", dashboard_products, name="dashboard_products"),
    path("dashboard/products/new/", dashboard_product_create, name="dashboard_product_create"),
    path("dashboard/products/<int:pk>/edit/", dashboard_product_edit, name="dashboard_product_edit"),
    path("dashboard/colors/", dashboard_colors, name="dashboard_colors"),
    path("dashboard/colors/new/", dashboard_color_create, name="dashboard_color_create"),
    path("dashboard/colors/<int:pk>/edit/", dashboard_color_edit, name="dashboard_color_edit"),
    path("dashboard/transactions/", dashboard_transactions, name="dashboard_transactions"),
    path("dashboard/payments/", dashboard_payments, name="dashboard_payments"),
    path("dashboard/payments/new/", dashboard_payment_create, name="dashboard_payment_create"),
    path("dashboard/transactions/export/csv/", export_transactions, {"file_type": "csv"}, name="dashboard_transactions_export_csv"),
    path("dashboard/transactions/export/xlsx/", export_transactions, {"file_type": "xlsx"}, name="dashboard_transactions_export_xlsx"),
    path("dashboard/transactions/export/pdf/", export_transactions, {"file_type": "pdf"}, name="dashboard_transactions_export_pdf"),
    path("dashboard/change-password/", change_password, name="change_password"),
    path("dashboard/users/", dashboard_users, name="dashboard_users"),
    path("dashboard/users/new/", dashboard_user_create, name="dashboard_user_create"),
    path("dashboard/users/<int:pk>/edit/", dashboard_user_edit, name="dashboard_user_edit"),
]
