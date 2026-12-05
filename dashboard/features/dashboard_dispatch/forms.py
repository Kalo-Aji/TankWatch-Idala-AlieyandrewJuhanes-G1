from django import forms
from django.contrib.auth.forms import UserCreationForm

from accounts.models import CustomUser
from accounts.features.shared.forms import add_bootstrap_classes
from dashboard.features.member_dashboard.models import LPGProduct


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

