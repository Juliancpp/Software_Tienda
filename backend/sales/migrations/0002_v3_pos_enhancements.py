# Generated manually for V3.0 POS enhancements (customers, loyalty, promotions, mixed payments, suspended sales, partial returns)

from decimal import Decimal
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cash_register", "0001_initial"),
        ("products", "0001_initial"),
        ("sales", "0001_initial"),
        ("stores", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Customer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, verbose_name="Nombre")),
                ("phone", models.CharField(blank=True, default="", max_length=40, verbose_name="Teléfono (opcional)")),
                ("email", models.EmailField(blank=True, default="", max_length=254, verbose_name="Correo (opcional)")),
                ("preferences_consent", models.BooleanField(default=False, verbose_name="Autoriza registro de preferencias comerciales")),
                ("notes", models.CharField(blank=True, default="", max_length=255, verbose_name="Preferencias / notas")),
                ("points_balance", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12, verbose_name="Puntos acumulados")),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Cliente", "verbose_name_plural": "Clientes", "ordering": ["name"]},
        ),
        migrations.AlterField(
            model_name="sale",
            name="payment_method",
            field=models.CharField(
                choices=[
                    ("cash", "Efectivo"),
                    ("card", "Tarjeta"),
                    ("transfer", "Transferencia bancaria"),
                    ("mixed", "Pago mixto"),
                    ("historical", "Histórico (no especificado)"),
                ],
                default="cash",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="sale",
            name="customer",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sales", to="sales.customer"),
        ),
        migrations.AddField(
            model_name="sale",
            name="points_earned",
            field=models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10),
        ),
        migrations.AddField(
            model_name="sale",
            name="points_redeemed",
            field=models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10),
        ),
        migrations.CreateModel(
            name="CustomerPointsLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("earn", "Acumulación"), ("redeem", "Canje"), ("adjust", "Ajuste")], max_length=16)),
                ("points", models.DecimalField(decimal_places=2, max_digits=12)),
                ("description", models.CharField(blank=True, default="", max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="points_logs", to="sales.customer")),
                ("sale", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="points_logs", to="sales.sale")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="Promotion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, verbose_name="Nombre")),
                ("promo_type", models.CharField(choices=[("percent", "Descuento porcentual (%)"), ("amount", "Descuento fijo (USD)"), ("quantity", "Descuento por cantidad"), ("combo", "Combo promocional")], max_length=20)),
                ("min_quantity", models.DecimalField(decimal_places=2, default=Decimal("1.00"), max_digits=10)),
                ("discount_value", models.DecimalField(decimal_places=2, max_digits=12)),
                ("start_date", models.DateField(blank=True, null=True)),
                ("end_date", models.DateField(blank=True, null=True)),
                ("stackable", models.BooleanField(default=False, verbose_name="Acumulable")),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("product", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="promotions", to="products.product")),
                ("store", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="promotions", to="stores.store")),
            ],
            options={"verbose_name": "Promoción", "verbose_name_plural": "Promociones", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="SalePayment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("method", models.CharField(choices=[("cash", "Efectivo"), ("card", "Tarjeta"), ("transfer", "Transferencia")], max_length=16)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("sale", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="payments", to="sales.sale")),
            ],
            options={"verbose_name": "Pago de venta", "verbose_name_plural": "Pagos de venta"},
        ),
        migrations.CreateModel(
            name="SaleReturn",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("return_number", models.CharField(max_length=40, unique=True)),
                ("reason", models.CharField(max_length=255)),
                ("refund_method", models.CharField(choices=[("cash", "Efectivo"), ("transfer", "Transferencia"), ("store_credit", "Crédito / Nota interna")], default="cash", max_length=20)),
                ("total_refund", models.DecimalField(decimal_places=2, max_digits=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("cash_session", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sale_returns", to="cash_register.cashregistersession")),
                ("processed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="processed_returns", to=settings.AUTH_USER_MODEL)),
                ("sale", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="returns", to="sales.sale")),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="sale_returns", to="stores.store")),
            ],
            options={"verbose_name": "Devolución de venta", "verbose_name_plural": "Devoluciones de venta", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="SaleReturnItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity", models.DecimalField(decimal_places=2, max_digits=12)),
                ("unit_price", models.DecimalField(decimal_places=4, max_digits=12)),
                ("line_total", models.DecimalField(decimal_places=2, max_digits=12)),
                ("restock_action", models.CharField(choices=[("restock", "Reingresar a inventario"), ("shrinkage", "Registrar como merma")], default="restock", max_length=16)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="return_items", to="products.product")),
                ("sale_item", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="return_items", to="sales.saleitem")),
                ("sale_return", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="sales.salereturn")),
            ],
        ),
        migrations.CreateModel(
            name="SuspendedSale",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("label", models.CharField(blank=True, default="", max_length=120)),
                ("items_json", models.JSONField(default=list)),
                ("discount_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("notes", models.CharField(blank=True, default="", max_length=255)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("cashier", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="suspended_sales", to=settings.AUTH_USER_MODEL)),
                ("customer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="sales.customer")),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="suspended_sales", to="stores.store")),
            ],
            options={"verbose_name": "Venta suspendida", "verbose_name_plural": "Ventas suspendidas", "ordering": ["-created_at"]},
        ),
    ]
