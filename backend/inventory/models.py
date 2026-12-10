from decimal import Decimal
from django.conf import settings
from django.db import models


class StoreStock(models.Model):
    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="stock_items"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.CASCADE, related_name="stock_items"
    )
    quantity = models.DecimalField(
        "Stock actual", max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    min_stock = models.DecimalField(
        "Stock mínimo", max_digits=12, decimal_places=2, null=True, blank=True
    )
    max_stock = models.DecimalField(
        "Stock máximo", max_digits=12, decimal_places=2, null=True, blank=True
    )
    initial_stock = models.DecimalField(
        "Stock inicial", max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    initial_count_date = models.DateField(
        "Fecha conteo inicial", null=True, blank=True
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("store", "product")
        ordering = ["store__code", "product__sku"]
        verbose_name = "Existencia en tienda"
        verbose_name_plural = "Existencias en tienda"

    @property
    def status(self) -> str:
        if self.quantity <= 0:
            return "out_of_stock"
        if self.min_stock is not None and self.quantity <= self.min_stock:
            return "low_stock"
        return "ok"

    def __str__(self):
        return f"{self.store.code} - {self.product.sku}: {self.quantity}"


class InventoryMovement(models.Model):
    class MovementType(models.TextChoices):
        PURCHASE = "purchase", "Compra"
        SALE = "sale", "Venta"
        LOSS = "loss", "Baja"
        ADJUSTMENT_IN = "adjustment_in", "Ajuste positivo"
        ADJUSTMENT_OUT = "adjustment_out", "Ajuste negativo"
        RETURN_IN = "return_in", "Devolución"

    class Source(models.TextChoices):
        EXCEL_IMPORT = "excel_import", "Importación Excel"
        POS = "pos", "POS"
        MANUAL = "manual", "Manual"

    store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="inventory_movements"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.PROTECT, related_name="inventory_movements"
    )
    movement_type = models.CharField(max_length=20, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_amount = models.DecimalField(
        "Precio o costo unitario (USD)",
        max_digits=12,
        decimal_places=4,
        default=Decimal("0.0000"),
    )
    total_amount = models.DecimalField(
        "Valor total (USD)",
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    source = models.CharField(
        max_length=20, choices=Source.choices, default=Source.MANUAL
    )
    external_key = models.CharField(
        max_length=128, unique=True, null=True, blank=True
    )
    movement_date = models.DateField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_movements",
    )
    reason = models.CharField(max_length=255, blank=True, default="")
    reference_code = models.CharField(max_length=100, blank=True, default="")
    sale = models.ForeignKey(
        "sales.Sale",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_movements",
    )

    class Meta:
        ordering = ["-movement_date", "-id"]
        verbose_name = "Movimiento de inventario"
        verbose_name_plural = "Movimientos de inventario"

    @property
    def signed_quantity(self) -> Decimal:
        if self.movement_type in (
            self.MovementType.PURCHASE,
            self.MovementType.ADJUSTMENT_IN,
            self.MovementType.RETURN_IN,
        ):
            return self.quantity
        return -self.quantity


class StockoutRecord(models.Model):
    class Source(models.TextChoices):
        EXCEL_IMPORT = "excel_import", "Importación Excel"
        MANUAL = "manual", "Manual"
        POS = "pos", "POS"

    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="stockout_records"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.CASCADE, related_name="stockout_records"
    )
    date = models.DateField(db_index=True)
    note = models.CharField(max_length=255, blank=True, default="")
    source = models.CharField(
        max_length=20, choices=Source.choices, default=Source.MANUAL
    )
    external_key = models.CharField(
        max_length=128, unique=True, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = "Registro de agotamiento"
        verbose_name_plural = "Registros de agotamiento"


class InventoryLot(models.Model):
    """Lotes y fechas de vencimiento opcionales por producto y tienda (soporta FEFO)."""

    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="inventory_lots"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.CASCADE, related_name="inventory_lots"
    )
    supplier = models.ForeignKey(
        "suppliers.Supplier",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="inventory_lots",
    )
    lot_number = models.CharField("Número de lote", max_length=80)
    received_date = models.DateField("Fecha de recepción", db_index=True)
    expiration_date = models.DateField(
        "Fecha de vencimiento", null=True, blank=True, db_index=True
    )
    initial_quantity = models.DecimalField(max_digits=12, decimal_places=2)
    available_quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0.0000")
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["expiration_date", "received_date", "id"]
        verbose_name = "Lote de inventario"
        verbose_name_plural = "Lotes de inventario"

    def __str__(self):
        return f"{self.store.code} · {self.product.sku} · Lote {self.lot_number}"


class InventoryShrinkage(models.Model):
    """Registro trazable de mermas y pérdidas de inventario."""

    class Cause(models.TextChoices):
        EXPIRATION = "expiration", "Caducidad"
        DAMAGE = "damage", "Daño"
        THEFT = "theft", "Robo"
        BREAKAGE = "breakage", "Rotura"
        DETERIORATION = "deterioration", "Deterioro"
        INVENTORY_ERROR = "inventory_error", "Error de inventario"
        OTHER = "other", "Otras causas"

    store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="shrinkages"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.PROTECT, related_name="shrinkages"
    )
    lot = models.ForeignKey(
        InventoryLot,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="shrinkages",
    )
    cause = models.CharField(
        "Motivo", max_length=24, choices=Cause.choices, db_index=True
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4)
    total_cost = models.DecimalField(max_digits=12, decimal_places=2)
    occurred_date = models.DateField(db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="registered_shrinkages",
    )
    notes = models.TextField(blank=True, default="")
    movement = models.OneToOneField(
        InventoryMovement,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="shrinkage_record",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_date", "-id"]
        verbose_name = "Merma de inventario"
        verbose_name_plural = "Mermas de inventario"


class PhysicalCountSession(models.Model):
    """Sesión de conteo físico de inventario con conciliación de movimientos concurrentes."""

    class Status(models.TextChoices):
        OPEN = "open", "En progreso"
        COMPLETED = "completed", "Confirmado"
        CANCELLED = "cancelled", "Cancelado"

    store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="physical_counts"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True
    )
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="started_counts",
    )
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="completed_counts",
    )
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-started_at"]
        verbose_name = "Sesión de conteo físico"
        verbose_name_plural = "Sesiones de conteo físico"


