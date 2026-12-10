# Generated manually for V3.0 purchasing app (additive)

from decimal import Decimal
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("products", "0001_initial"),
        ("stores", "0001_initial"),
        ("suppliers", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PurchaseOrder",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("order_number", models.CharField(max_length=40, unique=True, verbose_name="Número de orden")),
                ("status", models.CharField(choices=[("draft", "Borrador"), ("confirmed", "Confirmada"), ("sent", "Enviada"), ("partially_received", "Parcialmente recibida"), ("received", "Recibida"), ("cancelled", "Cancelada")], db_index=True, default="draft", max_length=24)),
                ("order_date", models.DateField(db_index=True, default=django.utils.timezone.localdate)),
                ("expected_delivery_date", models.DateField(blank=True, db_index=True, null=True)),
                ("subtotal", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("discount_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("total", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("notes", models.TextField(blank=True, default="")),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                ("received_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_purchase_orders", to=settings.AUTH_USER_MODEL)),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="purchase_orders", to="stores.store")),
                ("supplier", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="purchase_orders", to="suppliers.supplier")),
            ],
            options={"verbose_name": "Orden de compra", "verbose_name_plural": "Órdenes de compra", "ordering": ["-order_date", "-id"]},
        ),
        migrations.CreateModel(
            name="PurchaseOrderItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity_ordered", models.DecimalField(decimal_places=2, max_digits=12)),
                ("quantity_received", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("unit_cost", models.DecimalField(decimal_places=4, max_digits=12)),
                ("line_total", models.DecimalField(decimal_places=2, max_digits=12)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="purchasing.purchaseorder")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="purchase_order_items", to="products.product")),
            ],
            options={"verbose_name": "Ítem de orden de compra", "verbose_name_plural": "Ítems de orden de compra"},
        ),
        migrations.CreateModel(
            name="PurchaseReceipt",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("idempotency_key", models.CharField(blank=True, max_length=64, null=True, unique=True)),
                ("received_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("is_partial", models.BooleanField(default=False)),
                ("notes", models.TextField(blank=True, default="")),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="receipts", to="purchasing.purchaseorder")),
                ("received_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="purchase_receipts", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "Recepción de compra", "verbose_name_plural": "Recepciones de compra", "ordering": ["-received_at"]},
        ),
        migrations.CreateModel(
            name="PurchaseReceiptItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity_received", models.DecimalField(decimal_places=2, max_digits=12)),
                ("actual_unit_cost", models.DecimalField(decimal_places=4, max_digits=12)),
                ("lot_number", models.CharField(blank=True, default="", max_length=80)),
                ("expiration_date", models.DateField(blank=True, null=True)),
                ("order_item", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="receipt_items", to="purchasing.purchaseorderitem")),
                ("receipt", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="purchasing.purchasereceipt")),
            ],
            options={"verbose_name": "Detalle de recepción", "verbose_name_plural": "Detalles de recepción"},
        ),
        migrations.CreateModel(
            name="SupplierCostHistory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("old_cost", models.DecimalField(decimal_places=4, max_digits=12)),
                ("new_cost", models.DecimalField(decimal_places=4, max_digits=12)),
                ("reason", models.CharField(blank=True, default="", max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("changed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="supplier_cost_history", to="products.product")),
                ("supplier", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="cost_history", to="suppliers.supplier")),
            ],
            options={"verbose_name": "Historial de costo de proveedor", "verbose_name_plural": "Historiales de costos de proveedor", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="SupplierProduct",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("unit_cost", models.DecimalField(decimal_places=4, max_digits=12, verbose_name="Costo unitario (USD)")),
                ("commercial_unit", models.CharField(default="unidad", max_length=40, verbose_name="Unidad comercial")),
                ("min_order_qty", models.DecimalField(decimal_places=2, default=Decimal("1.00"), max_digits=12, verbose_name="Cantidad mínima de compra")),
                ("lead_time_days", models.PositiveIntegerField(default=1, verbose_name="Plazo de entrega (días)")),
                ("is_available", models.BooleanField(default=True, verbose_name="Disponible")),
                ("is_preferred", models.BooleanField(default=False, verbose_name="Proveedor preferido")),
                ("payment_terms", models.CharField(blank=True, default="", max_length=120, verbose_name="Condiciones de pago")),
                ("notes", models.TextField(blank=True, default="", verbose_name="Observaciones")),
                ("price_updated_at", models.DateField(default=django.utils.timezone.localdate)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="supplier_options", to="products.product")),
                ("supplier", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="supplier_products", to="suppliers.supplier")),
            ],
            options={"verbose_name": "Producto por proveedor", "verbose_name_plural": "Productos por proveedor", "ordering": ["product__sku", "unit_cost"], "unique_together": {("supplier", "product")}},
        ),
    ]
