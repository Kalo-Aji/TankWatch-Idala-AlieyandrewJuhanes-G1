from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_customuser_supplier_role"),
    ]

    operations = [
        migrations.AddField(
            model_name="customuser",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="created_accounts",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="customuser",
            name="role",
            field=models.CharField(
                choices=[
                    ("ADMIN", "Administrator"),
                    ("OPERATOR", "Operator"),
                    ("SUPPLIER", "Supplier"),
                    ("DRIVER", "Driver"),
                    ("MEMBER", "Member"),
                    ("STUDENT", "Student / Member"),
                ],
                default="MEMBER",
                max_length=15,
            ),
        ),
    ]
