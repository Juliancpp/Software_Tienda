from django.core.management.base import BaseCommand

from finance.services import sync_smart_alerts
from stores.models import Store


class Command(BaseCommand):
    help = "Actualiza de forma deduplicada el Centro de Alertas Inteligentes."

    def handle(self, *args, **options):
        store_ids = list(Store.objects.filter(is_active=True).values_list("id", flat=True))
        stats = sync_smart_alerts(store_ids)
        self.stdout.write(
            self.style.SUCCESS(
                f"Alertas sincronizadas: creadas={stats['created']}, "
                f"actualizadas={stats['updated']}, evaluadas={stats['active_evaluated']}."
            )
        )
