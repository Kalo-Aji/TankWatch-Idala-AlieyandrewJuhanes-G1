from django.urls import path

from dashboard.views import (
    AdminSupplierCreateView,
    AdminSupplierListView,
    AdminSupplierStatusView,
    AdminSupplierUpdateView,
    CustomAdminHomeView,
    CustomAdminTankFleetView,
    CustomAdminTankLevelView,
    CustomAdminTankStatusView,
    CustomAdminUserCreateView,
    CustomAdminUserDeleteView,
    CustomAdminUserListView,
    CustomAdminUserToggleStatusView,
    CustomAdminUserUpdateView,
)

app_name = "custom_admin"

urlpatterns = [
    path("", CustomAdminHomeView.as_view(), name="home"),
    path("users/", CustomAdminUserListView.as_view(), name="user_list"),
    path("users/create/", CustomAdminUserCreateView.as_view(), name="user_create"),
    path("users/<int:pk>/edit/", CustomAdminUserUpdateView.as_view(), name="user_edit"),
    path(
        "users/<int:pk>/toggle-status/",
        CustomAdminUserToggleStatusView.as_view(),
        name="user_toggle_status",
    ),
    path(
        "users/<int:pk>/delete/",
        CustomAdminUserDeleteView.as_view(),
        name="user_delete",
    ),
    path(
        "users/<int:pk>/tank-level/",
        CustomAdminTankLevelView.as_view(),
        name="user_tank_level",
    ),
    path("tanks/status/", CustomAdminTankStatusView.as_view(), name="tank_status"),
    path("tanks/", CustomAdminTankFleetView.as_view(), name="tanks"),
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
