from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError, transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect
from django.shortcuts import render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import TemplateView, UpdateView
from django.views.generic.edit import CreateView

from accounts.models import CustomUser
from dashboard.features.dashboard_dispatch.forms import (
    SupplierDriverCreationForm,
    SupplierDriverEditForm,
    SupplierProductForm,
)
from dashboard.features.member_dashboard.models import (
    LPGProduct,
    LPGSupplyRequest,
    MemberTank,
)
from dashboard.features.shared.access import RoleRequiredMixin


class SupplierDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/supplier_dashboard.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        drivers = CustomUser.objects.filter(
            role=CustomUser.Role.DRIVER,
            supplier_id=self.request.user.supplier_id,
        ).order_by("-date_joined")
        busy_driver_ids = LPGSupplyRequest.objects.filter(
            supplier_id=self.request.user.supplier_id,
            status__in=[
                LPGSupplyRequest.Status.ASSIGNED,
                LPGSupplyRequest.Status.DELIVERING,
            ],
            assigned_driver__isnull=False,
        ).values_list("assigned_driver_id", flat=True)
        context["drivers"] = drivers
        context["available_drivers"] = drivers.filter(
            is_active=True
        ).exclude(pk__in=busy_driver_ids)
        context["driver_count"] = context["drivers"].count()
        all_orders = LPGSupplyRequest.objects.select_related(
            "user", "accepted_by", "assigned_driver", "product", "supplier"
        ).filter(supplier_id=self.request.user.supplier_id)
        context["orders"] = all_orders.exclude(
            status=LPGSupplyRequest.Status.DELIVERED
        ).order_by("-created_at")
        context["order_count"] = all_orders.count()
        context["processing_order_count"] = all_orders.filter(
            status__in=[
                LPGSupplyRequest.Status.PROCESSING,
                LPGSupplyRequest.Status.ACCEPTED,
                LPGSupplyRequest.Status.ASSIGNED,
                LPGSupplyRequest.Status.DELIVERING,
            ]
        ).count()
        context["products"] = LPGProduct.objects.filter(
            supplier_id=self.request.user.supplier_id
        ).order_by("product_name", "tank_size")
        context["product_count"] = context["products"].count()
        return context


class SupplierOrderHistoryView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/supplier_order_history.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["orders"] = LPGSupplyRequest.objects.filter(
            supplier_id=self.request.user.supplier_id,
            status=LPGSupplyRequest.Status.DELIVERED
        ).select_related(
            "user", "assigned_driver", "product", "supplier"
        ).order_by("-created_at")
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
        driver.supplier = self.request.user.supplier
        driver.is_staff = False
        driver.is_superuser = False
        driver.save()
        messages.success(
            self.request,
            f"Driver account @{driver.username} was created successfully.",
        )
        return redirect("supplier_dashboard")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = "Create Driver Account"
        return context


class SupplierDriverUpdateView(RoleRequiredMixin, UpdateView):
    model = CustomUser
    form_class = SupplierDriverEditForm
    template_name = "dashboard/supplier_driver_form.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_queryset(self):
        return CustomUser.objects.filter(
            role=CustomUser.Role.DRIVER,
            supplier_id=self.request.user.supplier_id,
        )

    def get_success_url(self):
        return reverse_lazy("supplier_dashboard")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Driver account @{self.object.username} was updated.",
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = f"Edit Driver: @{self.object.username}"
        return context


class SupplierDriverStatusView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            driver = get_object_or_404(
                CustomUser.objects.select_for_update(),
                pk=pk,
                role=CustomUser.Role.DRIVER,
                supplier_id=request.user.supplier_id,
            )
            if driver.is_active and LPGSupplyRequest.objects.filter(
                assigned_driver=driver,
                status__in=[
                    LPGSupplyRequest.Status.ASSIGNED,
                    LPGSupplyRequest.Status.DELIVERING,
                ],
            ).exists():
                messages.error(
                    request,
                    "This driver is handling an active order and cannot be deactivated yet.",
                )
                return redirect("supplier_dashboard")
            driver.is_active = not driver.is_active
            driver.save(update_fields=["is_active"])
        status = "activated" if driver.is_active else "deactivated"
        messages.success(request, f"Driver @{driver.username} was {status}.")
        return redirect("supplier_dashboard")


