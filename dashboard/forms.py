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
    delivered_at = forms.DateTimeField(
        label="Actual delivery date and time",
        required=False,
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    class Meta:
        model = LPGSupplyRequest
        fields = ["status", "delivery_at", "delivered_at"]
        widgets = {
            "status": forms.Select(attrs={"class": "form-select"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get("status")
        delivery_at = cleaned_data.get("delivery_at")
        delivered_at = cleaned_data.get("delivered_at")
        allowed_transitions = {
            LPGSupplyRequest.Status.PREPARING: {
                LPGSupplyRequest.Status.PREPARING,
                LPGSupplyRequest.Status.READY_TO_GO,
            },
            LPGSupplyRequest.Status.READY_TO_GO: {
                LPGSupplyRequest.Status.READY_TO_GO,
                LPGSupplyRequest.Status.DELIVERED,
            },
            LPGSupplyRequest.Status.DELIVERED: {
                LPGSupplyRequest.Status.DELIVERED,
            },
        }

        if status and status not in allowed_transitions[self.instance.status]:
            self.add_error("status", "Orders cannot move backward in the tracking workflow.")

        if status in {
            LPGSupplyRequest.Status.READY_TO_GO,
            LPGSupplyRequest.Status.DELIVERED,
        } and not delivery_at:
            self.add_error(
                "delivery_at",
                "Set a confirmed delivery date and time before marking an order ready or delivered.",
            )
        elif (
            status != LPGSupplyRequest.Status.DELIVERED
            and delivery_at
            and delivery_at <= timezone.now()
        ):
            self.add_error(
                "delivery_at",
                "Confirmed delivery date and time must be in the future.",
            )

        if status == LPGSupplyRequest.Status.DELIVERED:
            if not delivered_at:
                self.add_error(
                    "delivered_at",
                    "Set the actual delivery date and time before marking an order delivered.",
                )
            elif delivered_at > timezone.now():
                self.add_error(
                    "delivered_at",
                    "Actual delivery date and time cannot be in the future.",
                )
        elif delivered_at:
            self.add_error(
                "delivered_at",
                "Actual delivery time can only be set for delivered orders.",
            )
        return cleaned_data
