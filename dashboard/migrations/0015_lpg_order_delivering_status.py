from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0014_lpg_order_acceptance_assignment"),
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
                    ("DELIVERING", "Delivering"),
                    ("DELIVERED", "Delivered"),
                ],
                default="PROCESSING",
                max_length=20,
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
                    ("status__in", [
                        "PROCESSING",
                        "ACCEPTED",
                        "ASSIGNED",
                        "DELIVERING",
                        "DELIVERED",
                    ]),
                ),
                name="lpg_request_valid_choices",
            ),
        ),
    ]
