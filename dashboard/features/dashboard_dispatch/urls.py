from django.urls import path

from dashboard.features.dashboard_dispatch.views import (
    DashboardDispatchView,
    SupplierDashboardView,
    SupplierOrderHistoryView,
    SupplierAssignOrderView,
    SupplierDriverCreateView,
    DriverDashboardView,
    DriverCompleteOrderView,
    DriverRespondToOrderView,
)

urlpatterns = [
    path("", DashboardDispatchView.as_view(), name="dashboard_dispatch"),
    path("dashboard/", DashboardDispatchView.as_view(), name="dashboard"),
    path(
        "supplier-dashboard/",
        SupplierDashboardView.as_view(),
        name="supplier_dashboard",
    ),
    path(
        "supplier-dashboard/order-history/",
        SupplierOrderHistoryView.as_view(),
        name="supplier_order_history",
    ),
    path(
        "supplier-dashboard/orders/<int:pk>/assign/",
        SupplierAssignOrderView.as_view(),
        name="supplier_order_assign",
    ),
    path(
        "supplier-dashboard/drivers/create/",
        SupplierDriverCreateView.as_view(),
        name="supplier_driver_create",
    ),
    path(
        "driver-dashboard/",
        DriverDashboardView.as_view(),
        name="driver_dashboard",
    ),
    path(
        "driver-dashboard/orders/<int:pk>/complete/",
        DriverCompleteOrderView.as_view(),
        name="driver_order_complete",
    ),
    path(
        "driver-dashboard/orders/<int:pk>/respond/",
        DriverRespondToOrderView.as_view(),
        name="driver_order_respond",
    ),
]
