from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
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
        max_length=150,
        blank=True,
        default="",
    )
    product = models.ForeignKey(
        "LPGProduct",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="member_tanks",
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
                ),
                name="member_tank_valid_choices",
            ),
        ]

    def __str__(self):
        return f"{self.user.username}'s LPG tank"

    def get_lpg_brand_display(self):
        if self.product_id:
            return self.product.product_name
        return dict(self.LPGBrand.choices).get(self.lpg_brand, self.lpg_brand)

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


class LPGProduct(models.Model):
    supplier = models.ForeignKey(
        "accounts.Supplier",
        on_delete=models.PROTECT,
        related_name="products",
    )
    product_name = models.CharField(max_length=150)
    tank_size = models.CharField(
        max_length=3,
        choices=MemberTank.TankSize.choices,
    )
    refill_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    replacement_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["supplier__supplier_name", "product_name", "tank_size"]
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "product_name", "tank_size"],
                name="lpg_product_supplier_name_size_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(tank_size__in=["5-7", "22", "50"])
                    & models.Q(refill_price__gte=0)
                    & models.Q(replacement_price__gte=0)
                ),
                name="lpg_product_valid_size_prices",
            ),
        ]

    def clean(self):
        super().clean()
        if self.supplier_id and self.is_active and not self.supplier.is_active:
            raise ValidationError(
                {"is_active": "Products from inactive suppliers cannot be activated."}
            )

    def __str__(self):
        return (
            f"{self.supplier.supplier_name} — {self.product_name} "
            f"({self.get_tank_size_display()})"
        )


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
        max_length=150,
        blank=True,
        default="",
    )
    product = models.ForeignKey(
        LPGProduct,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
    )
    supplier = models.ForeignKey(
        "accounts.Supplier",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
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

    def get_lpg_brand_display(self):
        if self.product_id:
            return self.product.product_name
        return dict(MemberTank.LPGBrand.choices).get(
            self.lpg_brand,
            self.lpg_brand,
        )

    def _validate_driver_supplier(self):
        if self.assigned_driver_id and (
            not self.supplier_id
            or self.assigned_driver.supplier_id != self.supplier_id
        ):
            raise ValidationError(
                {"assigned_driver": "The driver must belong to the order supplier."}
            )

    def clean(self):
        super().clean()
        if self.product_id:
            product = self.product
            if self.supplier_id and self.supplier_id != product.supplier_id:
                raise ValidationError(
                    {"supplier": "The order supplier must match the product supplier."}
                )
            if self.tank_size and self.tank_size != product.tank_size:
                raise ValidationError(
                    {"tank_size": "The order size must match the selected product."}
                )
        self._validate_driver_supplier()

    def save(self, *args, **kwargs):
        if self.product_id:
            product = self.product
            if self.supplier_id and self.supplier_id != product.supplier_id:
                raise ValidationError(
                    {"supplier": "The order supplier must match the product supplier."}
                )
            if self.tank_size and self.tank_size != product.tank_size:
                raise ValidationError(
                    {"tank_size": "The order size must match the selected product."}
                )
            self.supplier_id = product.supplier_id
            self.tank_size = product.tank_size
            self.lpg_brand = product.product_name
        self._validate_driver_supplier()
        if kwargs.get("update_fields") is not None and "product" in kwargs["update_fields"]:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {
                "supplier",
                "tank_size",
                "lpg_brand",
            }
        super().save(*args, **kwargs)