class SupplierProductListView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/supplier_products.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["products"] = LPGProduct.objects.filter(
            supplier_id=self.request.user.supplier_id
        ).order_by("product_name", "tank_size")
        return context


class SupplierProductCreateView(RoleRequiredMixin, CreateView):
    model = LPGProduct
    form_class = SupplierProductForm
    template_name = "dashboard/supplier_product_form.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = LPGProduct(supplier=self.request.user.supplier)
        return kwargs

    def get_success_url(self):
        return reverse_lazy("supplier_products")

    def form_valid(self, form):
        form.instance.supplier = self.request.user.supplier
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Product {self.object.product_name} was created.",
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = "Create LPG Product"
        return context


class SupplierProductUpdateView(RoleRequiredMixin, UpdateView):
    model = LPGProduct
    form_class = SupplierProductForm
    template_name = "dashboard/supplier_product_form.html"
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def get_queryset(self):
        return LPGProduct.objects.filter(
            supplier_id=self.request.user.supplier_id
        )

    def get_success_url(self):
        return reverse_lazy("supplier_products")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Product {self.object.product_name} was updated.",
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = f"Edit Product: {self.object.product_name}"
        return context


class SupplierProductStatusView(RoleRequiredMixin, View):
    allowed_roles = [CustomUser.Role.SUPPLIER]

    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            product = get_object_or_404(
                LPGProduct.objects.select_for_update(),
                pk=pk,
                supplier_id=request.user.supplier_id,
            )
            product.is_active = not product.is_active
            product.save(update_fields=["is_active", "updated_at"])
        status = "activated" if product.is_active else "deactivated"
        messages.success(request, f"Product {product.product_name} was {status}.")
        return redirect("supplier_products")


class DriverDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/driver_dashboard.html"
    allowed_roles = [CustomUser.Role.DRIVER]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        supplier = self.request.user.supplier
        context["supplier_name"] = supplier.supplier_name if supplier else None
        context["supplier_logo_url"] = (
            supplier.supplier_logo_url if supplier else ""
        )
        context["assigned_orders"] = LPGSupplyRequest.objects.filter(
            assigned_driver=self.request.user,
            supplier_id=self.request.user.supplier_id,
            status=LPGSupplyRequest.Status.ASSIGNED,
        ).select_related("user", "product", "supplier").order_by("-created_at")
        context["delivering_orders"] = LPGSupplyRequest.objects.filter(
            assigned_driver=self.request.user,
            supplier_id=self.request.user.supplier_id,
            status=LPGSupplyRequest.Status.DELIVERING,
        ).select_related("user", "product", "supplier").order_by("-created_at")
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
                supplier_id=request.user.supplier_id,
            )
            driver = get_object_or_404(
                CustomUser.objects.select_for_update(),
                pk=driver_id,
                role=CustomUser.Role.DRIVER,
                supplier_id=request.user.supplier_id,
                is_active=True,
            )
            if (
                order.product_id
                and order.product.supplier_id != request.user.supplier_id
            ):
                return HttpResponseForbidden("Order product ownership mismatch.")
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
                supplier_id=request.user.supplier_id,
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
                supplier_id=request.user.supplier_id,
                status=LPGSupplyRequest.Status.DELIVERING,
            )
            tank, _ = MemberTank.objects.get_or_create(user=order.user)
            tank = MemberTank.objects.select_for_update().get(pk=tank.pk)
            if order.request_type == LPGSupplyRequest.RequestType.REPLACEMENT:
                tank.tank_size = order.tank_size
                tank.capacity_kg = MemberTank.capacity_for_size(order.tank_size)
                tank.setup_complete = True
            if order.product_id:
                tank.product = order.product
                tank.lpg_brand = order.product.product_name
            else:
                tank.lpg_brand = order.lpg_brand
            tank.remaining_kg = tank.capacity_kg
            tank.save(
                update_fields=[
                    "product",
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
            if user.is_active and user.supplier_id and user.supplier.is_active:
                return redirect("supplier_dashboard")
            messages.error(request, "Your supplier account is inactive or unassigned.")
            return HttpResponseForbidden("Supplier access is unavailable.")
        if user.is_driver():
            if user.is_active and user.supplier_id and user.supplier.is_active:
                return redirect("driver_dashboard")
            messages.error(request, "Your supplier account is inactive or unassigned.")
            return HttpResponseForbidden("Driver access is unavailable.")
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
