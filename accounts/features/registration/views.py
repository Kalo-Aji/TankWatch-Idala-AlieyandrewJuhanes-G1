from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic.edit import CreateView

from accounts.features.registration.forms import PublicUserCreationForm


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
            "Your account was created successfully! You can now log in with your credentials.",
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
                "Please correct the errors below before submitting the form.",
            )
        else:
            messages.error(
                self.request,
                "Too many registration attempts. Please try again in 15 minutes.",
            )
        return super().form_invalid(form)
