from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views import View
from django.views.generic import TemplateView

from accounts.models import CustomUser
from dashboard.features.member_dashboard.forms import (
    ConsumptionRecordForm,
    GasConsumptionForm,
    LPGSupplyRequestForm,
)
from dashboard.features.member_dashboard.models import (
    ConsumptionRecord,
    LPGProduct,
    LPGSupplyRequest,
    MemberTank,
)
from dashboard.pricing import estimate_order_price
from dashboard.features.shared.access import RoleRequiredMixin


class MemberDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/member_dashboard.html"
    allowed_roles = [CustomUser.Role.MEMBER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tank = context.get("tank")
        if tank is None:
            tank, _ = MemberTank.objects.get_or_create(user=self.request.user)

        consumption_form = context.get("consumption_form")
        if consumption_form is None:
            consumption_form = GasConsumptionForm(remaining_kg=tank.remaining_kg)

        today = timezone.localdate()
        context["tank"] = tank
        context["remaining_percent"] = tank.level_percent
        context["daily_usage"] = (
            ConsumptionRecord.objects.filter(
                user=self.request.user,
                created_at__date=today,
            ).aggregate(total=Sum("amount_kg"))["total"]
            or Decimal("0.00")
        )
        context["consumption_records"] = ConsumptionRecord.objects.filter(
            user=self.request.user
        )
        context["consumption_form"] = consumption_form
        context["lpg_supply_requests"] = LPGSupplyRequest.objects.filter(
            user=self.request.user
        ).exclude(status=LPGSupplyRequest.Status.DELIVERED)[:5]
        context["has_processing_supply_request"] = LPGSupplyRequest.objects.filter(
            user=self.request.user,
            status=LPGSupplyRequest.Status.PROCESSING,
        ).exists()
        context["supply_request_form"] = LPGSupplyRequestForm(
            current_tank=tank,
            initial={
                "product": tank.product_id,
            }
        )
        context["has_active_products"] = LPGProduct.objects.filter(
            is_active=True,
            supplier__is_active=True,
        ).exists()
        context["role_title"] = "LPG Supply Monitor / Subscriber"
        context["assigned_tank"] = f"{tank.capacity_kg:.2f} kg LPG Cylinder"
        return context

    def post(self, request, *args, **kwargs):
        tank, _ = MemberTank.objects.get_or_create(user=request.user)

        with transaction.atomic():
            tank = MemberTank.objects.select_for_update().get(pk=tank.pk)
            form = GasConsumptionForm(
                request.POST,
                remaining_kg=tank.remaining_kg,
            )
            if form.is_valid():
                amount = form.cleaned_data["amount_kg"]
                tank.remaining_kg -= amount
                tank.save(update_fields=["remaining_kg"])
                ConsumptionRecord.objects.create(
                    user=request.user,
                    amount_kg=amount,
                )
                messages.success(
                    request,
                    f"{amount:.2f} kg of gas consumption recorded.",
                )
                return redirect("member_dashboard")

        return self.render_to_response(
            self.get_context_data(tank=tank, consumption_form=form)
        )


class ConsumptionRecordUpdateView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.MEMBER]
    template_name = "dashboard/edit_consumption.html"

    def get(self, request, *args, **kwargs):
        record = get_object_or_404(
            ConsumptionRecord,
            pk=kwargs["pk"],
            user=request.user,
        )
        tank, _ = MemberTank.objects.get_or_create(user=request.user)
        allowed_amount = min(tank.capacity_kg, tank.remaining_kg + record.amount_kg)
        form = ConsumptionRecordForm(
            remaining_kg=allowed_amount,
            initial={"amount_kg": record.amount_kg},
        )
        return render(
            request,
            self.template_name,
            {"record": record, "tank": tank, "form": form},
        )

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            tank, _ = MemberTank.objects.get_or_create(user=request.user)
            tank = MemberTank.objects.select_for_update().get(pk=tank.pk)
            record = get_object_or_404(
                ConsumptionRecord.objects.select_for_update(),
                pk=kwargs["pk"],
                user=request.user,
            )
            allowed_amount = min(
                tank.capacity_kg,
                tank.remaining_kg + record.amount_kg,
            )
            form = ConsumptionRecordForm(
                request.POST,
                remaining_kg=allowed_amount,
            )
            if form.is_valid():
                new_amount = form.cleaned_data["amount_kg"]
                tank.remaining_kg = min(
                    tank.capacity_kg,
                    tank.remaining_kg + record.amount_kg - new_amount,
                )
                tank.save(update_fields=["remaining_kg"])
                record.amount_kg = new_amount
                record.save(update_fields=["amount_kg"])
                messages.success(request, "Consumption record updated successfully.")
                return redirect("member_dashboard")

        return render(
            request,
            self.template_name,
            {
                "record": record,
                "tank": tank,
                "form": form,
            },
        )


class ConsumptionRecordDeleteView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.MEMBER]

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            tank, _ = MemberTank.objects.get_or_create(user=request.user)
            tank = MemberTank.objects.select_for_update().get(pk=tank.pk)
            record = get_object_or_404(
                ConsumptionRecord.objects.select_for_update(),
                pk=kwargs["pk"],
                user=request.user,
            )
            tank.remaining_kg = min(
                tank.capacity_kg,
                tank.remaining_kg + record.amount_kg,
            )
            tank.save(update_fields=["remaining_kg"])
            record.delete()

        messages.success(request, "Consumption record deleted and tank balance restored.")
        return redirect("member_dashboard")


