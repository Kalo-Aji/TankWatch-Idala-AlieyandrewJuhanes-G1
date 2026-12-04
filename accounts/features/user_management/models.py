from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class CustomUser(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrator"
        OPERATOR = "OPERATOR", "Operator"
        SUPPLIER = "SUPPLIER", "Supplier"
        DRIVER = "DRIVER", "Driver"
        MEMBER = "MEMBER", "Member"
        STUDENT = "STUDENT", "Student / Member"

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
                        "ADMIN",
                        "OPERATOR",
                        "SUPPLIER",
                        "DRIVER",
                        "MEMBER",
                        "STUDENT",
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

    def is_operator(self):
        return self.role == self.Role.OPERATOR

    def is_supplier(self):
        return self.role == self.Role.SUPPLIER

    def is_driver(self):
        return self.role == self.Role.DRIVER

    def is_member(self):
        return self.role in (self.Role.MEMBER, self.Role.STUDENT)

    def save(self, *args, **kwargs):
        if self.is_superuser and self.role != self.Role.ADMIN:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)
