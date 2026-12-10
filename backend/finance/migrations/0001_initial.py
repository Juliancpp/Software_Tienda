# Generated manually for V3.0 finance app (additive)

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("stores", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BackupRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("filename", models.CharField(max_length=200)),
                ("storage_dir", models.CharField(blank=True, default="", max_length=255)),
                ("size_bytes", models.BigIntegerField(default=0)),
                ("status", models.CharField(choices=[("success", "Exitoso"), ("failed", "Fallido"), ("pending", "Pendiente")], default="success", max_length=16)),
                ("notes", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="backups_created", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "Registro de respaldo", "verbose_name_plural": "Registros de respaldos", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="CommercialGoal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("period_type", models.CharField(choices=[("daily", "Diaria"), ("weekly", "Semanal"), ("monthly", "Mensual")], default="monthly", max_length=16, verbose_name="Período")),
                ("metric", models.CharField(choices=[("revenue", "Ingresos netos (USD)"), ("gross_profit", "Ganancia bruta (USD)"), ("units", "Unidades vendidas")], default="revenue", max_length=20, verbose_name="Métrica")),
                ("target_value", models.DecimalField(decimal_places=2, max_digits=14, verbose_name="Meta")),
                ("start_date", models.DateField(verbose_name="Inicio")),
                ("end_date", models.DateField(verbose_name="Fin")),
                ("is_active", models.BooleanField(default=True, verbose_name="Activa")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_goals", to=settings.AUTH_USER_MODEL)),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="commercial_goals", to="stores.store", verbose_name="Tienda")),
            ],
            options={"verbose_name": "Meta comercial", "verbose_name_plural": "Metas comerciales", "ordering": ["-start_date", "store__code"]},
        ),
        migrations.CreateModel(
            name="Expense",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("category", models.CharField(choices=[("rent", "Arriendo"), ("salaries", "Sueldos"), ("utilities", "Servicios básicos"), ("internet", "Internet"), ("transport", "Transporte"), ("maintenance", "Mantenimiento"), ("advertising", "Publicidad"), ("commissions", "Comisiones"), ("losses", "Pérdidas"), ("other", "Otros gastos operativos")], db_index=True, max_length=30, verbose_name="Categoría")),
                ("description", models.CharField(max_length=255, verbose_name="Descripción")),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12, verbose_name="Importe (USD)")),
                ("expense_date", models.DateField(db_index=True, verbose_name="Fecha del gasto")),
                ("payment_method", models.CharField(choices=[("cash", "Efectivo"), ("transfer", "Transferencia"), ("card", "Tarjeta"), ("other", "Otro")], default="cash", max_length=20, verbose_name="Método de pago")),
                ("expense_type", models.CharField(choices=[("fixed", "Fijo"), ("variable", "Variable")], default="fixed", max_length=16, verbose_name="Tipo de gasto")),
                ("frequency", models.CharField(choices=[("one_time", "Único"), ("recurring", "Recurrente (mensual)")], default="one_time", max_length=16, verbose_name="Frecuencia")),
                ("recurrence_day", models.PositiveSmallIntegerField(blank=True, null=True, verbose_name="Día del mes (recurrente)")),
                ("status", models.CharField(choices=[("paid", "Pagado"), ("pending", "Pendiente"), ("voided", "Anulado")], db_index=True, default="paid", max_length=16, verbose_name="Estado")),
                ("notes", models.TextField(blank=True, default="", verbose_name="Observaciones")),
                ("receipt_reference", models.CharField(blank=True, default="", max_length=120, verbose_name="Comprobante / Referencia")),
                ("void_reason", models.CharField(blank=True, default="", max_length=255)),
                ("voided_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_expenses", to=settings.AUTH_USER_MODEL)),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="expenses", to="stores.store", verbose_name="Tienda")),
                ("voided_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="voided_expenses", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "Gasto operativo", "verbose_name_plural": "Gastos operativos", "ordering": ["-expense_date", "-id"]},
        ),
        migrations.CreateModel(
            name="SmartAlert",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("dedup_key", models.CharField(db_index=True, max_length=160, unique=True)),
                ("alert_type", models.CharField(choices=[("stockout_risk", "Riesgo de agotamiento"), ("out_of_stock", "Stock agotado"), ("excess_inventory", "Inventario excesivo"), ("stagnant_product", "Producto estancado"), ("low_margin", "Margen bajo"), ("below_cost", "Venta por debajo del costo"), ("supplier_cost_up", "Aumento de costo de proveedor"), ("delayed_order", "Pedido retrasado"), ("expiring_soon", "Próximo a vencer"), ("expired_lot", "Lote vencido"), ("cash_difference", "Diferencia de caja"), ("pending_expense", "Gasto pendiente"), ("rising_demand", "Demanda creciente"), ("sales_drop", "Caída de ventas"), ("stale_data", "Datos históricos desactualizados"), ("backup_pending", "Respaldo pendiente o fallido")], db_index=True, max_length=32)),
                ("priority", models.CharField(choices=[("critical", "Crítica"), ("high", "Alta"), ("medium", "Media"), ("low", "Baja")], db_index=True, default="medium", max_length=16)),
                ("title", models.CharField(max_length=180)),
                ("description", models.TextField()),
                ("entity_type", models.CharField(blank=True, default="", max_length=60)),
                ("entity_id", models.CharField(blank=True, default="", max_length=64)),
                ("action_url", models.CharField(blank=True, default="", max_length=200)),
                ("recommended_action", models.CharField(blank=True, default="", max_length=255)),
                ("is_read", models.BooleanField(db_index=True, default=False)),
                ("is_resolved", models.BooleanField(db_index=True, default=False)),
                ("snoozed_until", models.DateTimeField(blank=True, null=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("resolved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="resolved_alerts", to=settings.AUTH_USER_MODEL)),
                ("store", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="smart_alerts", to="stores.store")),
            ],
            options={"verbose_name": "Alerta inteligente", "verbose_name_plural": "Alertas inteligentes", "ordering": ["is_resolved", "is_read", "-updated_at"]},
        ),
    ]
