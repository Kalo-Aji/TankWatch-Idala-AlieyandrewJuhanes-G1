from decimal import Decimal

from django import forms
from django.core.validators import MaxValueValidator

from dashboard.features.member_dashboard.models import (
    LPGProduct,
    LPGSupplyRequest,
    MemberTank,
)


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
