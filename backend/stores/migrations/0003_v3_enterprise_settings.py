# Generated manually for V3.0 modular enterprise settings (additive)

from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("stores", "0002_demandplanningsettings"),
    ]

    operations = [
        migrations.AddField(
            model_name="systemsettings",
            name="abc_a_threshold_pct",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("80.00"),
                max_digits=5,
                verbose_name="Umbral ABC grupo A (%)",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="abc_b_threshold_pct",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("95.00"),
                max_digits=5,
                verbose_name="Umbral ABC grupo B acumulado (%)",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="allow_expired_sale",
            field=models.BooleanField(
                default=False,
                verbose_name="Permitir venta de lotes vencidos (no recomendado)",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="backup_retention_days",
            field=models.PositiveIntegerField(
                default=30, verbose_name="Retención de respaldos (días)"
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="business_address",
            field=models.CharField(
                blank=True,
                default="",
                max_length=255,
                verbose_name="Dirección comercial",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="business_phone",
            field=models.CharField(
                blank=True,
                default="",
                max_length=40,
                verbose_name="Teléfono comercial",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="default_target_margin_pct",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("25.00"),
                max_digits=5,
                verbose_name="Margen bruto objetivo global (%)",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="enabled_alert_categories",
            field=models.JSONField(
                blank=True,
                default=list,
                verbose_name="Categorías de alertas activas",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="expiry_alert_days",
            field=models.PositiveIntegerField(
                default=15, verbose_name="Días de anticipación alerta de caducidad"
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="loyalty_enabled",
            field=models.BooleanField(
                default=False, verbose_name="Activar programa de puntos"
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="loyalty_point_value_usd",
            field=models.DecimalField(
                decimal_places=4,
                default=Decimal("0.0500"),
                max_digits=6,
                verbose_name="Valor en USD de cada punto al canjear",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="loyalty_points_per_usd",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("1.00"),
                max_digits=6,
                verbose_name="Puntos ganados por cada $1 USD",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="receipt_paper_width",
            field=models.CharField(
                choices=[("58mm", "58 mm"), ("80mm", "80 mm")],
                default="80mm",
                max_length=10,
                verbose_name="Ancho de papel térmico",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="stagnant_days_default",
            field=models.PositiveIntegerField(
                default=30,
                verbose_name="Días predeterminados para inventario estancado",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="xyz_x_cv_threshold",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.35"),
                max_digits=5,
                verbose_name="Umbral CV máximo clase X",
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="xyz_y_cv_threshold",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.75"),
                max_digits=5,
                verbose_name="Umbral CV máximo clase Y",
            ),
        ),
    ]
