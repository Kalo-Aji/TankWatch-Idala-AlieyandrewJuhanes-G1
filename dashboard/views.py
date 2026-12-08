from decimal import Decimal, ROUND_HALF_UP
import sys

import django
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import (
    CreateView,
    FormView,
    ListView,
    TemplateView,
    UpdateView,
)

from accounts.forms import AdminUserCreationForm, AdminUserEditForm
from accounts.models import CustomUser, Supplier
from dashboard.access import AdminOnlyMixin, RoleRequiredMixin
from dashboard.forms import (
    ConsumptionRecordForm,
    GasConsumptionForm,
    LPGSupplyRequestForm,
    SupplierDriverCreationForm,
    SupplierDriverEditForm,
    SupplierForm,
    SupplierProductForm,
    TankLevelAdjustmentForm,
)
from dashboard.models import (
    ConsumptionRecord,
    LPGProduct,
    LPGSupplyRequest,
    MemberTank,
)
from dashboard.pricing import estimate_order_price

MEMBER_ROLES = [CustomUser.Role.MEMBER]


def _has_open_orders(supplier):
    return LPGSupplyRequest.objects.filter(supplier=supplier).exclude(
        status=LPGSupplyRequest.Status.DELIVERED
    ).exists()


def _is_active_admin(user):
    return user.is_active and (
        user.role == CustomUser.Role.ADMIN or user.is_superuser
    )


def _active_admins(excluding_pk=None):
    admins = CustomUser.objects.filter(is_active=True).filter(
        Q(role=CustomUser.Role.ADMIN) | Q(is_superuser=True)
    )
    if excluding_pk is not None:
        admins = admins.exclude(pk=excluding_pk)
    return admins


def get_member_tanks():
    member_ids = list(
        CustomUser.objects.filter(role__in=MEMBER_ROLES).values_list("id", flat=True)
    )
    existing_user_ids = set(
        MemberTank.objects.filter(user_id__in=member_ids).values_list(
            "user_id",
            flat=True,
        )
    )
    MemberTank.objects.bulk_create(
        [
            MemberTank(user_id=user_id)
            for user_id in member_ids
            if user_id not in existing_user_ids
        ],
        ignore_conflicts=True,
    )
    return (
        MemberTank.objects.filter(user__role__in=MEMBER_ROLES)
        .select_related("user")
        .order_by("user__username")
    )


def serialize_member_tanks(tanks):
    return [
        {
            "user_id": tank.user_id,
            "name": tank.user.get_full_name() or tank.user.username,
            "username": tank.user.username,
            "role": tank.user.get_role_display(),
            "level_percent": float(tank.level_percent),
            "remaining_kg": f"{tank.remaining_kg:.2f}",
            "capacity_kg": f"{tank.capacity_kg:.2f}",
        }
        for tank in tanks
    ]


class CustomAdminHomeView(AdminOnlyMixin, TemplateView):
    template_name = "admin_custom/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_users = CustomUser.objects.all().order_by("-date_joined")
        context["total_users"] = all_users.count()
        context["admin_count"] = all_users.filter(
            role=CustomUser.Role.ADMIN
        ).count()
        context["supplier_count"] = Supplier.objects.count()
        context["driver_count"] = all_users.filter(
            role=CustomUser.Role.DRIVER
        ).count()
        context["member_count"] = all_users.filter(
            role=CustomUser.Role.MEMBER
        ).count()
        context["active_users"] = all_users.filter(is_active=True).count()
        context["inactive_users"] = all_users.filter(is_active=False).count()
        context["recent_users"] = all_users[:8]
        context["django_version"] = django.get_version()
        context["python_version"] = sys.version.split()[0]
        context["db_engine"] = settings.DATABASES["default"]["ENGINE"].split(".")[-1]
        context["debug_mode"] = settings.DEBUG
        return context


class AdminSupplierListView(AdminOnlyMixin, ListView):
    model = Supplier
    template_name = "admin_custom/supplier_list.html"
    context_object_name = "suppliers"

    def get_queryset(self):
        return Supplier.objects.annotate(
            account_count=Count("accounts", distinct=True),
            driver_count=Count(
                "accounts",
                filter=Q(accounts__role=CustomUser.Role.DRIVER),
                distinct=True,
            ),
            product_count=Count("products", distinct=True),
            order_count=Count("orders", distinct=True),
        ).order_by("supplier_name")


