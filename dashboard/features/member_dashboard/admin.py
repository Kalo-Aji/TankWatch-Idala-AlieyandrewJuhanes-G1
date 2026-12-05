from django.contrib import admin

from dashboard.features.member_dashboard.models import (
    ConsumptionRecord,
    LPGProduct,
    MemberTank,
)


@admin.register(LPGProduct)
class LPGProductAdmin(admin.ModelAdmin):
    list_display = (
        "product_name",
        "supplier",
        "tank_size",
        "refill_price",
        "replacement_price",
        "is_active",
    )
    list_filter = ("supplier", "tank_size", "is_active")
    search_fields = ("product_name", "supplier__supplier_name")


@admin.register(MemberTank)
class MemberTankAdmin(admin.ModelAdmin):
    list_display = ("user", "capacity_kg", "remaining_kg")
    search_fields = ("user__username",)


@admin.register(ConsumptionRecord)
class ConsumptionRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "amount_kg", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__username",)
