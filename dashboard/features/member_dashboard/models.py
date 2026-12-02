from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class MemberTank(models.Model):
    class TankSize(models.TextChoices):
        SMALL = "5-7", "5kg - 7kg"
        MEDIUM = "22", "22kg"
        LARGE = "50", "50kg"

    class LPGBrand(models.TextChoices):
        PETRON_GASUL = "PETRON_GASUL", "Petron Gasul"
        SOLANE = "SOLANE", "Solane"
        PRYCE_GAS = "PRYCE_GAS", "Pryce Gas"
        PHOENIX_SUPER_LPG = "PHOENIX_SUPER_LPG", "Phoenix Super LPG"
        REGASCO = "REGASCO", "Regasco"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="member_tank",
    )
    tank_size = models.CharField(
        max_length=3,
        choices=TankSize.choices,
        blank=True,
        default="",
    )
    lpg_brand = models.CharField(
        max_length=20,
        choices=LPGBrand.choices,
        blank=True,
        default="",
    )
    setup_complete = models.BooleanField(default=False)
    capacity_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("14.20"),
    )
    remaining_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("14.20"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    def __str__(self):
        return f"{self.user.username}'s LPG tank"

    @property
    def level_percent(self):
        if self.capacity_kg <= 0:
            return Decimal("0")
        return self.remaining_kg / self.capacity_kg * Decimal("100")


class ConsumptionRecord(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="gas_consumption_records",
    )
    amount_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.amount_kg} kg consumed by {self.user.username}"
