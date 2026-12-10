# Generated manually for V2.1 commercial replenishment unit configuration (additive)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="allow_fractional_purchase",
            field=models.BooleanField(
                default=False,
                verbose_name="Permitir compra fraccionada (peso/volumen a granel)",
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="replenishment_unit",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Opcional: ej. botella, paquete, unidad, kg. No altera registros históricos.",
                max_length=40,
                verbose_name="Unidad comercial de reposición",
            ),
        ),
    ]
