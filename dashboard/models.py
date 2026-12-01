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
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    remaining_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("14.20"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(capacity_kg__gt=0)
                    & models.Q(remaining_kg__gte=0)
                    & models.Q(remaining_kg__lte=models.F("capacity_kg"))
                ),
                name="member_tank_level_within_capacity",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(tank_size__in=["", "5-7", "22", "50"])
                    & models.Q(
                        lpg_brand__in=[
                            "",
                            "PETRON_GASUL",
                            "SOLANE",
                            "PRYCE_GAS",
                            "PHOENIX_SUPER_LPG",
                            "REGASCO",
                        ]
                    )
                    & (
                        models.Q(setup_complete=False)
                        | (
                            models.Q(tank_size__in=["5-7", "22", "50"])
                            & models.Q(
                                lpg_brand__in=[
                                    "PETRON_GASUL",
                                    "SOLANE",
                                    "PRYCE_GAS",
                                    "PHOENIX_SUPER_LPG",
                                    "REGASCO",
                                ]
                            )
                        )
                    )
                ),
                name="member_tank_valid_setup_choices",
            ),
        ]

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
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_kg__gt=0),
                name="consumption_amount_positive",
            ),
        ]

    def __str__(self):
        return f"{self.amount_kg} kg consumed by {self.user.username}"


class LPGSupplyRequest(models.Model):
    class RequestType(models.TextChoices):
        REFILL = "REFILL", "Refill"
        REPLACEMENT = "REPLACEMENT", "Cylinder replacement"

    class Status(models.TextChoices):
        PREPARING = "PREPARING", "Preparing"
        READY_TO_GO = "READY_TO_GO", "Ready to go"
        DELIVERED = "DELIVERED", "Delivered"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="lpg_supply_requests",
    )
    active_owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="active_lpg_supply_request",
        blank=True,
        null=True,
    )
    request_type = models.CharField(
        max_length=20,
        choices=RequestType.choices,
    )
    tank_size = models.CharField(
        max_length=3,
        choices=MemberTank.TankSize.choices,
        blank=True,
        default="",
    )
    lpg_brand = models.CharField(
        max_length=20,
        choices=MemberTank.LPGBrand.choices,
        blank=True,
        default="",
    )
    preferred_delivery_at = models.DateTimeField(
        blank=True,
        null=True,
    )
    delivery_at = models.DateTimeField(
        blank=True,
        null=True,
    )
    delivered_at = models.DateTimeField(
        blank=True,
        null=True,
    )
    estimated_total = models.DecimalField(
        max_digits=9,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PREPARING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(request_type__in=["REFILL", "REPLACEMENT"])
                    & models.Q(tank_size__in=["", "5-7", "22", "50"])
                    & models.Q(
                        lpg_brand__in=[
                            "",
                            "PETRON_GASUL",
                            "SOLANE",
                            "PRYCE_GAS",
                            "PHOENIX_SUPER_LPG",
                            "REGASCO",
                        ]
                    )
                    & models.Q(
                        status__in=["PREPARING", "READY_TO_GO", "DELIVERED"]
                    )
                    & (
                        models.Q(status="PREPARING")
                        | models.Q(delivery_at__isnull=False)
                    )
                    & (
                        models.Q(status="DELIVERED", delivered_at__isnull=False)
                        | (
                            ~models.Q(status="DELIVERED")
                            & models.Q(delivered_at__isnull=True)
                        )
                    )
                    & (
                        models.Q(active_owner__isnull=True)
                        | models.Q(status__in=["PREPARING", "READY_TO_GO"])
                    )
                    & (
                        models.Q(estimated_total__isnull=True)
                        | models.Q(estimated_total__gte=0)
                    )
                ),
                name="lpg_request_valid_choices",
            ),
        ]

    def __str__(self):
        return (
            f"{self.get_request_type_display()} request from {self.user.username}: "
            f"{self.get_lpg_brand_display()} {self.get_tank_size_display()}"
        )
