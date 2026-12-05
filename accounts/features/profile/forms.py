import hashlib

from django import forms
from django.core.cache import cache
from django.core.exceptions import ValidationError

from accounts.features.shared.forms import add_bootstrap_classes
from accounts.models import CustomUser
from dashboard.features.member_dashboard.models import LPGProduct, MemberTank


class ProfileUpdateForm(forms.ModelForm):
    MAX_PROFILE_ATTEMPTS = 5
    LOCKOUT_SECONDS = 15 * 60

    first_name = forms.CharField(
        max_length=150,
        required=True,
        label="First Name",
        error_messages={"required": "First name is required."},
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        label="Last Name",
        error_messages={"required": "Last name is required."},
    )
    email = forms.EmailField(
        required=True,
        label="Email Address",
        error_messages={"required": "Email is required."},
    )
    contact_number = forms.CharField(
        max_length=25,
        required=False,
        label="Contact Number",
    )
    product = forms.ModelChoiceField(
        queryset=LPGProduct.objects.none(),
        required=True,
        label="LPG Product",
    )

    class Meta:
        model = CustomUser
        fields = ("first_name", "last_name", "email", "contact_number")

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)
        if not self.instance.is_member():
            self.fields.pop("product")
            return

        products = LPGProduct.objects.filter(
            is_active=True,
            supplier__is_active=True,
        )
        tank = MemberTank.objects.filter(user=self.instance).select_related(
            "product"
        ).first()
        if tank and tank.product_id and not tank.product.is_active:
            products = products | LPGProduct.objects.filter(pk=tank.product_id)
        self.fields["product"].queryset = products.select_related(
            "supplier"
        ).distinct()
        if tank and tank.product_id:
            self.fields["product"].initial = tank.product_id

    def _attempt_cache_key(self):
        user_id = self.instance.pk or ""
        remote_addr = self.request.META.get("REMOTE_ADDR", "") if self.request else ""
        digest = hashlib.sha256(
            f"{user_id}\0{remote_addr}".encode("utf-8")
        ).hexdigest()
        return f"profile-update-attempts:{digest}"

    def clean(self):
        self.attempt_cache_key = self._attempt_cache_key()
        if cache.get(self.attempt_cache_key, 0) >= self.MAX_PROFILE_ATTEMPTS:
            raise ValidationError(
                "Too many profile update attempts. Please try again in 15 minutes.",
                code="profile_throttled",
            )
        return super().clean()

    def clean_first_name(self):
        first_name = self.cleaned_data.get("first_name", "").strip()
        if not first_name:
            raise forms.ValidationError("First name is required.")
        return first_name

    def clean_last_name(self):
        last_name = self.cleaned_data.get("last_name", "").strip()
        if not last_name:
            raise forms.ValidationError("Last name is required.")
        return last_name

    def clean_contact_number(self):
        return self.cleaned_data.get("contact_number", "").strip()

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email is required.")
        if (
            CustomUser.objects.exclude(pk=self.instance.pk)
            .filter(email__iexact=email)
            .exists()
        ):
            raise forms.ValidationError(
                "This email address is already in use by another account."
            )
        return email
