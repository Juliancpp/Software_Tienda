# Generated manually for V3.0 margin targets & optional lot tracking (additive)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0002_product_replenishment_unit"),
    ]

    operations = [
        migrations.AddField(
            model_name="category",
            name="target_gross_margin_pct",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=5,
                null=True,
                verbose_name="Margen bruto objetivo (%)",
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="target_gross_margin_pct",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=5,
                null=True,
                verbose_name="Margen bruto objetivo (%)",
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="track_lots",
            field=models.BooleanField(
                default=False,
                verbose_name="Control opcional por lotes/caducidad",
            ),
        ),
    ]
