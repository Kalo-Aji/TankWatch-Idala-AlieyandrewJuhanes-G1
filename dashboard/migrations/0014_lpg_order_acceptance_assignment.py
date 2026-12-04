from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0013_remove_consumptionrecord_consumption_amount_positive_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="lpgsupplyrequest",
            name="lpg_request_valid_choices",
        ),
        migrations.AlterField(
            model_name="lpgsupplyrequest",
            name="status",
            field=models.CharField(
                choices=[
                    ("PROCESSING", "Processing"),
                    ("ACCEPTED", "Accepted"),
                    ("ASSIGNED", "Assigned"),
                    ("DELIVERED", "Delivered"),
                ],
                default="PROCESSING",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="lpgsupplyrequest",
            name="accepted_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="accepted_lpg_orders",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="lpgsupplyrequest",
            name="assigned_driver",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="assigned_lpg_orders",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddConstraint(
            model_name="lpgsupplyrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("request_type__in", ["REFILL", "REPLACEMENT"]),
                    ("tank_size__in", ["", "5-7", "22", "50"]),
                    ("lpg_brand__in", [
                        "",
                        "PETRON_GASUL",
                        "SOLANE",
                        "PRYCE_GAS",
                        "PHOENIX_SUPER_LPG",
                        "REGASCO",
                    ]),
                    ("status__in", ["PROCESSING", "ACCEPTED", "ASSIGNED", "DELIVERED"]),
                ),
                name="lpg_request_valid_choices",
            ),
        ),
    ]
