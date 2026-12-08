from decimal import Decimal

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import MaxValueValidator

from accounts.forms import add_bootstrap_classes
from accounts.models import CustomUser, Supplier
from dashboard.models import LPGProduct, LPGSupplyRequest


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ("supplier_name", "supplier_logo_url", "is_active")
        widgets = {
            "supplier_name": forms.TextInput(
                attrs={"placeholder": "Official supplier name"}
            ),
            "supplier_logo_url": forms.URLInput(
                attrs={"placeholder": "https://example.com/logo.png"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_supplier_name(self):
        name = self.cleaned_data["supplier_name"].strip()
        if Supplier.objects.exclude(pk=self.instance.pk).filter(
            supplier_name__iexact=name
        ).exists():
            raise forms.ValidationError("A supplier with this name already exists.")
        return name


class TankLevelAdjustmentForm(forms.Form):
    level_percent = forms.DecimalField(
        label="Tank level",
        min_value=Decimal("0"),
        max_value=Decimal("100"),
        max_digits=5,
        decimal_places=1,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "min": "0",
                "max": "100",
                "step": "0.1",
            }
        ),
    )


class SupplierDriverCreationForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)
    contact_number = forms.CharField(max_length=25, required=False)

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "contact_number",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email address is already in use.")
        return email


class SupplierDriverEditForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)

    class Meta:
        model = CustomUser
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "contact_number",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if CustomUser.objects.exclude(pk=self.instance.pk).filter(
            email__iexact=email
        ).exists():
            raise forms.ValidationError("This email address is already in use.")
        return email


class SupplierProductForm(forms.ModelForm):
    class Meta:
        model = LPGProduct
        fields = (
            "product_name",
            "tank_size",
            "refill_price",
            "replacement_price",
            "is_active",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)

    def clean_product_name(self):
        return self.cleaned_data["product_name"].strip()


class GasConsumptionForm(forms.Form):
    amount_kg = forms.DecimalField(
        label="How much gas did you consume?",
        min_value=Decimal("0.01"),
        max_digits=5,
        decimal_places=2,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "inputmode": "decimal",
                "placeholder": "e.g. 2.00",
            }
        ),
    )

    def __init__(self, *args, remaining_kg, **kwargs):
        super().__init__(*args, **kwargs)
        amount_field = self.fields["amount_kg"]
        amount_field.max_value = remaining_kg
        amount_field.validators.append(MaxValueValidator(remaining_kg))
        amount_field.widget.attrs["max"] = str(remaining_kg)


class ConsumptionRecordForm(GasConsumptionForm):
    amount_kg = forms.DecimalField(
        label="Consumption amount (kg)",
        min_value=Decimal("0.01"),
        max_digits=5,
        decimal_places=2,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "inputmode": "decimal",
                "placeholder": "e.g. 2.00",
            }
        ),
    )


class LPGSupplyRequestForm(forms.Form):
    request_type = forms.ChoiceField(
        choices=LPGSupplyRequest.RequestType.choices,
        widget=forms.HiddenInput(),
    )
    product = forms.ModelChoiceField(
        queryset=LPGProduct.objects.none(),
        label="LPG product",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, current_tank=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_tank = current_tank
        self.fields["product"].queryset = LPGProduct.objects.filter(
            is_active=True,
            supplier__is_active=True,
        ).select_related("supplier")

    def clean(self):
        cleaned_data = super().clean()
        request_type = cleaned_data.get("request_type")
        product = cleaned_data.get("product")
        if (
            self.current_tank
            and request_type == LPGSupplyRequest.RequestType.REFILL
            and product
            and product.tank_size != self.current_tank.tank_size
        ):
            self.add_error(
                "product",
                "Choose a product that matches your current tank size for a refill.",
            )
        return cleaned_data