class AdminSupplierCreateView(AdminOnlyMixin, CreateView):
    model = Supplier
    form_class = SupplierForm
    template_name = "admin_custom/supplier_form.html"
    success_url = reverse_lazy("custom_admin:supplier_list")

    def form_valid(self, form):
        supplier = form.save()
        messages.success(
            self.request,
            f"Supplier {supplier.supplier_name} was created successfully.",
        )
        return redirect(self.success_url)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = "Create Supplier"
        return context


class AdminSupplierUpdateView(AdminOnlyMixin, UpdateView):
    model = Supplier
    form_class = SupplierForm
    template_name = "admin_custom/supplier_form.html"
    success_url = reverse_lazy("custom_admin:supplier_list")

    def form_valid(self, form):
        if (
            self.object.is_active
            and not form.cleaned_data["is_active"]
            and _has_open_orders(self.object)
        ):
            form.add_error(
                "is_active",
                "Complete or cancel open orders before deactivating this supplier.",
            )
            return self.form_invalid(form)
        supplier = form.save()
        messages.success(
            self.request,
            f"Supplier {supplier.supplier_name} was updated successfully.",
        )
        return redirect(self.success_url)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = f"Edit Supplier: {self.object.supplier_name}"
        return context


class AdminSupplierStatusView(AdminOnlyMixin, View):
    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            supplier = get_object_or_404(
                Supplier.objects.select_for_update(),
                pk=pk,
            )
            if supplier.is_active and _has_open_orders(supplier):
                messages.error(
                    request,
                    "This supplier has open orders. Complete or cancel them before deactivation.",
                )
                return redirect("custom_admin:supplier_list")
            supplier.is_active = not supplier.is_active
            supplier.save(update_fields=["is_active", "updated_at"])
        status = "activated" if supplier.is_active else "deactivated"
        messages.success(
            request,
            f"Supplier {supplier.supplier_name} was {status}.",
        )
        return redirect("custom_admin:supplier_list")


class CustomAdminTankFleetView(AdminOnlyMixin, TemplateView):
    template_name = "admin_custom/tanks.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["member_tanks"] = get_member_tanks()
        return context


@method_decorator(never_cache, name="dispatch")
class CustomAdminTankStatusView(AdminOnlyMixin, View):
    def get(self, request, *args, **kwargs):
        return JsonResponse(
            {"members": serialize_member_tanks(get_member_tanks())}
        )


