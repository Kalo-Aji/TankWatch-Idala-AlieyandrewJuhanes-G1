from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower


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
        if self.role == self.Role.DRIVER:
            supplier = self.created_by
            if supplier is None or supplier.role != self.Role.SUPPLIER:
                raise ValidationError(
                    "Driver accounts must be associated with an LPG supplier."
                )

    def save(self, *args, **kwargs):
        if self.is_superuser and self.role != self.Role.ADMIN:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)
