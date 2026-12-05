from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.features.user_management.forms import AdminUserCreationForm
from accounts.features.user_management.models import CustomUser, Supplier


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("supplier_name", "is_active", "created_at", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("supplier_name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    add_form = AdminUserCreationForm
    list_display = [
        "username",
        "email",
        "first_name",
        "last_name",
        "role",
        "contact_number",
        "is_staff",
    ]
    list_filter = ["role", "is_staff", "is_active", "date_joined"]
    fieldsets = UserAdmin.fieldsets + (
        ("TankWatch Profile", {"fields": ["role", "contact_number", "supplier"]}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "TankWatch Profile",
            {
                "fields": [
                    "email",
                    "first_name",
                    "last_name",
                    "role",
                    "contact_number",
                    "supplier",
                ]
            },
        ),
    )
