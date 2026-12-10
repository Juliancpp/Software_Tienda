from decimal import Decimal
from django.conf import settings
from django.db import models


class Store(models.Model):
    code = models.CharField("Código", max_length=20, unique=True)
    name = models.CharField("Nombre comercial", max_length=150)
    neighborhood = models.CharField("Barrio / Sector", max_length=150, blank=True, default="")
    address = models.CharField("Dirección", max_length=255, blank=True, default="")
    schedule = models.CharField("Horario", max_length=100, blank=True, default="")
    closed_days = models.CharField("Días cerrados", max_length=100, blank=True, default="")
    is_active = models.BooleanField("Activa", default=True)
    created_at = models.DateTimeField("Fecha de creación", auto_now_add=True)
    updated_at = models.DateTimeField("Fecha de actualización", auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = "Tienda"
        verbose_name_plural = "Tiendas"

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        if self.name:
            self.name = self.name.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} - {self.name}"


class SystemSettings(models.Model):
    """Configuración centralizada de marca y reglas operativas globales."""

    app_name = models.CharField("Nombre de marca", max_length=100, default="POS Manager")
    tagline = models.CharField(
        "Subtítulo", max_length=150, default="Gestión comercial y punto de venta"
    )
    primary_color = models.CharField("Color primario (HEX)", max_length=20, default="#10b981")
    logo_url = models.CharField("URL del logotipo", max_length=255, blank=True, default="")
    allow_negative_stock = models.BooleanField("Permitir stock negativo", default=False)
    max_cashier_discount_pct = models.DecimalField(
        "Descuento máximo de cajero (%)",
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    receipt_footer_note = models.CharField(
        "Nota en comprobante no fiscal",
        max_length=255,
        default="Comprobante interno no válido como factura electrónica SRI.",
    )
    receipt_paper_width = models.CharField(
        "Ancho de papel térmico",
        max_length=10,
        choices=[("58mm", "58 mm"), ("80mm", "80 mm")],
        default="80mm",
    )
    business_phone = models.CharField("Teléfono comercial", max_length=40, blank=True, default="")
    business_address = models.CharField("Dirección comercial", max_length=255, blank=True, default="")
    # Márgenes y precios
    default_target_margin_pct = models.DecimalField(
        "Margen bruto objetivo global (%)",
        max_digits=5,
        decimal_places=2,
        default=Decimal("25.00"),
    )
    # Inteligencia de productos (ABC / XYZ / Estancado)
    abc_a_threshold_pct = models.DecimalField(
        "Umbral ABC grupo A (%)", max_digits=5, decimal_places=2, default=Decimal("80.00")
    )
    abc_b_threshold_pct = models.DecimalField(
        "Umbral ABC grupo B acumulado (%)", max_digits=5, decimal_places=2, default=Decimal("95.00")
    )
    xyz_x_cv_threshold = models.DecimalField(
        "Umbral CV máximo clase X", max_digits=5, decimal_places=2, default=Decimal("0.35")
    )
    xyz_y_cv_threshold = models.DecimalField(
        "Umbral CV máximo clase Y", max_digits=5, decimal_places=2, default=Decimal("0.75")
    )
    stagnant_days_default = models.PositiveIntegerField(
        "Días predeterminados para inventario estancado", default=30
    )
    # Inventario avanzado (caducidad)
    expiry_alert_days = models.PositiveIntegerField(
        "Días de anticipación alerta de caducidad", default=15
    )
    allow_expired_sale = models.BooleanField(
        "Permitir venta de lotes vencidos (no recomendado)", default=False
    )
    # Clientes y fidelización
    loyalty_enabled = models.BooleanField("Activar programa de puntos", default=False)
    loyalty_points_per_usd = models.DecimalField(
        "Puntos ganados por cada $1 USD", max_digits=6, decimal_places=2, default=Decimal("1.00")
    )
    loyalty_point_value_usd = models.DecimalField(
        "Valor en USD de cada punto al canjear", max_digits=6, decimal_places=4, default=Decimal("0.0500")
    )
    # Alertas y respaldos
    enabled_alert_categories = models.JSONField(
        "Categorías de alertas activas", default=list, blank=True
    )
    backup_retention_days = models.PositiveIntegerField(
        "Retención de respaldos (días)", default=30
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="settings_updates",
    )

    class Meta:
        verbose_name = "Configuración del sistema"
        verbose_name_plural = "Configuración del sistema"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return self.app_name


class DemandPlanningSettings(models.Model):
    """Parámetros de planificación de demanda (global si store=None o por tienda)."""

    class Horizon(models.TextChoices):
        DAILY = "daily", "Diario"
        WEEKLY = "weekly", "Semanal"
        MONTHLY = "monthly", "Mensual"

    class ForecastMethod(models.TextChoices):
        AUTO = "auto", "Automático"
        MOVING_AVERAGE = "moving_average", "Media móvil"
        WEIGHTED_MOVING_AVERAGE = "weighted_moving_average", "Media móvil ponderada"
        LINEAR_TREND = "linear_trend", "Tendencia lineal"

    DEFAULTS = {
        "default_horizon": Horizon.WEEKLY,
        "history_days": 28,
        "safety_stock_pct": Decimal("20.00"),
        "default_lead_time_days": 0,
        "forecast_method": ForecastMethod.AUTO,
        "coverage_alert_days": 7,
        "show_financial_projection": True,
        "show_purchase_recommendations": True,
    }

    store = models.OneToOneField(
        Store,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="demand_planning_settings",
        verbose_name="Tienda",
    )
    default_horizon = models.CharField(
        "Horizonte predeterminado",
        max_length=20,
        choices=Horizon.choices,
        default=Horizon.WEEKLY,
    )
    history_days = models.PositiveIntegerField(
        "Días de historial utilizados", default=28
    )
    safety_stock_pct = models.DecimalField(
        "Porcentaje de stock de seguridad (%)",
        max_digits=5,
        decimal_places=2,
        default=Decimal("20.00"),
    )
    default_lead_time_days = models.PositiveIntegerField(
        "Plazo de entrega predeterminado (días)", default=0
    )
    forecast_method = models.CharField(
        "Método de predicción",
        max_length=32,
        choices=ForecastMethod.choices,
        default=ForecastMethod.AUTO,
    )
    coverage_alert_days = models.PositiveIntegerField(
        "Umbral de cobertura para alertas (días)", default=7
    )
    show_financial_projection = models.BooleanField(
        "Mostrar proyección financiera", default=True
    )
    show_purchase_recommendations = models.BooleanField(
        "Mostrar recomendaciones de compra", default=True
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="demand_settings_updates",
    )

    class Meta:
        verbose_name = "Configuración de planificación de demanda"
        verbose_name_plural = "Configuraciones de planificación de demanda"

    @classmethod
    def get_global(cls, create: bool = True):
        obj = cls.objects.filter(store__isnull=True).order_by("id").first()
        if obj is None:
            if create:
                obj = cls.objects.create(store=None, **cls.DEFAULTS)
            else:
                obj = cls(store=None, **cls.DEFAULTS)
        return obj

    @classmethod
    def get_for_store(cls, store_id: int | None = None, create: bool = True):
        if store_id is not None:
            store_cfg = cls.objects.filter(store_id=store_id).first()
            if store_cfg is not None:
                return store_cfg
        return cls.get_global(create=create)

    def reset_to_defaults(self, user=None):
        for field, value in self.DEFAULTS.items():
            setattr(self, field, value)
        if user is not None:
            self.updated_by = user
        self.save()
        return self

    def __str__(self):
        scope = self.store.code if self.store else "Global"
        return f"Planificación de demanda ({scope})"