class LPGSupplyRequestView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.MEMBER]

    def post(self, request, *args, **kwargs):
        tank = MemberTank.objects.filter(user=request.user).first()
        if tank is None or not tank.setup_complete:
            return redirect("profile")

        form = LPGSupplyRequestForm(
            request.POST,
            current_tank=tank,
        )
        if not form.is_valid():
            errors = [
                str(error)
                for field_errors in form.errors.values()
                for error in field_errors
            ]
            messages.error(
                request,
                "Could not place your order: " + " ".join(errors),
            )
            return redirect("member_dashboard")

        with transaction.atomic():
            tank = get_object_or_404(
                MemberTank.objects.select_for_update(),
                pk=tank.pk,
                user=request.user,
            )
            if not tank.setup_complete:
                return redirect("profile")
            product = get_object_or_404(
                LPGProduct.objects.select_for_update().filter(
                    is_active=True,
                    supplier__is_active=True,
                ),
                pk=form.cleaned_data["product"].pk,
            )
            request_type = form.cleaned_data["request_type"]
            if (
                request_type == LPGSupplyRequest.RequestType.REFILL
                and product.tank_size != tank.tank_size
            ):
                messages.error(
                    request,
                    "Choose a product that matches your current tank size for a refill.",
                )
                return redirect("member_dashboard")
            if (
                request_type == LPGSupplyRequest.RequestType.REPLACEMENT
                and tank.level_percent > Decimal("15")
            ):
                messages.error(
                    request,
                    "Cylinder replacement requests are available when your tank is at 15% or lower.",
                )
                return redirect("member_dashboard")

            supply_request = LPGSupplyRequest.objects.create(
                user=request.user,
                request_type=request_type,
                product=product,
                supplier=product.supplier,
                tank_size=product.tank_size,
                lpg_brand=product.product_name,
                estimated_total=estimate_order_price(
                    request_type,
                    product,
                ),
            )

        messages.success(
            request,
            "Your order has been placed successfully.",
        )
        return redirect("member_dashboard")


class MemberOrderHistoryView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/order_history.html"
    allowed_roles = [CustomUser.Role.MEMBER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["orders"] = LPGSupplyRequest.objects.filter(
            user=self.request.user,
            status=LPGSupplyRequest.Status.DELIVERED,
        ).select_related(
            "assigned_driver", "product", "supplier"
        ).order_by("-created_at")
        return context


class MemberOrderDetailView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/order_detail.html"
    allowed_roles = [CustomUser.Role.MEMBER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order = get_object_or_404(
            LPGSupplyRequest.objects.select_related(
                "assigned_driver", "product", "supplier"
            ),
            pk=self.kwargs["pk"],
            user=self.request.user,
        )
        context["order"] = order
        context["order_price"] = (
            order.estimated_total
            if order.estimated_total is not None
            else (
                estimate_order_price(order.request_type, order.product)
                if order.product_id
                else None
            )
        )
        context["order_price_display"] = (
            format(context["order_price"], ",.2f")
            if context["order_price"] is not None
            else None
        )
        context["order_quantity"] = (
            "7 kg"
            if order.tank_size == MemberTank.TankSize.SMALL
            else f"{order.tank_size} kg"
        )
        if order.status == LPGSupplyRequest.Status.DELIVERED:
            context["status_label"] = "Delivered"
        elif order.status in {
            LPGSupplyRequest.Status.ASSIGNED,
            LPGSupplyRequest.Status.DELIVERING,
        }:
            context["status_label"] = "Ongoing"
        else:
            context["status_label"] = "Processing"
        context["can_cancel_order"] = order.status not in {
            LPGSupplyRequest.Status.DELIVERING,
            LPGSupplyRequest.Status.DELIVERED,
        }
        return context


class MemberOrderDeleteView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.MEMBER]

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            order = get_object_or_404(
                LPGSupplyRequest.objects.select_for_update(),
                pk=pk,
                user=request.user,
            )
            if order.status in {
                LPGSupplyRequest.Status.DELIVERING,
                LPGSupplyRequest.Status.DELIVERED,
            }:
                messages.error(
                    request,
                    "Orders that are delivering or delivered cannot be cancelled.",
                )
                return redirect("member_order_detail", pk=order.pk)
            order.delete()

        messages.success(request, "Your order was cancelled.")
        return redirect("member_dashboard")


@method_decorator(never_cache, name="dispatch")
class MemberTankStatusView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.MEMBER]

    def get(self, request, *args, **kwargs):
        tank = get_object_or_404(
            MemberTank.objects.select_related("product__supplier"),
            user=request.user,
        )
        delivered_orders = list(
            LPGSupplyRequest.objects.filter(
                user=request.user,
                status=LPGSupplyRequest.Status.DELIVERED,
                delivery_notification_shown=False,
            ).values("id", "request_type")
        )

        return JsonResponse(
            {
                "level_percent": float(tank.level_percent),
                "remaining_kg": f"{tank.remaining_kg:.2f}",
                "capacity_kg": f"{tank.capacity_kg:.2f}",
                "tank_size": tank.get_tank_size_display(),
                "lpg_brand": tank.get_lpg_brand_display(),
                "supplier_name": (
                    tank.product.supplier.supplier_name if tank.product_id else ""
                ),
                "delivered_orders": delivered_orders,
            }
        )

    def post(self, request, *args, **kwargs):
        order_ids = request.POST.getlist("order_ids")
        try:
            order_ids = {int(order_id) for order_id in order_ids}
        except ValueError:
            return JsonResponse({"error": "Invalid order IDs."}, status=400)

        if any(order_id <= 0 for order_id in order_ids):
            return JsonResponse({"error": "Invalid order IDs."}, status=400)

        acknowledged = LPGSupplyRequest.objects.filter(
            pk__in=order_ids,
            user=request.user,
            status=LPGSupplyRequest.Status.DELIVERED,
            delivery_notification_shown=False,
        ).update(delivery_notification_shown=True)
        return JsonResponse({"acknowledged": acknowledged})
