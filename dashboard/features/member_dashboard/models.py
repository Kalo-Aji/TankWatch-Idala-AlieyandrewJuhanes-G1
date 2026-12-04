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
                ),
                name="member_tank_valid_choices",
            ),
        ]

    def __str__(self):
        return f"{self.user.username}'s LPG tank"

    @classmethod
    def capacity_for_size(cls, tank_size):
        return {
            cls.TankSize.SMALL: Decimal("7.00"),
            cls.TankSize.MEDIUM: Decimal("22.00"),
            cls.TankSize.LARGE: Decimal("50.00"),
        }[tank_size]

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
        PROCESSING = "PROCESSING", "Processing"
        ACCEPTED = "ACCEPTED", "Accepted"
        ASSIGNED = "ASSIGNED", "Assigned"
        DELIVERING = "DELIVERING", "Delivering"
        DELIVERED = "DELIVERED", "Delivered"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="lpg_supply_requests",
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
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROCESSING,
    )
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accepted_lpg_orders",
    )
    assigned_driver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_lpg_orders",
    )
    estimated_total = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
    )
    delivery_notification_shown = models.BooleanField(default=False)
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
                        status__in=[
                            "PROCESSING",
                            "ACCEPTED",
                            "ASSIGNED",
                            "DELIVERING",
                            "DELIVERED",
                        ]
                    )
                ),
                name="lpg_request_valid_choices",
            ),
            models.UniqueConstraint(
                fields=["assigned_driver"],
                condition=models.Q(
                    status__in=["ASSIGNED", "DELIVERING"],
                    assigned_driver__isnull=False,
                ),
                name="one_active_order_per_driver",
            ),
        ]

    def __str__(self):
        return (
            f"{self.get_request_type_display()} request from {self.user.username}: "
            f"{self.get_lpg_brand_display()} {self.get_tank_size_display()}"
        )
