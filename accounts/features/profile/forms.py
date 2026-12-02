import hashlib

from django import forms
from django.core.cache import cache
from django.core.exceptions import ValidationError

from accounts.features.shared.forms import add_bootstrap_classes
from accounts.models import CustomUser
from dashboard.features.member_dashboard.models import MemberTank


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
    tank_size = forms.ChoiceField(
        choices=MemberTank.TankSize.choices,
        required=True,
        label="LPG Tank Size",
    )
    lpg_brand = forms.ChoiceField(
        choices=MemberTank.LPGBrand.choices,
        required=True,
        label="LPG Brand",
    )

    class Meta:
        model = CustomUser
        fields = ("first_name", "last_name", "email", "contact_number")

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)
        if not self.instance.is_member():
            self.fields["tank_size"].required = False
            self.fields["lpg_brand"].required = False
        tank = MemberTank.objects.filter(user=self.instance).first()
        if tank:
            self.fields["tank_size"].initial = tank.tank_size
            self.fields["lpg_brand"].initial = tank.lpg_brand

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
