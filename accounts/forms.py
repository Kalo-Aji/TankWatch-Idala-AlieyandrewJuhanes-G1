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
        choices=[(CustomUser.Role.MEMBER, "Client / Member")],
        initial=CustomUser.Role.MEMBER,
        label="Account Role",
        help_text="New public accounts are registered as members."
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

    def __init__(self, *args, allow_staff_roles=False, **kwargs):
        super().__init__(*args, **kwargs)
        if allow_staff_roles:
            self.fields["role"].choices = [
                (CustomUser.Role.MEMBER, "Client / Member"),
                (CustomUser.Role.STUDENT, "Student / Member"),
                (CustomUser.Role.OPERATOR, "Tank Operator / Staff"),
                (CustomUser.Role.ADMIN, "System Administrator"),
            ]
        add_bootstrap_classes(self)

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if not username:
            raise forms.ValidationError("Username is required.")
        if CustomUser.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if not email:
            raise forms.ValidationError("Email is required.")
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email address is already registered.")
        return email


class PublicUserCreationForm(CustomUserCreationForm):
    MAX_SIGNUP_ATTEMPTS = 5
    LOCKOUT_SECONDS = 15 * 60

    class Meta(CustomUserCreationForm.Meta):
        model = CustomUser
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "contact_number",
        )

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)
        self.fields.pop("role", None)

    def _attempt_cache_key(self):
        remote_addr = self.request.META.get("REMOTE_ADDR", "") if self.request else ""
        digest = hashlib.sha256(remote_addr.encode("utf-8")).hexdigest()
        return f"signup-attempts:{digest}"

    def clean(self):
        self.attempt_cache_key = self._attempt_cache_key()
        if cache.get(self.attempt_cache_key, 0) >= self.MAX_SIGNUP_ATTEMPTS:
            raise ValidationError(
                "Too many registration attempts. Please try again in 15 minutes.",
                code="signup_throttled",
            )
        return super().clean()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = CustomUser.Role.MEMBER
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user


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

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)
        if not self.instance.is_member():
            self.fields["tank_size"].required = False
            self.fields["lpg_brand"].required = False
        tank = MemberTank.objects.filter(user=self.instance).first()
        if tank:
            self.fields["tank_size"].initial = tank.tank_size
            self.fields["lpg_brand"].initial = tank.lpg_brand
        add_bootstrap_classes(self)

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

