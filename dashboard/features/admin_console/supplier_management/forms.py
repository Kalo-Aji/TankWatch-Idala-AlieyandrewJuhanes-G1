from django import forms

from accounts.features.shared.forms import add_bootstrap_classes
from accounts.models import Supplier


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
