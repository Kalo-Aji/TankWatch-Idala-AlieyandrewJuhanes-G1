from django import forms

from accounts.features.shared.forms import add_bootstrap_classes
from accounts.models import CustomUser
from dashboard.features.member_dashboard.models import MemberTank


class ProfileUpdateForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True, label="First Name")
    last_name = forms.CharField(max_length=150, required=True, label="Last Name")
    email = forms.EmailField(required=True, label="Email Address")
    contact_number = forms.CharField(
        max_length=25,
        required=False,
        label="Contact Number",
    )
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_bootstrap_classes(self)
        if not self.instance.is_member():
            self.fields["tank_size"].required = False
            self.fields["lpg_brand"].required = False
        tank = MemberTank.objects.filter(user=self.instance).first()
        if tank:
            self.fields["tank_size"].initial = tank.tank_size
            self.fields["lpg_brand"].initial = tank.lpg_brand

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
