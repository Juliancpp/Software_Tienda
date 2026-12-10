# Generated manually for V3.0 user UI preferences (additive)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="ui_preferences",
            field=models.JSONField(
                blank=True, default=dict, verbose_name="Preferencias de interfaz"
            ),
        ),
    ]
