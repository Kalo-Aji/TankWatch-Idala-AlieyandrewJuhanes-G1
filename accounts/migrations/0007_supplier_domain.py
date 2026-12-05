import django.db.models.functions.text
from django.db import migrations, models
import django.db.models.deletion


LEGACY_SUPPLIERS = (
    "Petron",
    "Solane",
    "Pryce Gas",
    "Phoenix Super LPG",
    "Regasco",
)


def create_supplier_records(apps, schema_editor):
    CustomUser = apps.get_model("accounts", "CustomUser")
    Supplier = apps.get_model("accounts", "Supplier")
    db_alias = schema_editor.connection.alias
    suppliers = Supplier.objects.using(db_alias)
    users = CustomUser.objects.using(db_alias)

    def supplier_for_name(name):
        name = ((name or "").strip() or "Legacy Supplier")[:150]
        supplier = suppliers.filter(supplier_name__iexact=name).first()
        if supplier:
            return supplier
        return suppliers.create(supplier_name=name)

    for name in LEGACY_SUPPLIERS:
        supplier_for_name(name)

    supplier_accounts = users.filter(role="SUPPLIER").order_by("pk")
    for account in supplier_accounts.iterator():
        name = " ".join(
            value.strip()
            for value in (account.first_name, account.last_name)
            if value and value.strip()
        ) or account.username
        supplier = supplier_for_name(name)
        users.filter(pk=account.pk).update(supplier_id=supplier.pk)

    for driver in users.filter(role="DRIVER").only("pk", "created_by_id").iterator():
        if driver.created_by_id is None:
            continue
        creator = users.filter(
            pk=driver.created_by_id,
            role="SUPPLIER",
        ).values_list("supplier_id", flat=True).first()
        if creator is not None:
            users.filter(pk=driver.pk).update(supplier_id=creator)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_remove_operator_and_student_roles"),
    ]

    operations = [
        migrations.CreateModel(
            name="Supplier",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("supplier_name", models.CharField(max_length=150)),
                (
                    "supplier_logo_url",
                    models.URLField(blank=True, default="", max_length=500),
                ),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["supplier_name"],
                "constraints": [
                    models.UniqueConstraint(
                        django.db.models.functions.text.Lower("supplier_name"),
                        name="supplier_name_unique_ci",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="customuser",
            name="supplier",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="accounts",
                to="accounts.supplier",
            ),
        ),
        migrations.RunPython(create_supplier_records, migrations.RunPython.noop),
    ]
