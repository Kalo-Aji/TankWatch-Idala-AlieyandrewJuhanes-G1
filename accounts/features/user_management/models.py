from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower


class Supplier(models.Model):
    supplier_name = models.CharField(max_length=150)
    supplier_logo_url = models.URLField(max_length=500, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["supplier_name"]
        constraints = [
            models.UniqueConstraint(
                Lower("supplier_name"),
                name="supplier_name_unique_ci",
            ),
        ]

    def __str__(self):
        return self.supplier_name


class CustomUser(AbstractUser):
    class Role(models.TextChoices):
        MEMBER = "MEMBER", "Client / Member"
        ADMIN = "ADMIN", "Administrator"
        SUPPLIER = "SUPPLIER", "Supplier"
        DRIVER = "DRIVER", "Driver"

    role = models.CharField(
        max_length=15,
        choices=Role.choices,
        default=Role.MEMBER,
    )
    contact_number = models.CharField(
        max_length=25,
        blank=True,
        default="",
        verbose_name="Contact Number",
    )
    course = models.CharField(max_length=100, blank=True)
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="accounts",
    )
    created_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_accounts",
    )

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    role__in=[
                        "MEMBER",
                        "ADMIN",
                        "SUPPLIER",
                        "DRIVER",
                    ]
                ),
                name="custom_user_valid_role",
            ),
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="custom_user_email_unique_ci",
            ),
        ]

    def is_administrator(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    def is_supplier(self):
        return self.role == self.Role.SUPPLIER

    def is_driver(self):
        return self.role == self.Role.DRIVER

    def is_member(self):
        return self.role == self.Role.MEMBER

    def clean(self):
        super().clean()
        if self.role in {self.Role.SUPPLIER, self.Role.DRIVER}:
            if self.supplier_id is None:
                raise ValidationError(
                    {"supplier": "Supplier and driver accounts require a supplier."}
                )
            if not self.supplier.is_active:
                previous_supplier_id = None
                if self.pk:
                    previous_supplier_id = type(self).objects.filter(
                        pk=self.pk
                    ).values_list("supplier_id", flat=True).first()
                if previous_supplier_id != self.supplier_id:
                    raise ValidationError(
                        {"supplier": "New assignments require an active supplier."}
                    )
        elif self.supplier_id is not None:
            raise ValidationError(
                {"supplier": "Only supplier and driver accounts can have a supplier."}
            )

    def save(self, *args, **kwargs):
        if self.is_superuser and self.role != self.Role.ADMIN:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)
