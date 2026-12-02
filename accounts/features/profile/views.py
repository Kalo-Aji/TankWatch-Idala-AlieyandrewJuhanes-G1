from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.core.cache import cache
from decimal import Decimal
from django.urls import reverse_lazy
from django.views.generic.edit import UpdateView

from accounts.features.profile.forms import ProfileUpdateForm
from accounts.models import CustomUser
from dashboard.features.member_dashboard.models import MemberTank


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    model = CustomUser
    form_class = ProfileUpdateForm
    template_name = "profile/account_profile.html"
    success_url = reverse_lazy("profile")

    def get_object(self, queryset=None):
        return self.request.user

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["request"] = self.request
        return kwargs

    def _record_profile_attempt(self, form):
        key = getattr(form, "attempt_cache_key", None)
        if key:
            try:
                cache.incr(key)
            except ValueError:
                cache.add(key, 1, timeout=form.LOCKOUT_SECONDS)

    def form_valid(self, form):
        redirect_to_dashboard = False
        with transaction.atomic():
            if self.request.user.is_member():
                tank, _ = MemberTank.objects.get_or_create(user=self.request.user)
                tank = MemberTank.objects.select_for_update().get(pk=tank.pk)
                redirect_to_dashboard = not tank.setup_complete
                capacity_by_size = {
                    MemberTank.TankSize.SMALL: Decimal("7.00"),
                    MemberTank.TankSize.MEDIUM: Decimal("22.00"),
                    MemberTank.TankSize.LARGE: Decimal("50.00"),
                }
                new_capacity = capacity_by_size[form.cleaned_data["tank_size"]]
                if not tank.setup_complete:
                    tank.remaining_kg = new_capacity
                else:
                    tank.remaining_kg = (
                        tank.remaining_kg / tank.capacity_kg * new_capacity
                    )
                tank.tank_size = form.cleaned_data["tank_size"]
                tank.lpg_brand = form.cleaned_data["lpg_brand"]
                tank.capacity_kg = new_capacity
                tank.setup_complete = True
                tank.save(
                    update_fields=[
                        "tank_size",
                        "lpg_brand",
                        "capacity_kg",
                        "remaining_kg",
                        "setup_complete",
                    ]
                )

            response = super().form_valid(form)
        messages.success(
            self.request,
            "Your profile details have been updated successfully.",
        )
        key = getattr(form, "attempt_cache_key", None)
        if key:
            cache.delete(key)
        if redirect_to_dashboard:
            from django.shortcuts import redirect
            return redirect("member_dashboard")
        return response

    def form_invalid(self, form):
        is_throttled = any(
            error.code == "profile_throttled"
            for error in form.errors.as_data().get("__all__", [])
        )
        if not is_throttled:
            self._record_profile_attempt(form)
            messages.error(
                self.request,
                "Failed to update profile. Please verify your input.",
            )
        else:
            messages.error(
                self.request,
                "Too many profile update attempts. Please try again in 15 minutes.",
            )
        return super().form_invalid(form)
