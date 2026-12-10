# Generated manually for V2 Demand Planning Settings (additive migration)

from decimal import Decimal
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("stores", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DemandPlanningSettings",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "default_horizon",
                    models.CharField(
                        choices=[
                            ("daily", "Diario"),
                            ("weekly", "Semanal"),
                            ("monthly", "Mensual"),
                        ],
                        default="weekly",
                        max_length=20,
                        verbose_name="Horizonte predeterminado",
                    ),
                ),
                (
                    "history_days",
                    models.PositiveIntegerField(
                        default=28, verbose_name="Días de historial utilizados"
                    ),
                ),
                (
                    "safety_stock_pct",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("20.00"),
                        max_digits=5,
                        verbose_name="Porcentaje de stock de seguridad (%)",
                    ),
                ),
                (
                    "default_lead_time_days",
                    models.PositiveIntegerField(
                        default=0,
                        verbose_name="Plazo de entrega predeterminado (días)",
                    ),
                ),
                (
                    "forecast_method",
                    models.CharField(
                        choices=[
                            ("auto", "Automático"),
                            ("moving_average", "Media móvil"),
                            ("weighted_moving_average", "Media móvil ponderada"),
                            ("linear_trend", "Tendencia lineal"),
                        ],
                        default="auto",
                        max_length=32,
                        verbose_name="Método de predicción",
                    ),
                ),
                (
                    "coverage_alert_days",
                    models.PositiveIntegerField(
                        default=7,
                        verbose_name="Umbral de cobertura para alertas (días)",
                    ),
                ),
                (
                    "show_financial_projection",
                    models.BooleanField(
                        default=True, verbose_name="Mostrar proyección financiera"
                    ),
                ),
                (
                    "show_purchase_recommendations",
                    models.BooleanField(
                        default=True,
                        verbose_name="Mostrar recomendaciones de compra",
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "store",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="demand_planning_settings",
                        to="stores.store",
                        verbose_name="Tienda",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="demand_settings_updates",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Configuración de planificación de demanda",
                "verbose_name_plural": "Configuraciones de planificación de demanda",
            },
        ),
    ]