class PhysicalCountLine(models.Model):
    session = models.ForeignKey(
        PhysicalCountSession, on_delete=models.CASCADE, related_name="lines"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.PROTECT, related_name="count_lines"
    )
    system_stock_at_start = models.DecimalField(max_digits=12, decimal_places=2)
    counted_quantity = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    concurrent_delta = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    final_difference = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    applied_movement = models.ForeignKey(
        InventoryMovement,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="physical_count_lines",
    )

    class Meta:
        unique_together = ("session", "product")
        ordering = ["product__sku"]


class StockTransfer(models.Model):
    """Transferencias controladas de mercadería entre tiendas sin duplicar inventario."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        CONFIRMED = "confirmed", "Confirmada"
        IN_TRANSIT = "in_transit", "En tránsito"
        RECEIVED = "received", "Recibida"
        CANCELLED = "cancelled", "Cancelada"

    transfer_number = models.CharField(max_length=40, unique=True)
    from_store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="outgoing_transfers"
    )
    to_store = models.ForeignKey(
        "stores.Store", on_delete=models.PROTECT, related_name="incoming_transfers"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_transfers",
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="received_transfers",
    )
    shipped_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Transferencia entre tiendas"
        verbose_name_plural = "Transferencias entre tiendas"


class StockTransferItem(models.Model):
    transfer = models.ForeignKey(
        StockTransfer, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        "products.Product", on_delete=models.PROTECT, related_name="transfer_items"
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0.0000")
    )

    class Meta:
        verbose_name = "Ítem de transferencia"
        verbose_name_plural = "Ítems de transferencia"
