# Generated manually for V3.0 advanced inventory (lots, shrinkage, physical counts, transfers)

from decimal import Decimal
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0001_initial"),
        ("products", "0001_initial"),
        ("stores", "0001_initial"),
        ("suppliers", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="InventoryLot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("lot_number", models.CharField(max_length=80, verbose_name="Número de lote")),
                ("received_date", models.DateField(db_index=True, verbose_name="Fecha de recepción")),
                ("expiration_date", models.DateField(blank=True, db_index=True, null=True, verbose_name="Fecha de vencimiento")),
                ("initial_quantity", models.DecimalField(decimal_places=2, max_digits=12)),
                ("available_quantity", models.DecimalField(decimal_places=2, max_digits=12)),
                ("unit_cost", models.DecimalField(decimal_places=4, default=Decimal("0.0000"), max_digits=12)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="inventory_lots", to="products.product")),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="inventory_lots", to="stores.store")),
                ("supplier", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="inventory_lots", to="suppliers.supplier")),
            ],
            options={"verbose_name": "Lote de inventario", "verbose_name_plural": "Lotes de inventario", "ordering": ["expiration_date", "received_date", "id"]},
        ),
        migrations.CreateModel(
            name="InventoryShrinkage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("cause", models.CharField(choices=[("expiration", "Caducidad"), ("damage", "Daño"), ("theft", "Robo"), ("breakage", "Rotura"), ("deterioration", "Deterioro"), ("inventory_error", "Error de inventario"), ("other", "Otras causas")], db_index=True, max_length=24, verbose_name="Motivo")),
                ("quantity", models.DecimalField(decimal_places=2, max_digits=12)),
                ("unit_cost", models.DecimalField(decimal_places=4, max_digits=12)),
                ("total_cost", models.DecimalField(decimal_places=2, max_digits=12)),
                ("occurred_date", models.DateField(db_index=True)),
                ("notes", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("lot", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="shrinkages", to="inventory.inventorylot")),
                ("movement", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="shrinkage_record", to="inventory.inventorymovement")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shrinkages", to="products.product")),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shrinkages", to="stores.store")),
                ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="registered_shrinkages", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "Merma de inventario", "verbose_name_plural": "Mermas de inventario", "ordering": ["-occurred_date", "-id"]},
        ),
        migrations.CreateModel(
            name="PhysicalCountSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("open", "En progreso"), ("completed", "Confirmado"), ("cancelled", "Cancelado")], db_index=True, default="open", max_length=16)),
                ("started_at", models.DateTimeField(auto_now_add=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("notes", models.TextField(blank=True, default="")),
                ("completed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="completed_counts", to=settings.AUTH_USER_MODEL)),
                ("started_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="started_counts", to=settings.AUTH_USER_MODEL)),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="physical_counts", to="stores.store")),
            ],
            options={"verbose_name": "Sesión de conteo físico", "verbose_name_plural": "Sesiones de conteo físico", "ordering": ["-started_at"]},
        ),
        migrations.CreateModel(
            name="PhysicalCountLine",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("system_stock_at_start", models.DecimalField(decimal_places=2, max_digits=12)),
                ("counted_quantity", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("concurrent_delta", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("final_difference", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("applied_movement", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="physical_count_lines", to="inventory.inventorymovement")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="count_lines", to="products.product")),
                ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lines", to="inventory.physicalcountsession")),
            ],
            options={"ordering": ["product__sku"], "unique_together": {("session", "product")}},
        ),
        migrations.CreateModel(
            name="StockTransfer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("transfer_number", models.CharField(max_length=40, unique=True)),
                ("status", models.CharField(choices=[("draft", "Borrador"), ("confirmed", "Confirmada"), ("in_transit", "En tránsito"), ("received", "Recibida"), ("cancelled", "Cancelada")], db_index=True, default="draft", max_length=16)),
                ("shipped_at", models.DateTimeField(blank=True, null=True)),
                ("received_at", models.DateTimeField(blank=True, null=True)),
                ("notes", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_transfers", to=settings.AUTH_USER_MODEL)),
                ("from_store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="outgoing_transfers", to="stores.store")),
                ("received_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="received_transfers", to=settings.AUTH_USER_MODEL)),
                ("to_store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="incoming_transfers", to="stores.store")),
            ],
            options={"verbose_name": "Transferencia entre tiendas", "verbose_name_plural": "Transferencias entre tiendas", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="StockTransferItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity", models.DecimalField(decimal_places=2, max_digits=12)),
                ("unit_cost", models.DecimalField(decimal_places=4, default=Decimal("0.0000"), max_digits=12)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transfer_items", to="products.product")),
                ("transfer", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="inventory.stocktransfer")),
            ],
            options={"verbose_name": "Ítem de transferencia", "verbose_name_plural": "Ítems de transferencia"},
        ),
    ]
