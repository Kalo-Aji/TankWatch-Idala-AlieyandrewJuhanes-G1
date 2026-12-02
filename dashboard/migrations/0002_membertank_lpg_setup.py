from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="membertank",
            name="tank_size",
            field=models.CharField(blank=True, choices=[("5-7", "5kg - 7kg"), ("22", "22kg"), ("50", "50kg")], default="", max_length=3),
        ),
        migrations.AddField(
            model_name="membertank",
            name="lpg_brand",
            field=models.CharField(blank=True, choices=[("PETRON_GASUL", "Petron Gasul"), ("SOLANE", "Solane"), ("PRYCE_GAS", "Pryce Gas"), ("PHOENIX_SUPER_LPG", "Phoenix Super LPG"), ("REGASCO", "Regasco")], default="", max_length=20),
        ),
        migrations.AddField(
            model_name="membertank",
            name="setup_complete",
            field=models.BooleanField(default=False),
        ),
    ]
