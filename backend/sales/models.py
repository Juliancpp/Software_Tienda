from decimal import Decimal
from django.conf import settings
from django.db import models


class Sale(models.Model):
    class Source(models.TextChoices):
        POS = "pos", "Ticket POS"
        EXCEL_IMPORT = "excel_import", "Histórico Excel"

    class Status(models.TextChoices):
        COMPLETED = "completed", "Completada"
        VOIDED = "voided", "Anulada"
        RETURNED = "returned", "Devuelta"

    class PaymentMethod(models.TextChoices):
        CASH = "cash", "Efectivo"
        CARD = "card", "Tarjeta"
        TRANSFER = "transfer", "Transferencia bancaria"
        MIXED = "mixed", "Pago mixto"
        HISTORICAL = "historical", "Histórico (no especificado)"

    ticket_number = models.CharField(max_length=40, unique=True)
    idempotency_key = models.CharField(
        max_length=64, unique=True, null=True, blank=True
    )
    store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="sales"
    )
    cash_session = models.ForeignKey(
        "cash_register.CashRegisterSession",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sales",
    )
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="sales",
    )
    customer = models.ForeignKey(
        "sales.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sales",
    )
    points_earned = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    points_redeemed = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    source = models.CharField(
        max_length=20, choices=Source.choices, default=Source.POS, db_index=True
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.COMPLETED, db_index=True
    )
    payment_method = models.CharField(
        max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.CASH
    )
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    discount_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    amount_received = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    change_given = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    void_reason = models.CharField(max_length=255, blank=True, default="")
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="voided_sales",
    )
    voided_at = models.DateTimeField(null=True, blank=True)
    sold_at = models.DateTimeField(db_index=True)
    external_key = models.CharField(
        max_length=128, unique=True, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sold_at", "-id"]
        verbose_name = "Venta"
        verbose_name_plural = "Ventas"

    def __str__(self):
        return f"{self.ticket_number} - ${self.total}"


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        "products.Product", on_delete=models.PROTECT, related_name="sale_items"
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=4)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = "Detalle de venta"
        verbose_name_plural = "Detalles de venta"

    @property
    def line_cost(self) -> Decimal:
        return (self.quantity * self.unit_cost).quantize(Decimal("0.01"))


class Customer(models.Model):
    """Registro sencillo de clientes frecuentes (datos mínimos LOPDP Ecuador)."""

    name = models.CharField("Nombre", max_length=150)
    phone = models.CharField("Teléfono (opcional)", max_length=40, blank=True, default="")
    email = models.EmailField("Correo (opcional)", blank=True, default="")
    preferences_consent = models.BooleanField(
        "Autoriza registro de preferencias comerciales", default=False
    )
    notes = models.CharField("Preferencias / notas", max_length=255, blank=True, default="")
    points_balance = models.DecimalField(
        "Puntos acumulados", max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Cliente"
        verbose_name_plural = "Clientes"

    def __str__(self):
        return self.name


class CustomerPointsLog(models.Model):
    class EventType(models.TextChoices):
        EARN = "earn", "Acumulación"
        REDEEM = "redeem", "Canje"
        ADJUST = "adjust", "Ajuste"

    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="points_logs"
    )
    sale = models.ForeignKey(
        Sale, null=True, blank=True, on_delete=models.SET_NULL, related_name="points_logs"
    )
    event_type = models.CharField(max_length=16, choices=EventType.choices)
    points = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Promotion(models.Model):
    class PromoType(models.TextChoices):
        PERCENT = "percent", "Descuento porcentual (%)"
        AMOUNT = "amount", "Descuento fijo (USD)"
        QUANTITY = "quantity", "Descuento por cantidad"
        COMBO = "combo", "Combo promocional"

    name = models.CharField("Nombre", max_length=150)
    promo_type = models.CharField(max_length=20, choices=PromoType.choices)
    store = models.ForeignKey(
        "stores.Store",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="promotions",
    )
    product = models.ForeignKey(
        "products.Product",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="promotions",
    )
    min_quantity = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("1.00")
    )
    discount_value = models.DecimalField(max_digits=12, decimal_places=2)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    stackable = models.BooleanField("Acumulable", default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Promoción"
        verbose_name_plural = "Promociones"


class SalePayment(models.Model):
    """Desglose de métodos de pago para ventas con pago mixto o único."""

    class Method(models.TextChoices):
        CASH = "cash", "Efectivo"
        CARD = "card", "Tarjeta"
        TRANSFER = "transfer", "Transferencia"

    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=16, choices=Method.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = "Pago de venta"
        verbose_name_plural = "Pagos de venta"


class SuspendedSale(models.Model):
    """Carrito suspendido temporalmente sin descontar inventario."""

    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="suspended_sales"
    )
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="suspended_sales",
    )
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL
    )
    label = models.CharField(max_length=120, blank=True, default="")
    items_json = models.JSONField(default=list)
    discount_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.CharField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Venta suspendida"
        verbose_name_plural = "Ventas suspendidas"


class SaleReturn(models.Model):
    """Devolución trazable parcial o total sin eliminar la venta original."""

    class RefundMethod(models.TextChoices):
        CASH = "cash", "Efectivo"
        TRANSFER = "transfer", "Transferencia"
        STORE_CREDIT = "store_credit", "Crédito / Nota interna"

    return_number = models.CharField(max_length=40, unique=True)
    sale = models.ForeignKey(Sale, on_delete=models.PROTECT, related_name="returns")
    store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="sale_returns"
    )
    cash_session = models.ForeignKey(
        "cash_register.CashRegisterSession",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sale_returns",
    )
    reason = models.CharField(max_length=255)
    refund_method = models.CharField(
        max_length=20, choices=RefundMethod.choices, default=RefundMethod.CASH
    )
    total_refund = models.DecimalField(max_digits=12, decimal_places=2)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="processed_returns",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Devolución de venta"
        verbose_name_plural = "Devoluciones de venta"


class SaleReturnItem(models.Model):
    class RestockAction(models.TextChoices):
        RESTOCK = "restock", "Reingresar a inventario"
        SHRINKAGE = "shrinkage", "Registrar como merma"

    sale_return = models.ForeignKey(
        SaleReturn, on_delete=models.CASCADE, related_name="items"
    )
    sale_item = models.ForeignKey(
        SaleItem, on_delete=models.PROTECT, related_name="return_items"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.PROTECT, related_name="return_items"
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=4)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    restock_action = models.CharField(
        max_length=16, choices=RestockAction.choices, default=RestockAction.RESTOCK
    )
