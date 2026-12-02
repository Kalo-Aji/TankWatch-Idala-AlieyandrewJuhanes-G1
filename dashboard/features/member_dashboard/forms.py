from decimal import Decimal

from django import forms
from django.core.validators import MaxValueValidator

from dashboard.features.member_dashboard.models import LPGSupplyRequest, MemberTank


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
    tank_size = forms.ChoiceField(
        label="Tank size to order",
        choices=MemberTank.TankSize.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    lpg_brand = forms.ChoiceField(
        label="Supplier / LPG brand",
        choices=MemberTank.LPGBrand.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
