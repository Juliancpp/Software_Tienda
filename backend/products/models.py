from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField("Nombre", max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    target_gross_margin_pct = models.DecimalField(
        "Margen bruto objetivo (%)",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Categoría"
        verbose_name_plural = "Categorías"

    def save(self, *args, **kwargs):
        if self.name:
            self.name = self.name.strip()
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    sku = models.CharField("SKU", max_length=30, unique=True)
    barcode = models.CharField(
        "Código de barras", max_length=64, unique=True, null=True, blank=True
    )
    name = models.CharField("Nombre", max_length=180)
    description = models.TextField("Descripción", blank=True, default="")
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products"
    )
    unit = models.CharField("Unidad de medida", max_length=40, default="unidad")
    replenishment_unit = models.CharField(
        "Unidad comercial de reposición",
        max_length=40,
        blank=True,
        default="",
        help_text="Opcional: ej. botella, paquete, unidad, kg. No altera registros históricos.",
    )
    allow_fractional_purchase = models.BooleanField(
        "Permitir compra fraccionada (peso/volumen a granel)", default=False
    )
    units_per_box = models.PositiveIntegerField("Unidades por caja", default=1)
    supplier = models.ForeignKey(
        "suppliers.Supplier",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
    )
    cost_price = models.DecimalField(
        "Costo unitario (USD)", max_digits=12, decimal_places=4, default=Decimal("0.0000")
    )
    sale_price = models.DecimalField(
        "Precio de venta (USD)", max_digits=12, decimal_places=4, default=Decimal("0.0000")
    )
    is_perishable = models.BooleanField("Perecible", default=False)
    track_lots = models.BooleanField("Control opcional por lotes/caducidad", default=False)
    target_gross_margin_pct = models.DecimalField(
        "Margen bruto objetivo (%)",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    is_favorite = models.BooleanField("Favorito en POS", default=False)
    image_url = models.CharField("URL de imagen", max_length=255, blank=True, default="")
    is_active = models.BooleanField("Activo", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sku"]
        verbose_name = "Producto"
        verbose_name_plural = "Productos"

    def save(self, *args, **kwargs):
        if self.sku:
            self.sku = self.sku.strip().upper()
        if self.name:
            self.name = self.name.strip()
        if self.barcode is not None:
            self.barcode = self.barcode.strip() or None
        super().save(*args, **kwargs)

    @property
    def unit_gross_profit(self) -> Decimal:
        return (self.sale_price - self.cost_price).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

    @property
    def gross_margin_pct(self) -> Decimal:
        if self.sale_price <= 0:
            return Decimal("0.00")
        return (
            ((self.sale_price - self.cost_price) / self.sale_price) * Decimal("100")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @property
    def markup_pct(self) -> Decimal:
        if self.cost_price <= 0:
            return Decimal("0.00")
        return (
            ((self.sale_price - self.cost_price) / self.cost_price) * Decimal("100")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def get_effective_sale_price(self, store_id: int | None = None) -> Decimal:
        if store_id is not None:
            override = self.store_prices.filter(store_id=store_id).first()
            if override is not None:
                return override.sale_price
        return self.sale_price

    def __str__(self):
        return f"{self.sku} - {self.name}"


class StoreProductPrice(models.Model):
    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="product_prices"
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="store_prices"
    )
    sale_price = models.DecimalField(
        "Precio de venta en tienda (USD)", max_digits=12, decimal_places=4
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("store", "product")
        verbose_name = "Precio por tienda"
        verbose_name_plural = "Precios por tienda"


class PriceHistory(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="price_history"
    )
    store = models.ForeignKey(
        "stores.Store",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="price_history",
    )
    old_cost = models.DecimalField(max_digits=12, decimal_places=4)
    new_cost = models.DecimalField(max_digits=12, decimal_places=4)
    old_price = models.DecimalField(max_digits=12, decimal_places=4)
    new_price = models.DecimalField(max_digits=12, decimal_places=4)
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
        verbose_name = "Historial de precios"
        verbose_name_plural = "Historiales de precios"
