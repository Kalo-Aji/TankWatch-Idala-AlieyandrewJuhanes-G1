from django.urls import path

from dashboard.features.admin_console.supplier_management.views import (
    AdminSupplierCreateView,
    AdminSupplierListView,
    AdminSupplierStatusView,
    AdminSupplierUpdateView,
)

urlpatterns = [
    path("suppliers/", AdminSupplierListView.as_view(), name="supplier_list"),
    path(
        "suppliers/create/",
        AdminSupplierCreateView.as_view(),
        name="supplier_create",
    ),
    path(
        "suppliers/<int:pk>/edit/",
        AdminSupplierUpdateView.as_view(),
        name="supplier_edit",
    ),
    path(
        "suppliers/<int:pk>/toggle-status/",
        AdminSupplierStatusView.as_view(),
        name="supplier_toggle_status",
    ),
]
