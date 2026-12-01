from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.utils import timezone

from dashboard.models import LPGSupplyRequest, MemberTank


class GasConsumptionForm(forms.Form):
    amount_kg = forms.DecimalField(
        label="How much LPG did you consume?",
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
    preferred_delivery_at = forms.DateTimeField(
        label="Preferred delivery date and time",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    def clean_preferred_delivery_at(self):
        preferred_delivery_at = self.cleaned_data["preferred_delivery_at"]
        if preferred_delivery_at <= timezone.now():
            raise ValidationError("Choose a future delivery date and time.")
        return preferred_delivery_at


class LPGOrderTrackingForm(forms.ModelForm):
    delivery_at = forms.DateTimeField(
        label="Confirmed delivery date and time",
        required=False,
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    class Meta:
        model = LPGSupplyRequest
        fields = ["status", "delivery_at"]
        widgets = {
            "status": forms.Select(attrs={"class": "form-select"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get("status")
        delivery_at = cleaned_data.get("delivery_at")

        if status == LPGSupplyRequest.Status.READY_TO_GO and not delivery_at:
            self.add_error(
                "delivery_at",
                "Set a confirmed delivery date and time before marking an order ready.",
            )
        elif delivery_at and delivery_at <= timezone.now():
            self.add_error(
                "delivery_at",
                "Confirmed delivery date and time must be in the future.",
            )
        return cleaned_data
