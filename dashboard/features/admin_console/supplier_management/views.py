from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView
from django.shortcuts import get_object_or_404, redirect

from accounts.models import CustomUser, Supplier
from dashboard.features.admin_console.supplier_management.forms import SupplierForm
from dashboard.features.member_dashboard.models import LPGSupplyRequest
from dashboard.features.shared.access import AdminOnlyMixin


def _has_open_orders(supplier):
    return LPGSupplyRequest.objects.filter(supplier=supplier).exclude(
        status=LPGSupplyRequest.Status.DELIVERED
    ).exists()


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
