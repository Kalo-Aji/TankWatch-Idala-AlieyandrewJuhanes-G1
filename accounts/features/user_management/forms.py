from django import forms
from django.db.models import Q

from accounts.features.registration.forms import CustomUserCreationForm
from accounts.features.shared.forms import add_bootstrap_classes
from accounts.models import CustomUser, Supplier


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
