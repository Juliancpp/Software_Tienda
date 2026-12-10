from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    class Action(models.TextChoices):
        PRICE_CHANGE = "price_change", "Cambio de precio"
        COST_CHANGE = "cost_change", "Cambio de costo"
        INVENTORY_ADJUSTMENT = "inventory_adjustment", "Ajuste de inventario"
        SALE_VOID = "sale_void", "Anulación de venta"
        SALE_RETURN = "sale_return", "Devolución de venta"
        CASH_OPEN = "cash_open", "Apertura de caja"
        CASH_CLOSE = "cash_close", "Cierre de caja"
        USER_CHANGE = "user_change", "Gestión de usuario"
        SETTINGS_CHANGE = "settings_change", "Cambio de configuración"
        EXCEL_IMPORT = "excel_import", "Importación de Excel"
        EXPENSE_CHANGE = "expense_change", "Gestión de gasto"
        PURCHASE_ORDER = "purchase_order", "Orden de compra"
        PURCHASE_RECEIPT = "purchase_receipt", "Recepción de mercadería"
        STOCK_TRANSFER = "stock_transfer", "Transferencia entre tiendas"
        SHRINKAGE = "shrinkage", "Registro de merma"
        PHYSICAL_COUNT = "physical_count", "Conteo físico"
        BACKUP = "backup", "Respaldo de base de datos"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    store = models.ForeignKey(
        "stores.Store",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=40, choices=Action.choices)
    entity_type = models.CharField(max_length=60)
    entity_id = models.CharField(max_length=64, blank=True, default="")
    description = models.TextField()
    previous_data = models.JSONField(null=True, blank=True)
    new_data = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Registro de auditoría"
        verbose_name_plural = "Registros de auditoría"

    def __str__(self):
        return f"[{self.created_at}] {self.get_action_display()} - {self.entity_type}#{self.entity_id}"


def log_audit(
    *,
    user=None,
    store=None,
    action: str,
    entity_type: str,
    entity_id: str = "",
    description: str,
    previous_data=None,
    new_data=None,
):
    return AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        store=store,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        description=description,
        previous_data=previous_data,
        new_data=new_data,
    )
