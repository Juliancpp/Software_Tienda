from decimal import Decimal
from django.conf import settings
from django.db import models


class Expense(models.Model):
    class Category(models.TextChoices):
        RENT = "rent", "Arriendo"
        SALARIES = "salaries", "Sueldos"
        UTILITIES = "utilities", "Servicios básicos"
        INTERNET = "internet", "Internet"
        TRANSPORT = "transport", "Transporte"
        MAINTENANCE = "maintenance", "Mantenimiento"
        ADVERTISING = "advertising", "Publicidad"
        COMMISSIONS = "commissions", "Comisiones"
        LOSSES = "losses", "Pérdidas"
        OTHER = "other", "Otros gastos operativos"

    class PaymentMethod(models.TextChoices):
        CASH = "cash", "Efectivo"
        TRANSFER = "transfer", "Transferencia"
        CARD = "card", "Tarjeta"
        OTHER = "other", "Otro"

    class ExpenseType(models.TextChoices):
        FIXED = "fixed", "Fijo"
        VARIABLE = "variable", "Variable"

    class Frequency(models.TextChoices):
        ONE_TIME = "one_time", "Único"
        RECURRING = "recurring", "Recurrente (mensual)"

    class Status(models.TextChoices):
        PAID = "paid", "Pagado"
        PENDING = "pending", "Pendiente"
        VOIDED = "voided", "Anulado"

    store = models.ForeignKey(
        "stores.Store",
        on_delete=models.PROTECT,
        related_name="expenses",
        verbose_name="Tienda",
    )
    category = models.CharField(
        "Categoría", max_length=30, choices=Category.choices, db_index=True
    )
    description = models.CharField("Descripción", max_length=255)
    amount = models.DecimalField("Importe (USD)", max_digits=12, decimal_places=2)
    expense_date = models.DateField("Fecha del gasto", db_index=True)
    payment_method = models.CharField(
        "Método de pago",
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.CASH,
    )
    expense_type = models.CharField(
        "Tipo de gasto",
        max_length=16,
        choices=ExpenseType.choices,
        default=ExpenseType.FIXED,
    )
    frequency = models.CharField(
        "Frecuencia",
        max_length=16,
        choices=Frequency.choices,
        default=Frequency.ONE_TIME,
    )
    recurrence_day = models.PositiveSmallIntegerField(
        "Día del mes (recurrente)", null=True, blank=True
    )
    status = models.CharField(
        "Estado",
        max_length=16,
        choices=Status.choices,
        default=Status.PAID,
        db_index=True,
    )
    notes = models.TextField("Observaciones", blank=True, default="")
    receipt_reference = models.CharField(
        "Comprobante / Referencia", max_length=120, blank=True, default=""
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_expenses",
    )
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="voided_expenses",
    )
    void_reason = models.CharField(max_length=255, blank=True, default="")
    voided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-expense_date", "-id"]
        verbose_name = "Gasto operativo"
        verbose_name_plural = "Gastos operativos"

    def __str__(self):
        return f"{self.store.code} · {self.get_category_display()} (${self.amount})"


class CommercialGoal(models.Model):
    class PeriodType(models.TextChoices):
        DAILY = "daily", "Diaria"
        WEEKLY = "weekly", "Semanal"
        MONTHLY = "monthly", "Mensual"

    class Metric(models.TextChoices):
        REVENUE = "revenue", "Ingresos netos (USD)"
        GROSS_PROFIT = "gross_profit", "Ganancia bruta (USD)"
        UNITS = "units", "Unidades vendidas"

    store = models.ForeignKey(
        "stores.Store",
        on_delete=models.CASCADE,
        related_name="commercial_goals",
        verbose_name="Tienda",
    )
    period_type = models.CharField(
        "Período", max_length=16, choices=PeriodType.choices, default=PeriodType.MONTHLY
    )
    metric = models.CharField(
        "Métrica", max_length=20, choices=Metric.choices, default=Metric.REVENUE
    )
    target_value = models.DecimalField("Meta", max_digits=14, decimal_places=2)
    start_date = models.DateField("Inicio")
    end_date = models.DateField("Fin")
    is_active = models.BooleanField("Activa", default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_goals",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "store__code"]
        verbose_name = "Meta comercial"
        verbose_name_plural = "Metas comerciales"

    def __str__(self):
        return f"{self.store.code} · {self.get_metric_display()} ({self.target_value})"


class SmartAlert(models.Model):
    class Priority(models.TextChoices):
        CRITICAL = "critical", "Crítica"
        HIGH = "high", "Alta"
        MEDIUM = "medium", "Media"
        LOW = "low", "Baja"

    class AlertType(models.TextChoices):
        STOCKOUT_RISK = "stockout_risk", "Riesgo de agotamiento"
        OUT_OF_STOCK = "out_of_stock", "Stock agotado"
        EXCESS_INVENTORY = "excess_inventory", "Inventario excesivo"
        STAGNANT_PRODUCT = "stagnant_product", "Producto estancado"
        LOW_MARGIN = "low_margin", "Margen bajo"
        BELOW_COST = "below_cost", "Venta por debajo del costo"
        SUPPLIER_COST_UP = "supplier_cost_up", "Aumento de costo de proveedor"
        DELAYED_ORDER = "delayed_order", "Pedido retrasado"
        EXPIRING_SOON = "expiring_soon", "Próximo a vencer"
        EXPIRED_LOT = "expired_lot", "Lote vencido"
        CASH_DIFFERENCE = "cash_difference", "Diferencia de caja"
        PENDING_EXPENSE = "pending_expense", "Gasto pendiente"
        RISING_DEMAND = "rising_demand", "Demanda creciente"
        SALES_DROP = "sales_drop", "Caída de ventas"
        STALE_DATA = "stale_data", "Datos históricos desactualizados"
        BACKUP_PENDING = "backup_pending", "Respaldo pendiente o fallido"

    dedup_key = models.CharField(max_length=160, unique=True, db_index=True)
    alert_type = models.CharField(
        max_length=32, choices=AlertType.choices, db_index=True
    )
    priority = models.CharField(
        max_length=16, choices=Priority.choices, default=Priority.MEDIUM, db_index=True
    )
    store = models.ForeignKey(
        "stores.Store",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="smart_alerts",
    )
    title = models.CharField(max_length=180)
    description = models.TextField()
    entity_type = models.CharField(max_length=60, blank=True, default="")
    entity_id = models.CharField(max_length=64, blank=True, default="")
    action_url = models.CharField(max_length=200, blank=True, default="")
    recommended_action = models.CharField(max_length=255, blank=True, default="")
    is_read = models.BooleanField(default=False, db_index=True)
    is_resolved = models.BooleanField(default=False, db_index=True)
    snoozed_until = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="resolved_alerts",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["is_resolved", "is_read", "-updated_at"]
        verbose_name = "Alerta inteligente"
        verbose_name_plural = "Alertas inteligentes"

    def __str__(self):
        return f"[{self.get_priority_display()}] {self.title}"


class BackupRecord(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "success", "Exitoso"
        FAILED = "failed", "Fallido"
        PENDING = "pending", "Pendiente"

    filename = models.CharField(max_length=200)
    storage_dir = models.CharField(max_length=255, blank=True, default="")
    size_bytes = models.BigIntegerField(default=0)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.SUCCESS
    )
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="backups_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Registro de respaldo"
        verbose_name_plural = "Registros de respaldos"

    def __str__(self):
        return f"{self.filename} ({self.get_status_display()})"
