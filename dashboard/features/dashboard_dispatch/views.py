from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError, transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect
from django.shortcuts import render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import TemplateView
from django.views.generic.edit import CreateView

from accounts.models import CustomUser
from dashboard.features.dashboard_dispatch.forms import SupplierDriverCreationForm
from dashboard.features.member_dashboard.models import LPGSupplyRequest, MemberTank
from dashboard.features.shared.access import RoleRequiredMixin


class SupplierDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/supplier_dashboard.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        drivers = CustomUser.objects.filter(
            role=CustomUser.Role.DRIVER,
            created_by=self.request.user,
        ).order_by("-date_joined")
        busy_driver_ids = LPGSupplyRequest.objects.filter(
            status__in=[
                LPGSupplyRequest.Status.ASSIGNED,
                LPGSupplyRequest.Status.DELIVERING,
            ],
            assigned_driver__isnull=False,
        ).values_list("assigned_driver_id", flat=True)
        context["drivers"] = drivers
        context["available_drivers"] = drivers.exclude(pk__in=busy_driver_ids)
        context["driver_count"] = context["drivers"].count()
        all_orders = LPGSupplyRequest.objects.select_related(
            "user", "accepted_by", "assigned_driver"
        )
        context["orders"] = all_orders.exclude(
            status=LPGSupplyRequest.Status.DELIVERED
        ).order_by("-created_at")
        context["order_count"] = all_orders.count()
        context["processing_order_count"] = LPGSupplyRequest.objects.filter(
            status__in=[
                LPGSupplyRequest.Status.PROCESSING,
                LPGSupplyRequest.Status.ACCEPTED,
                LPGSupplyRequest.Status.ASSIGNED,
                LPGSupplyRequest.Status.DELIVERING,
            ]
        ).count()
        return context


class SupplierOrderHistoryView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/supplier_order_history.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["orders"] = LPGSupplyRequest.objects.filter(
            status=LPGSupplyRequest.Status.DELIVERED
        ).select_related("user", "assigned_driver").order_by("-created_at")
        return context


class SupplierDriverCreateView(RoleRequiredMixin, CreateView):
    model = CustomUser
    form_class = SupplierDriverCreationForm
    template_name = "dashboard/supplier_driver_form.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_success_url(self):
        return reverse_lazy("supplier_dashboard")

    def form_valid(self, form):
        driver = form.save(commit=False)
        driver.role = CustomUser.Role.DRIVER
        driver.created_by = self.request.user
        driver.is_staff = False
        driver.is_superuser = False
        driver.save()
        messages.success(
            self.request,
            f"Driver account @{driver.username} was created successfully.",
        )
        return redirect("supplier_dashboard")


class DriverDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/driver_dashboard.html"
    allowed_roles = [CustomUser.Role.DRIVER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        supplier = self.request.user.created_by
        context["supplier_name"] = (
            supplier.get_full_name().strip() or supplier.username
            if supplier and supplier.role == CustomUser.Role.SUPPLIER
            else None
        )
        context["assigned_orders"] = LPGSupplyRequest.objects.filter(
            assigned_driver=self.request.user,
            status=LPGSupplyRequest.Status.ASSIGNED,
        ).select_related("user").order_by("-created_at")
        context["delivering_orders"] = LPGSupplyRequest.objects.filter(
            assigned_driver=self.request.user,
            status=LPGSupplyRequest.Status.DELIVERING,
        ).select_related("user").order_by("-created_at")
        return context


class SupplierAssignOrderView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def post(self, request, pk, *args, **kwargs):
        driver_id = request.POST.get("driver_id")
        if not driver_id:
            messages.error(request, "Select a driver before assigning the order.")
            return redirect("supplier_dashboard")

        with transaction.atomic():
            order = get_object_or_404(
                LPGSupplyRequest.objects.select_for_update(),
                pk=pk,
            )
            driver = get_object_or_404(
                CustomUser.objects.select_for_update(),
                pk=driver_id,
                role=CustomUser.Role.DRIVER,
                created_by=request.user,
                is_active=True,
            )
            if order.status not in {
                LPGSupplyRequest.Status.PROCESSING,
                LPGSupplyRequest.Status.ACCEPTED,
            }:
                messages.error(
                    request,
                    "Only processing or refused orders can be assigned.",
                )
                return redirect("supplier_dashboard")
            if LPGSupplyRequest.objects.select_for_update().filter(
                status__in=[
                    LPGSupplyRequest.Status.ASSIGNED,
                    LPGSupplyRequest.Status.DELIVERING,
                ],
                assigned_driver=driver,
            ).exists():
                messages.error(
                    request,
                    f"Driver @{driver.username} is already handling an order.",
                )
                return redirect("supplier_dashboard")
            order.assigned_driver = driver
            order.status = LPGSupplyRequest.Status.ASSIGNED
            try:
                with transaction.atomic():
                    order.save(update_fields=["assigned_driver", "status"])
            except IntegrityError:
                if LPGSupplyRequest.objects.filter(
                    assigned_driver=driver,
                    status__in=[
                        LPGSupplyRequest.Status.ASSIGNED,
                        LPGSupplyRequest.Status.DELIVERING,
                    ],
                ).exclude(pk=order.pk).exists():
                    messages.error(
                        request,
                        f"Driver @{driver.username} is already handling an order.",
                    )
                    return redirect("supplier_dashboard")
                raise
        messages.success(
            request,
            f"Order #{order.pk} was assigned to @{driver.username}.",
        )
        return redirect("supplier_dashboard")


class DriverRespondToOrderView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.DRIVER]

    def post(self, request, pk, *args, **kwargs):
        response = request.POST.get("response")
        with transaction.atomic():
            order = get_object_or_404(
                LPGSupplyRequest.objects.select_for_update(),
                pk=pk,
                assigned_driver=request.user,
                status=LPGSupplyRequest.Status.ASSIGNED,
            )
            if response == "accept":
                order.status = LPGSupplyRequest.Status.DELIVERING
                order.save(update_fields=["status"])
                message = f"You accepted order #{order.pk}. Its status is now Delivering."
            elif response == "refuse":
                order.assigned_driver = None
                order.status = LPGSupplyRequest.Status.ACCEPTED
                order.save(update_fields=["assigned_driver", "status"])
                message = f"You refused order #{order.pk}. It is available for reassignment."
            else:
                messages.error(request, "Choose Accept or Refuse.")
                return redirect("driver_dashboard")
        messages.success(request, message)
        return redirect("driver_dashboard")


class DriverCompleteOrderView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.DRIVER]

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            order = get_object_or_404(
                LPGSupplyRequest.objects.select_for_update(),
                pk=pk,
                assigned_driver=request.user,
                status=LPGSupplyRequest.Status.DELIVERING,
            )
            tank, _ = MemberTank.objects.get_or_create(user=order.user)
            tank = MemberTank.objects.select_for_update().get(pk=tank.pk)
            if order.request_type == LPGSupplyRequest.RequestType.REPLACEMENT:
                tank.tank_size = order.tank_size
                tank.capacity_kg = MemberTank.capacity_for_size(order.tank_size)
                tank.setup_complete = True
            tank.lpg_brand = order.lpg_brand
            tank.remaining_kg = tank.capacity_kg
            tank.save(
                update_fields=[
                    "tank_size",
                    "lpg_brand",
                    "capacity_kg",
                    "remaining_kg",
                    "setup_complete",
                ]
            )
            order.status = LPGSupplyRequest.Status.DELIVERED
            order.save(update_fields=["status"])
        messages.success(request, f"Order #{order.pk} was marked delivered.")
        return redirect("driver_dashboard")


class DashboardDispatchView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        user = request.user
        if user.is_administrator():
            return redirect("admin_dashboard")
        if user.is_supplier():
            return redirect("supplier_dashboard")
        if user.is_driver():
            return redirect("driver_dashboard")
        if user.is_member():
            tank, _ = MemberTank.objects.get_or_create(user=user)
            if not tank.setup_complete:
                return redirect("profile")
            return redirect("member_dashboard")
        messages.error(request, "Your account does not have a valid dashboard role.")
        return HttpResponseForbidden("Access denied.")


def page_not_found(request, exception):
    return render(request, "404.html", status=404)


def server_error(request):
    return render(request, "500.html", status=500)
