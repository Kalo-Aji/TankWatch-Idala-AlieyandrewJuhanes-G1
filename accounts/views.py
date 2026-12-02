from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.core.cache import cache
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic.edit import CreateView, UpdateView
from .forms import (
    BootstrapAuthenticationForm,
    ProfileUpdateForm,
    PublicUserCreationForm,
)
from .models import CustomUser
from dashboard.models import MemberTank


class BootstrapLoginView(LoginView):
    authentication_form = BootstrapAuthenticationForm
    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def form_invalid(self, form):
        is_throttled = any(
            error.code == "login_throttled"
            for error in form.errors.as_data().get("__all__", [])
        )
        if (
            not is_throttled
            and form.data.get(form.add_prefix("username"))
            and form.data.get(form.add_prefix("password"))
        ):
            key = getattr(form, "failure_cache_key", None)
            if key:
                try:
                    cache.incr(key)
                except ValueError:
                    cache.add(key, 1, timeout=form.LOCKOUT_SECONDS)
        if is_throttled:
            messages.error(
                self.request,
                "Too many unsuccessful sign-in attempts. Please try again in 15 minutes.",
            )
        else:
            messages.error(
                self.request,
                "Invalid username or password. Please check your credentials.",
            )
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(form.failure_cache_key)
        return super().form_valid(form)


class CustomLogoutView(View):
    http_method_names = ["post", "options"]

    def post(self, request, *args, **kwargs):
        logout(request)
        messages.success(request, "You have been logged out successfully.")
        return redirect("login")


class SignUpView(CreateView):
    form_class = PublicUserCreationForm
    template_name = "registration/signup.html"
    success_url = reverse_lazy("login")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard_dispatch")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["request"] = self.request
        return kwargs

    def _record_signup_attempt(self, form):
        key = getattr(form, "attempt_cache_key", None)
        if key:
            try:
                cache.incr(key)
            except ValueError:
                cache.add(key, 1, timeout=form.LOCKOUT_SECONDS)

    def form_valid(self, form):
        self._record_signup_attempt(form)
        response = super().form_valid(form)
        messages.success(
            self.request,
            "Your account was created successfully! You can now log in with your credentials."
        )
        return response

    def form_invalid(self, form):
        is_throttled = any(
            error.code == "signup_throttled"
            for error in form.errors.as_data().get("__all__", [])
        )
        if not is_throttled:
            self._record_signup_attempt(form)
            messages.error(
                self.request,
                "Please correct the errors below before submitting the form."
            )
        else:
            messages.error(
                self.request,
                "Too many registration attempts. Please try again in 15 minutes."
            )
        return super().form_invalid(form)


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
                new_size = form.cleaned_data["tank_size"]
                new_capacity = capacity_by_size[new_size]
                if not tank.setup_complete:
                    tank.remaining_kg = new_capacity
                else:
                    tank.remaining_kg = (
                        tank.remaining_kg / tank.capacity_kg * new_capacity
                    )
                tank.tank_size = new_size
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
        key = getattr(form, "attempt_cache_key", None)
        if key:
            cache.delete(key)
        messages.success(
            self.request,
            "Your profile details have been updated successfully.",
        )
        if redirect_to_dashboard:
            return redirect("member_dashboard")
        return response

    def form_invalid(self, form):
        is_throttled = any(
            error.code == "profile_throttled"
            for error in form.errors.as_data().get("__all__", [])
        )
        if not is_throttled:
            self._record_profile_attempt(form)
            messages.error(self.request, "Failed to update profile. Please verify your input.")
        else:
            messages.error(
                self.request,
                "Too many profile update attempts. Please try again in 15 minutes.",
            )
        return super().form_invalid(form)