class CustomAdminUserListView(AdminOnlyMixin, ListView):
    model = CustomUser
    template_name = "admin_custom/user_list.html"
    context_object_name = "users"
    paginate_by = 12

    def get_queryset(self):
        queryset = CustomUser.objects.select_related(
            "member_tank",
            "supplier",
        ).order_by("-date_joined")
        query = self.request.GET.get("q", "").strip()
        role_filter = self.request.GET.get("role", "").strip()
        status_filter = self.request.GET.get("status", "").strip()

        if query:
            queryset = queryset.filter(
                Q(username__icontains=query)
                | Q(email__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(contact_number__icontains=query)
                | Q(supplier__supplier_name__icontains=query)
            )
        if role_filter:
            queryset = queryset.filter(role=role_filter)
        if status_filter == "active":
            queryset = queryset.filter(is_active=True)
        elif status_filter == "inactive":
            queryset = queryset.filter(is_active=False)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        context["current_role"] = self.request.GET.get("role", "")
        context["current_status"] = self.request.GET.get("status", "")
        context["roles"] = CustomUser.Role.choices
        return context


class CustomAdminUserCreateView(AdminOnlyMixin, CreateView):
    model = CustomUser
    form_class = AdminUserCreationForm
    template_name = "admin_custom/user_form.html"
    success_url = reverse_lazy("custom_admin:user_list")

    def form_valid(self, form):
        user = form.save()
        messages.success(
            self.request,
            f"User account @{user.username} has been created successfully with role {user.get_role_display()}.",
        )
        return redirect(self.success_url)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = "Create New User Account"
        return context


class CustomAdminUserUpdateView(AdminOnlyMixin, UpdateView):
    model = CustomUser
    form_class = AdminUserEditForm
    template_name = "admin_custom/user_form.html"
    success_url = reverse_lazy("custom_admin:user_list")

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            return super().post(request, *args, **kwargs)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method == "POST":
            return queryset.select_for_update()
        return queryset

    def form_valid(self, form):
        user = form.instance
        will_remain_active_admin = (
            user.is_active
            and (
                user.is_superuser
                or form.cleaned_data["role"] == CustomUser.Role.ADMIN
            )
        )
        if user == self.request.user and not will_remain_active_admin:
            form.add_error(
                None,
                "You cannot remove your own administrator access or deactivate your account.",
            )
            return self.form_invalid(form)

        if (
            _is_active_admin(user)
            and not will_remain_active_admin
            and not _active_admins(excluding_pk=user.pk).exists()
        ):
            form.add_error(
                None,
                "The last active administrator cannot be demoted or deactivated.",
            )
            return self.form_invalid(form)

        user = form.save()
        messages.success(
            self.request,
            f"User account @{user.username} has been updated successfully.",
        )
        return redirect(self.success_url)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["action_title"] = f"Edit User: @{self.object.username}"
        context["editing_user"] = self.object
        return context


class CustomAdminUserToggleStatusView(AdminOnlyMixin, View):
    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            user = get_object_or_404(
                CustomUser.objects.select_for_update(),
                pk=pk,
            )
            if user == request.user and user.is_active:
                messages.error(
                    request,
                    "You cannot deactivate your own administrator account.",
                )
                return redirect("custom_admin:user_list")
            if (
                _is_active_admin(user)
                and not _active_admins(excluding_pk=user.pk).exists()
            ):
                messages.error(
                    request,
                    "The last active administrator cannot be deactivated.",
                )
                return redirect("custom_admin:user_list")

            user.is_active = not user.is_active
            user.save(update_fields=["is_active"])
        status_label = "activated" if user.is_active else "deactivated"
        messages.success(request, f"User @{user.username} has been {status_label}.")
        return redirect("custom_admin:user_list")


class CustomAdminUserDeleteView(AdminOnlyMixin, View):
    def post(self, request, pk, *args, **kwargs):
        with transaction.atomic():
            user = get_object_or_404(
                CustomUser.objects.select_for_update(),
                pk=pk,
            )
            if user == request.user:
                messages.error(
                    request,
                    "You cannot delete your own administrator account.",
                )
                return redirect("custom_admin:user_list")
            if (
                _is_active_admin(user)
                and not _active_admins(excluding_pk=user.pk).exists()
            ):
                messages.error(
                    request,
                    "The last active administrator cannot be deleted.",
                )
                return redirect("custom_admin:user_list")

            username = user.username
            user.delete()
        messages.success(request, f"User account @{username} was permanently removed.")
        return redirect("custom_admin:user_list")


class CustomAdminTankLevelView(AdminOnlyMixin, FormView):
    form_class = TankLevelAdjustmentForm
    template_name = "admin_custom/tank_level_form.html"

    def dispatch(self, request, *args, **kwargs):
        self.member = get_object_or_404(
            CustomUser,
            pk=kwargs["pk"],
            role__in=MEMBER_ROLES,
        )
        self.tank, _ = MemberTank.objects.get_or_create(user=self.member)
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        initial = super().get_initial()
        initial["level_percent"] = self.tank.level_percent.quantize(
            Decimal("0.1"),
            rounding=ROUND_HALF_UP,
        )
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["member"] = self.member
        context["tank"] = self.tank
        return context

    def form_valid(self, form):
        with transaction.atomic():
            tank = MemberTank.objects.select_for_update().get(pk=self.tank.pk)
            level_percent = form.cleaned_data["level_percent"]
            tank.remaining_kg = (
                tank.capacity_kg
                * level_percent
                / Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            tank.save(update_fields=["remaining_kg"])

        messages.success(
            self.request,
            f"@{self.member.username}'s tank level was set to "
            f"{level_percent:.1f}%.",
        )
        return redirect("custom_admin:user_list")


class AdminDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "dashboard/admin_dashboard.html"
    allowed_roles = [CustomUser.Role.ADMIN]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_users = CustomUser.objects.select_related("member_tank").order_by(
            "-date_joined"
        )
        context["total_users"] = all_users.count()
        context["admin_count"] = all_users.filter(
            role=CustomUser.Role.ADMIN
        ).count()
        context["supplier_count"] = all_users.filter(
            role=CustomUser.Role.SUPPLIER
        ).count()
        context["member_count"] = all_users.filter(
            role=CustomUser.Role.MEMBER
        ).count()
        context["driver_count"] = all_users.filter(
            role=CustomUser.Role.DRIVER
        ).count()
        context["role_title"] = "System Administrator"
        return context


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
