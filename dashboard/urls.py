from django.urls import path
from .views import (
    AdminDashboardView,
    DashboardDispatchView,
    MemberOrderDeleteView,
    LPGSupplyRequestView,
    MemberDashboardView,
    MemberOrderHistoryView,
    OperatorDashboardView,
    StaffOrderTrackingView,
    StaffOrderUpdateView,
)

urlpatterns = [
    path("", DashboardDispatchView.as_view(), name="dashboard_dispatch"),
    path("dashboard/", DashboardDispatchView.as_view(), name="dashboard"),
    path("dashboard/admin/", AdminDashboardView.as_view(), name="admin_dashboard"),
    path("dashboard/operator/", OperatorDashboardView.as_view(), name="operator_dashboard"),
    path("dashboard/member/", MemberDashboardView.as_view(), name="member_dashboard"),
    path(
        "dashboard/member/orders/",
        MemberOrderHistoryView.as_view(),
        name="member_order_history",
    ),
    path(
        "dashboard/member/orders/<int:pk>/delete/",
        MemberOrderDeleteView.as_view(),
        name="member_order_delete",
    ),
    path("dashboard/orders/", StaffOrderTrackingView.as_view(), name="order_tracking"),
    path(
        "dashboard/orders/<int:pk>/update/",
        StaffOrderUpdateView.as_view(),
        name="order_tracking_update",
    ),
    path(
        "dashboard/member/supply-request/",
        LPGSupplyRequestView.as_view(),
        name="member_supply_request",
    ),
]
