import hashlib

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db.models import Q

from accounts.models import CustomUser, Supplier
from dashboard.models import LPGProduct, MemberTank


def add_bootstrap_classes(form):
    for field in form.fields.values():
        if isinstance(field.widget, forms.Select):
            css_class = "form-select"
        elif isinstance(field.widget, forms.CheckboxInput):
            css_class = "form-check-input"
        else:
            css_class = "form-control"
        existing_class = field.widget.attrs.get("class", "")
        field.widget.attrs["class"] = f"{existing_class} {css_class}".strip()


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


class CustomUserCreationForm(UserCreationForm):
    first_name = forms.CharField(
        max_length=150,
        required=True,
        label="First Name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. John"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        label="Last Name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Doe"}),
    )
    email = forms.EmailField(
        required=True,
        label="Email Address",
        widget=forms.EmailInput(attrs={"placeholder": "e.g. name@example.com"}),
    )
    contact_number = forms.CharField(
        max_length=25,
        required=False,
        label="Contact Number",
        widget=forms.TextInput(attrs={"placeholder": "e.g. +1 555 123 4567"}),
    )
    role = forms.ChoiceField(
        choices=CustomUser.Role.choices,
        initial=CustomUser.Role.MEMBER,
        label="Account Role",
        help_text="Select your role to access the corresponding dashboard.",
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

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if not username:
            raise forms.ValidationError("Username is required.")
        if CustomUser.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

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


class AdminUserCreationForm(CustomUserCreationForm):
    role = forms.ChoiceField(
        choices=[
            (CustomUser.Role.MEMBER, "Client / Member"),
            (CustomUser.Role.ADMIN, "System Administrator"),
            (CustomUser.Role.SUPPLIER, "Supplier"),
            (CustomUser.Role.DRIVER, "Driver"),
        ],
        initial=CustomUser.Role.MEMBER,
        label="Account Role",
        help_text="Select the role for this account.",
    )
    supplier = forms.ModelChoiceField(
        queryset=Supplier.objects.none(),
        required=False,
        label="Supplier Assignment",
    )

    class Meta(CustomUserCreationForm.Meta):
        fields = CustomUserCreationForm.Meta.fields + ("supplier",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supplier"].queryset = Supplier.objects.filter(
            is_active=True
        ).order_by("supplier_name")
        add_bootstrap_classes(self)

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get("role")
        supplier = cleaned_data.get("supplier")
        if role in {CustomUser.Role.SUPPLIER, CustomUser.Role.DRIVER} and not supplier:
            self.add_error("supplier", "Select an active supplier for this account.")
        if role not in {CustomUser.Role.SUPPLIER, CustomUser.Role.DRIVER}:
            cleaned_data["supplier"] = None
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.supplier = self.cleaned_data.get("supplier")
        if commit:
            user.save()
        return user


class AdminUserEditForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True, label="First Name")
    last_name = forms.CharField(max_length=150, required=True, label="Last Name")
    email = forms.EmailField(required=True, label="Email Address")
    contact_number = forms.CharField(
        max_length=25,
        required=False,
        label="Contact Number",
    )
    role = forms.ChoiceField(
        choices=CustomUser.Role.choices,
        label="Assigned Role",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    supplier = forms.ModelChoiceField(
        queryset=Supplier.objects.none(),
        required=False,
        label="Supplier Assignment",
    )

    class Meta:
        model = CustomUser
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "supplier",
            "contact_number",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        suppliers = Supplier.objects.filter(is_active=True)
        if self.instance.pk and self.instance.supplier_id:
            suppliers = Supplier.objects.filter(
                Q(is_active=True) | Q(pk=self.instance.supplier_id)
            )
        self.fields["supplier"].queryset = suppliers.order_by("supplier_name")
        add_bootstrap_classes(self)

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get("role")
        supplier = cleaned_data.get("supplier")
        if role in {CustomUser.Role.SUPPLIER, CustomUser.Role.DRIVER}:
            if supplier is None:
                self.add_error("supplier", "Select an active supplier for this account.")
            elif (
                not supplier.is_active
                and supplier.pk != self.instance.supplier_id
            ):
                self.add_error("supplier", "Select an active supplier.")
        else:
            cleaned_data["supplier"] = None
        return cleaned_data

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
