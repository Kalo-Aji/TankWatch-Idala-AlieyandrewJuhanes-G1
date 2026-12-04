from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_customuser_contact_number_alter_customuser_role"),
    ]

    operations = [
        migrations.AlterField(
            model_name="customuser",
            name="role",
            field=models.CharField(
                choices=[
                    ("ADMIN", "Administrator"),
                    ("OPERATOR", "Operator"),
                    ("SUPPLIER", "Supplier"),
                    ("MEMBER", "Member"),
                    ("STUDENT", "Student / Member"),
                ],
                default="MEMBER",
                max_length=15,
            ),
        ),
    ]
