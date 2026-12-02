import hashlib

from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError

from accounts.features.shared.forms import add_bootstrap_classes


class BootstrapAuthenticationForm(AuthenticationForm):
    MAX_FAILED_ATTEMPTS = 5
    LOCKOUT_SECONDS = 15 * 60

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)
        self.fields["username"].widget.attrs.update(
            {"placeholder": "Enter your username"}
        )
        self.fields["password"].widget.attrs.update(
            {"placeholder": "Enter your password"}
        )

    def _failure_cache_key(self):
        username = self.data.get(self.add_prefix("username"), "").strip().casefold()
        remote_addr = self.request.META.get("REMOTE_ADDR", "")
        digest = hashlib.sha256(
            f"{remote_addr}\0{username}".encode("utf-8")
        ).hexdigest()
        return f"login-failures:{digest}"

    def clean(self):
        self.failure_cache_key = self._failure_cache_key()
        if cache.get(self.failure_cache_key, 0) >= self.MAX_FAILED_ATTEMPTS:
            raise ValidationError(
                "Too many unsuccessful sign-in attempts. Please try again in 15 minutes.",
                code="login_throttled",
            )
        return super().clean()
