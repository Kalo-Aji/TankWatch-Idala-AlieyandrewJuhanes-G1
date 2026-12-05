from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


LEGACY_PRODUCTS = {
    "PETRON_GASUL": (
        "Petron",
        "Petron Gasul",
        {
            "5-7": (Decimal("1000.00"), Decimal("1500.00")),
            "22": (Decimal("2000.00"), Decimal("2500.00")),
            "50": (Decimal("3500.00"), Decimal("4000.00")),
        },
    ),
    "SOLANE": (
        "Solane",
        "Solane",
        {
            "5-7": (Decimal("1020.00"), Decimal("1520.00")),
            "22": (Decimal("2050.00"), Decimal("2550.00")),
            "50": (Decimal("3600.00"), Decimal("4100.00")),
        },
    ),
    "PRYCE_GAS": (
        "Pryce Gas",
        "Pryce Gas",
        {
            "5-7": (Decimal("980.00"), Decimal("1480.00")),
            "22": (Decimal("1950.00"), Decimal("2450.00")),
            "50": (Decimal("3400.00"), Decimal("3900.00")),
        },
    ),
    "PHOENIX_SUPER_LPG": (
        "Phoenix Super LPG",
        "Phoenix Super LPG",
        {
            "5-7": (Decimal("990.00"), Decimal("1490.00")),
            "22": (Decimal("1980.00"), Decimal("2480.00")),
            "50": (Decimal("3450.00"), Decimal("3950.00")),
        },
    ),
    "REGASCO": (
        "Regasco",
        "Regasco",
        {
            "5-7": (Decimal("970.00"), Decimal("1470.00")),
            "22": (Decimal("1900.00"), Decimal("2400.00")),
            "50": (Decimal("3350.00"), Decimal("3850.00")),
        },
    ),
}


def migrate_legacy_products(apps, schema_editor):
    Supplier = apps.get_model("accounts", "Supplier")
    LPGProduct = apps.get_model("dashboard", "LPGProduct")
    MemberTank = apps.get_model("dashboard", "MemberTank")
    LPGSupplyRequest = apps.get_model("dashboard", "LPGSupplyRequest")
    db_alias = schema_editor.connection.alias
    suppliers = Supplier.objects.using(db_alias)
    products = LPGProduct.objects.using(db_alias)
    tanks = MemberTank.objects.using(db_alias)
    orders = LPGSupplyRequest.objects.using(db_alias)
    product_lookup = {}

    for brand, (supplier_name, product_name, prices_by_size) in LEGACY_PRODUCTS.items():
        supplier = suppliers.filter(supplier_name__iexact=supplier_name).first()
        if supplier is None:
            supplier = suppliers.create(supplier_name=supplier_name)
        for tank_size, (refill_price, replacement_price) in prices_by_size.items():
            product, _ = products.get_or_create(
                supplier_id=supplier.pk,
                product_name=product_name,
                tank_size=tank_size,
                defaults={
                    "refill_price": refill_price,
                    "replacement_price": replacement_price,
                    "is_active": True,
                },
            )
            product_lookup[(brand, tank_size)] = product

    for tank in tanks.filter(
        lpg_brand__in=list(LEGACY_PRODUCTS),
        tank_size__in=["5-7", "22", "50"],
    ).only("pk", "lpg_brand", "tank_size"):
        product = product_lookup.get((tank.lpg_brand, tank.tank_size))
        if product:
            tanks.filter(pk=tank.pk).update(product_id=product.pk)

    for order in orders.filter(
        lpg_brand__in=list(LEGACY_PRODUCTS),
        tank_size__in=["5-7", "22", "50"],
    ).only("pk", "lpg_brand", "tank_size", "request_type", "estimated_total"):
        product = product_lookup.get((order.lpg_brand, order.tank_size))
        if product is None:
            continue
        values = {
            "product_id": product.pk,
            "supplier_id": product.supplier_id,
        }
        if order.estimated_total is None:
            values["estimated_total"] = (
                product.replacement_price
                if order.request_type == "REPLACEMENT"
                else product.refill_price
            )
        orders.filter(pk=order.pk).update(**values)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_supplier_domain"),
        ("dashboard", "0018_consumptionrecord_consumption_amount_positive_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="LPGProduct",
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
                ("product_name", models.CharField(max_length=150)),
                (
                    "tank_size",
                    models.CharField(
                        choices=[("5-7", "5kg - 7kg"), ("22", "22kg"), ("50", "50kg")],
                        max_length=3,
                    ),
                ),
                (
                    "refill_price",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=8,
                        validators=[
                            django.core.validators.MinValueValidator(
                                Decimal("0.00")
                            )
                        ],
                    ),
                ),
                (
                    "replacement_price",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=8,
                        validators=[
                            django.core.validators.MinValueValidator(
                                Decimal("0.00")
                            )
                        ],
                    ),
                ),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "supplier",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="products",
                        to="accounts.supplier",
                    ),
                ),
            ],
            options={
                "ordering": ["supplier__supplier_name", "product_name", "tank_size"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("supplier", "product_name", "tank_size"),
                        name="lpg_product_supplier_name_size_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("tank_size__in", ["5-7", "22", "50"]),
                            ("refill_price__gte", 0),
                            ("replacement_price__gte", 0),
                        ),
                        name="lpg_product_valid_size_prices",
                    ),
                ],
            },
        ),
        migrations.RemoveConstraint(
            model_name="membertank",
            name="member_tank_valid_choices",
        ),
        migrations.RemoveConstraint(
            model_name="lpgsupplyrequest",
            name="lpg_request_valid_choices",
        ),
        migrations.AlterField(
            model_name="membertank",
            name="lpg_brand",
            field=models.CharField(blank=True, default="", max_length=150),
        ),
        migrations.AlterField(
            model_name="lpgsupplyrequest",
            name="lpg_brand",
            field=models.CharField(blank=True, default="", max_length=150),
        ),
        migrations.AddField(
            model_name="membertank",
            name="product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="member_tanks",
                to="dashboard.lpgproduct",
            ),
        ),
        migrations.AddField(
            model_name="lpgsupplyrequest",
            name="product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to="dashboard.lpgproduct",
            ),
        ),
        migrations.AddField(
            model_name="lpgsupplyrequest",
            name="supplier",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to="accounts.supplier",
            ),
        ),
        migrations.AddConstraint(
            model_name="membertank",
            constraint=models.CheckConstraint(
                condition=models.Q(("tank_size__in", ["", "5-7", "22", "50"])),
                name="member_tank_valid_choices",
            ),
        ),
        migrations.AddConstraint(
            model_name="lpgsupplyrequest",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("request_type__in", ["REFILL", "REPLACEMENT"]),
                    ("tank_size__in", ["", "5-7", "22", "50"]),
                    (
                        "status__in",
                        [
                            "PROCESSING",
                            "ACCEPTED",
                            "ASSIGNED",
                            "DELIVERING",
                            "DELIVERED",
                        ],
                    ),
                ),
                name="lpg_request_valid_choices",
            ),
        ),
        migrations.RunPython(migrate_legacy_products, migrations.RunPython.noop),
    ]
