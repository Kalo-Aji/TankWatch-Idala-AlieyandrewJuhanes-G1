import hashlib

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError
from .models import CustomUser
from dashboard.models import MemberTank


def add_bootstrap_classes(form):
    for name, field in form.fields.items():
        if isinstance(field.widget, forms.Select):
            css_class = "form-select"
        elif isinstance(field.widget, forms.CheckboxInput):
            css_class = "form-check-input"
        else:
            css_class = "form-control"
        existing_class = field.widget.attrs.get("class", "")
        field.widget.attrs["class"] = f"{existing_class} {css_class}".strip()


class CustomUserCreationForm(UserCreationForm):
    first_name = forms.CharField(
        max_length=150,
        required=True,
        label="First Name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. John"})
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        label="Last Name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Doe"})
    )
    email = forms.EmailField(
        required=True,
        label="Email Address",
        widget=forms.EmailInput(attrs={"placeholder": "e.g. name@example.com"})
    )
    contact_number = forms.CharField(
        max_length=25,
        required=False,
        label="Contact Number",
        widget=forms.TextInput(attrs={"placeholder": "e.g. +1 555 123 4567"})
    )
    role = forms.ChoiceField(
        choices=[
            (CustomUser.Role.MEMBER, "Client / Member"),
            (CustomUser.Role.OPERATOR, "Tank Operator / Staff"),
            (CustomUser.Role.ADMIN, "System Administrator"),
        ],
        initial=CustomUser.Role.MEMBER,
        label="Account Role",
        help_text="Select your role to access the corresponding dashboard."
    )

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "contact_number",
            "role",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email is required.")
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email address is already registered.")
        return email


class ProfileUpdateForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True, label="First Name")
    last_name = forms.CharField(max_length=150, required=True, label="Last Name")
    email = forms.EmailField(required=True, label="Email Address")
    contact_number = forms.CharField(max_length=25, required=False, label="Contact Number")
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.is_member():
            self.fields["tank_size"].required = False
            self.fields["lpg_brand"].required = False
        tank = MemberTank.objects.filter(user=self.instance).first()
        if tank:
            self.fields["tank_size"].initial = tank.tank_size
            self.fields["lpg_brand"].initial = tank.lpg_brand
        add_bootstrap_classes(self)

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email is required.")
        if CustomUser.objects.exclude(pk=self.instance.pk).filter(email__iexact=email).exists():
            raise forms.ValidationError("This email address is already in use by another account.")
        return email


class BootstrapAuthenticationForm(AuthenticationForm):
    MAX_FAILED_ATTEMPTS = 5
    LOCKOUT_SECONDS = 15 * 60

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)
        self.fields["username"].widget.attrs.update({"placeholder": "Enter your username"})
        self.fields["password"].widget.attrs.update({"placeholder": "Enter your password"})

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


class AdminUserEditForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True, label="First Name")
    last_name = forms.CharField(max_length=150, required=True, label="Last Name")
    email = forms.EmailField(required=True, label="Email Address")
    contact_number = forms.CharField(max_length=25, required=False, label="Contact Number")
    role = forms.ChoiceField(
        choices=CustomUser.Role.choices,
        label="Assigned Role",
        widget=forms.Select(attrs={"class": "form-select"})
    )
    is_active = forms.BooleanField(
        required=False,
        label="Account Active",
        help_text="Uncheck to suspend or disable this user account."
    )

    class Meta:
        model = CustomUser
        fields = ("username", "email", "first_name", "last_name", "role", "contact_number", "is_active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email is required.")
        if CustomUser.objects.exclude(pk=self.instance.pk).filter(email__iexact=email).exists():
            raise forms.ValidationError("This email address is already in use by another account.")
        return email

