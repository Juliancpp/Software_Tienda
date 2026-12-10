from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone


class SupplierProduct(models.Model):
    """Asociación producto <-> proveedor con condiciones comerciales y costo."""

    supplier = models.ForeignKey(
        "suppliers.Supplier",
        on_delete=models.CASCADE,
        related_name="supplier_products",
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="supplier_options",
    )
    unit_cost = models.DecimalField(
        "Costo unitario (USD)", max_digits=12, decimal_places=4
    )
    commercial_unit = models.CharField(
        "Unidad comercial", max_length=40, default="unidad"
    )
    min_order_qty = models.DecimalField(
        "Cantidad mínima de compra",
        max_digits=12,
        decimal_places=2,
        default=Decimal("1.00"),
    )
    lead_time_days = models.PositiveIntegerField("Plazo de entrega (días)", default=1)
    is_available = models.BooleanField("Disponible", default=True)
    is_preferred = models.BooleanField("Proveedor preferido", default=False)
    payment_terms = models.CharField(
        "Condiciones de pago", max_length=120, blank=True, default=""
    )
    notes = models.TextField("Observaciones", blank=True, default="")
    price_updated_at = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("supplier", "product")
        ordering = ["product__sku", "unit_cost"]
        verbose_name = "Producto por proveedor"
        verbose_name_plural = "Productos por proveedor"

    def __str__(self):
        return f"{self.product.sku} @ {self.supplier.code}: ${self.unit_cost}"


class SupplierCostHistory(models.Model):
    supplier = models.ForeignKey(
        "suppliers.Supplier",
        on_delete=models.CASCADE,
        related_name="cost_history",
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="supplier_cost_history",
    )
    old_cost = models.DecimalField(max_digits=12, decimal_places=4)
    new_cost = models.DecimalField(max_digits=12, decimal_places=4)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    reason = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Historial de costo de proveedor"
        verbose_name_plural = "Historiales de costos de proveedor"


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        CONFIRMED = "confirmed", "Confirmada"
        SENT = "sent", "Enviada"
        PARTIALLY_RECEIVED = "partially_received", "Parcialmente recibida"
        RECEIVED = "received", "Recibida"
        CANCELLED = "cancelled", "Cancelada"

    order_number = models.CharField("Número de orden", max_length=40, unique=True)
    store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="purchase_orders"
    )
    supplier = models.ForeignKey(
        "suppliers.Supplier",
        on_delete=models.PROTECT,
        related_name="purchase_orders",
    )
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    order_date = models.DateField(default=timezone.localdate, db_index=True)
    expected_delivery_date = models.DateField(null=True, blank=True, db_index=True)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    discount_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_purchase_orders",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-order_date", "-id"]
        verbose_name = "Orden de compra"
        verbose_name_plural = "Órdenes de compra"

    def __str__(self):
        return f"{self.order_number} ({self.supplier.code} -> {self.store.code})"


class PurchaseOrderItem(models.Model):
    order = models.ForeignKey(
        PurchaseOrder, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="purchase_order_items",
    )
    quantity_ordered = models.DecimalField(max_digits=12, decimal_places=2)
    quantity_received = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = "Ítem de orden de compra"
        verbose_name_plural = "Ítems de orden de compra"

    @property
    def quantity_pending(self) -> Decimal:
        return max(Decimal("0.00"), self.quantity_ordered - self.quantity_received)


class PurchaseReceipt(models.Model):
    order = models.ForeignKey(
        PurchaseOrder, on_delete=models.PROTECT, related_name="receipts"
    )
    idempotency_key = models.CharField(
        max_length=64, unique=True, null=True, blank=True
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="purchase_receipts",
    )
    received_at = models.DateTimeField(default=timezone.now)
    is_partial = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-received_at"]
        verbose_name = "Recepción de compra"
        verbose_name_plural = "Recepciones de compra"


class PurchaseReceiptItem(models.Model):
    receipt = models.ForeignKey(
        PurchaseReceipt, on_delete=models.CASCADE, related_name="items"
    )
    order_item = models.ForeignKey(
        PurchaseOrderItem, on_delete=models.PROTECT, related_name="receipt_items"
    )
    quantity_received = models.DecimalField(max_digits=12, decimal_places=2)
    actual_unit_cost = models.DecimalField(max_digits=12, decimal_places=4)
    lot_number = models.CharField(max_length=80, blank=True, default="")
    expiration_date = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "Detalle de recepción"
        verbose_name_plural = "Detalles de recepción"
