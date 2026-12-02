from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.shortcuts import redirect
from django.views import View

from accounts.features.authentication.forms import BootstrapAuthenticationForm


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
