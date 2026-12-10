# Generated manually for V3.0 extended audit actions (additive)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("audit", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="auditlog",
            name="action",
            field=models.CharField(
                choices=[
                    ("price_change", "Cambio de precio"),
                    ("cost_change", "Cambio de costo"),
                    ("inventory_adjustment", "Ajuste de inventario"),
                    ("sale_void", "Anulación de venta"),
                    ("sale_return", "Devolución de venta"),
                    ("cash_open", "Apertura de caja"),
                    ("cash_close", "Cierre de caja"),
                    ("user_change", "Gestión de usuario"),
                    ("settings_change", "Cambio de configuración"),
                    ("excel_import", "Importación de Excel"),
                    ("expense_change", "Gestión de gasto"),
                    ("purchase_order", "Orden de compra"),
                    ("purchase_receipt", "Recepción de mercadería"),
                    ("stock_transfer", "Transferencia entre tiendas"),
                    ("shrinkage", "Registro de merma"),
                    ("physical_count", "Conteo físico"),
                    ("backup", "Respaldo de base de datos"),
                ],
                max_length=40,
            ),
        ),
    ]
