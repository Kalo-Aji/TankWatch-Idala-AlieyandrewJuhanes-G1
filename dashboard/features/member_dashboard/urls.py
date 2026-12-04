from django.urls import path

from dashboard.features.member_dashboard.views import (
    ConsumptionRecordDeleteView,
    ConsumptionRecordUpdateView,
    LPGSupplyRequestView,
    MemberDashboardView,
    MemberTankStatusView,
    MemberOrderHistoryView,
    MemberOrderDetailView,
    MemberOrderDeleteView,
)

urlpatterns = [
    path(
        "dashboard/member/supply-request/",
        LPGSupplyRequestView.as_view(),
        name="member_supply_request",
    ),
    path(
        "dashboard/member/tank-status/",
        MemberTankStatusView.as_view(),
        name="member_tank_status",
    ),
    path(
        "dashboard/member/consumption/<int:pk>/edit/",
        ConsumptionRecordUpdateView.as_view(),
        name="consumption_edit",
    ),
    path(
        "dashboard/member/consumption/<int:pk>/delete/",
        ConsumptionRecordDeleteView.as_view(),
        name="consumption_delete",
    ),
    path(
        "dashboard/member/",
        MemberDashboardView.as_view(),
        name="member_dashboard",
    ),
    path(
        "dashboard/member/order-history/",
        MemberOrderHistoryView.as_view(),
        name="member_order_history",
    ),
    path(
        "dashboard/member/orders/<int:pk>/",
        MemberOrderDetailView.as_view(),
        name="member_order_detail",
    ),
    path(
        "dashboard/member/orders/<int:pk>/cancel/",
        MemberOrderDeleteView.as_view(),
        name="member_order_delete",
    ),
]
