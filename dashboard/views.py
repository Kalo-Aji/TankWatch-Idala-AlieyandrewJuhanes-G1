from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView
from accounts.models import CustomUser
from dashboard.forms import (
    GasConsumptionForm,
    LPGOrderTrackingForm,
    LPGSupplyRequestForm,
)
from dashboard.models import ConsumptionRecord, LPGSupplyRequest, MemberTank
from dashboard.pricing import (
    ORDER_PRICE_ESTIMATES,
    estimate_order_total,
)


class DashboardDispatchView(LoginRequiredMixin, View):
    """
    Directs each authenticated user to their role-specific dashboard.
    """
    def get(self, request, *args, **kwargs):
        user = request.user
        if user.is_administrator():
            return redirect("admin_dashboard")
        elif user.is_operator():
            return redirect("operator_dashboard")
        elif user.is_member():
            tank, _ = MemberTank.objects.get_or_create(user=user)
            if not tank.setup_complete:
                return redirect("profile")
            return redirect("member_dashboard")
        messages.error(request, "Your account does not have a valid dashboard role.")
        return redirect("login")


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    Ensures that a user can only access dashboards intended for their role.
    If a user attempts to type another role's URL directly, access is blocked
    and they are redirected to their own dashboard with a clear error message.
    """
    allowed_roles = []

    def test_func(self):
        user = self.request.user
        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        return user.role in self.allowed_roles

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()

        messages.error(
            self.request,
            "Access Denied: You do not have permission to access that dashboard."
        )
        return redirect("dashboard_dispatch")


class AdminDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/admin_dashboard.html"
    allowed_roles = [CustomUser.Role.ADMIN]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_users = CustomUser.objects.all().order_by("-date_joined")
        context["total_users"] = all_users.count()
        context["admin_count"] = all_users.filter(role=CustomUser.Role.ADMIN).count()
        context["operator_count"] = all_users.filter(role=CustomUser.Role.OPERATOR).count()
        context["member_count"] = all_users.filter(
            role__in=[CustomUser.Role.MEMBER, CustomUser.Role.STUDENT]
        ).count()
        context["recent_users"] = all_users[:10]
        context["role_title"] = "System Administrator"
        return context


class OperatorDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/operator_dashboard.html"
    allowed_roles = [CustomUser.Role.OPERATOR]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # LPG Gas Tank Telemetry dataset for TankWatch
        context["tanks"] = [
            {"id": "LPG-01", "name": "Domestic Cooking Gas (50kg Bank)", "type": "LPG Cylinders", "capacity": "2,500 kg", "current_volume": "1,950 kg", "level": 78, "status": "Optimal", "badge": "success", "temp": "26.1°C", "ullage": "550 kg"},
            {"id": "LPG-02", "name": "Commercial Kitchen Supply", "type": "Bulk LPG Manifold", "capacity": "5,000 kg", "current_volume": "3,100 kg", "level": 62, "status": "Stable", "badge": "info", "temp": "25.4°C", "ullage": "1,900 kg"},
            {"id": "LPG-03", "name": "Laundry Boiler Gas Tank", "type": "Industrial LPG", "capacity": "10,000 kg", "current_volume": "8,600 kg", "level": 86, "status": "High Stock", "badge": "success", "temp": "27.0°C", "ullage": "1,400 kg"},
            {"id": "LPG-04", "name": "Residential Household Reserve", "type": "11kg Cylinders", "capacity": "550 kg", "current_volume": "132 kg", "level": 24, "status": "Low — Refill Soon", "badge": "warning", "temp": "25.8°C", "ullage": "418 kg"},
        ]
        context["active_alarms"] = 1
        context["pumps_active"] = 4
        context["role_title"] = "LPG Tank Monitoring Technician"
        return context


class MemberDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/member_dashboard.html"
    allowed_roles = [CustomUser.Role.MEMBER, CustomUser.Role.STUDENT]

    def get(self, request, *args, **kwargs):
        tank, _ = MemberTank.objects.get_or_create(user=request.user)
        if not tank.setup_complete:
            return redirect("profile")
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tank = kwargs.get("tank")
        if tank is None:
            tank, _ = MemberTank.objects.get_or_create(user=self.request.user)
        consumption_form = kwargs.get("consumption_form")
        if consumption_form is None:
            consumption_form = GasConsumptionForm(
                remaining_kg=tank.remaining_kg,
            )
        today = timezone.localdate()
        daily_usage = (
            ConsumptionRecord.objects.filter(
                user=self.request.user,
                created_at__date=today,
            ).aggregate(total=Sum("amount_kg"))["total"]
            or Decimal("0.00")
        )
        context["tank"] = tank
        context["remaining_percent"] = tank.level_percent
        context["daily_usage"] = daily_usage
        context["consumption_form"] = consumption_form
        context["consumption_records"] = ConsumptionRecord.objects.filter(
            user=self.request.user
        )[:10]
        context["lpg_supply_requests"] = LPGSupplyRequest.objects.filter(
            user=self.request.user
        )[:5]
        context["has_active_supply_order"] = LPGSupplyRequest.objects.filter(
            user=self.request.user,
            status__in=[
                LPGSupplyRequest.Status.PREPARING,
                LPGSupplyRequest.Status.READY_TO_GO,
            ],
        ).exists()
        context["supply_request_form"] = LPGSupplyRequestForm(
            initial={
                "tank_size": tank.tank_size,
                "lpg_brand": tank.lpg_brand,
            }
        )
        context["order_price_estimates"] = ORDER_PRICE_ESTIMATES
        context["selected_refill_estimate"] = estimate_order_total(
            LPGSupplyRequest.RequestType.REFILL,
            tank.tank_size,
        )
        context["selected_replacement_estimate"] = estimate_order_total(
            LPGSupplyRequest.RequestType.REPLACEMENT,
            tank.tank_size,
        )
        context["role_title"] = "LPG Supply Monitor / Subscriber"
        context["assigned_tank"] = (
            f"{tank.get_lpg_brand_display()} {tank.get_tank_size_display()} LPG cylinder"
        )
        return context

    def post(self, request, *args, **kwargs):
        tank, _ = MemberTank.objects.get_or_create(user=request.user)
        if not tank.setup_complete:
            return redirect("profile")

        with transaction.atomic():
            tank = get_object_or_404(
                MemberTank.objects.select_for_update(),
                pk=tank.pk,
                user=request.user,
            )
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
                    f"{amount:.2f} kg of LPG consumption recorded.",
                )
                return redirect("member_dashboard")

        messages.error(request, "Please enter a valid amount within your remaining tank balance.")
        return self.render_to_response(
            self.get_context_data(tank=tank, consumption_form=form)
        )


class LPGSupplyRequestView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.MEMBER, CustomUser.Role.STUDENT]

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.role in self.allowed_roles

    def post(self, request, *args, **kwargs):
        tank = MemberTank.objects.filter(user=request.user).first()
        if tank is None or not tank.setup_complete:
            return redirect("profile")

        form = LPGSupplyRequestForm(
            request.POST,
            initial={
                "tank_size": tank.tank_size,
                "lpg_brand": tank.lpg_brand,
            },
        )
        if not form.is_valid():
            messages.error(
                request,
                "Choose a request type, tank size, and LPG supplier / brand.",
            )
            return redirect("member_dashboard")

        try:
            with transaction.atomic():
                tank = get_object_or_404(
                    MemberTank.objects.select_for_update(),
                    pk=tank.pk,
                    user=request.user,
                )
                if not tank.setup_complete:
                    return redirect("profile")
                if (
                    form.cleaned_data["request_type"]
                    == LPGSupplyRequest.RequestType.REPLACEMENT
                    and tank.level_percent > Decimal("15")
                ):
                    messages.error(
                        request,
                        "Cylinder replacement requests are available when your tank is at 15% or lower.",
                    )
                    return redirect("member_dashboard")

                if LPGSupplyRequest.objects.filter(
                    user=request.user,
                    status__in=[
                        LPGSupplyRequest.Status.PREPARING,
                        LPGSupplyRequest.Status.READY_TO_GO,
                    ],
                ).exists():
                    messages.error(
                        request,
                        "You already have an LPG order in progress. You can place another after it is delivered.",
                    )
                    return redirect("member_dashboard")

                supply_request = LPGSupplyRequest.objects.create(
                    user=request.user,
                    active_owner=request.user,
                    request_type=form.cleaned_data["request_type"],
                    tank_size=form.cleaned_data["tank_size"],
                    lpg_brand=form.cleaned_data["lpg_brand"],
                    preferred_delivery_at=form.cleaned_data["preferred_delivery_at"],
                    estimated_total=estimate_order_total(
                        form.cleaned_data["request_type"],
                        form.cleaned_data["tank_size"],
                    ),
                )
        except IntegrityError:
            if LPGSupplyRequest.objects.filter(active_owner=request.user).exists():
                messages.error(
                    request,
                    "You already have an LPG order in progress. You can place another after it is delivered.",
                )
                return redirect("member_dashboard")
            raise

        messages.success(
            request,
            f"Your {supply_request.get_request_type_display().lower()} request is being prepared. "
            "Track its status and delivery time on your dashboard.",
        )
        return redirect("member_dashboard")


class MemberOrderHistoryView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/order_history.html"
    allowed_roles = [CustomUser.Role.MEMBER, CustomUser.Role.STUDENT]

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.role in self.allowed_roles

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["orders"] = LPGSupplyRequest.objects.filter(
            user=self.request.user
        ).order_by("-created_at")
        return context


class MemberOrderDeleteView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.MEMBER, CustomUser.Role.STUDENT]

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.role in self.allowed_roles

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            order = get_object_or_404(
                LPGSupplyRequest.objects.select_for_update(),
                pk=pk,
                user=request.user,
            )
            if order.status != LPGSupplyRequest.Status.PREPARING:
                messages.error(
                    request,
                    "Only orders that are still preparing can be deleted.",
                )
                return redirect("member_order_history")

            order.delete()

        messages.success(request, "Your preparing order was deleted.")
        return redirect("member_order_history")


class StaffOrderTrackingView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/order_tracking.html"
    allowed_roles = [CustomUser.Role.ADMIN, CustomUser.Role.OPERATOR]

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.role in self.allowed_roles

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        orders = LPGSupplyRequest.objects.select_related("user")
        context["order_rows"] = [
            {
                "order": order,
                "form": LPGOrderTrackingForm(instance=order),
            }
            for order in orders
        ]
        return context


class StaffOrderUpdateView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.ADMIN, CustomUser.Role.OPERATOR]

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.role in self.allowed_roles

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            order = get_object_or_404(
                LPGSupplyRequest.objects.select_for_update(),
                pk=pk,
            )
            form = LPGOrderTrackingForm(request.POST, instance=order)
            if not form.is_valid():
                messages.error(
                    request,
                    "Could not update order tracking: "
                    + " ".join(
                        str(error)
                        for errors in form.errors.values()
                        for error in errors
                    ),
                )
                return redirect("order_tracking")

            updated_order = form.save(commit=False)
            if updated_order.status == LPGSupplyRequest.Status.DELIVERED:
                updated_order.active_owner = None
            updated_order.save()

        messages.success(request, "Order tracking details updated.")
        return redirect("order_tracking")
