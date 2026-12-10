from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        SUPERADMIN = "superadmin", "Superadministrador"
        STORE_ADMIN = "store_admin", "Administrador de tienda"
        CASHIER = "cashier", "Cajero"

    role = models.CharField(
        "Rol",
        max_length=20,
        choices=Role.choices,
        default=Role.CASHIER,
    )
    phone = models.CharField("Teléfono", max_length=30, blank=True, default="")
    assigned_stores = models.ManyToManyField(
        "stores.Store",
        blank=True,
        related_name="employees",
        verbose_name="Tiendas asignadas",
    )
    ui_preferences = models.JSONField(
        "Preferencias de interfaz",
        default=dict,
        blank=True,
    )

    class Meta:
        ordering = ["username"]
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

    @property
    def is_superadmin(self) -> bool:
        return self.is_superuser or self.role == self.Role.SUPERADMIN

    @property
    def is_store_admin(self) -> bool:
        return self.role == self.Role.STORE_ADMIN

    @property
    def is_cashier(self) -> bool:
        return self.role == self.Role.CASHIER and not self.is_superuser

    def can_access_store(self, store_id: int | None) -> bool:
        if store_id is None:
            return self.is_superadmin
        if self.is_superadmin:
            return True
        return self.assigned_stores.filter(id=store_id, is_active=True).exists()

    def accessible_store_ids(self):
        from stores.models import Store

        if self.is_superadmin:
            return Store.objects.values_list("id", flat=True)
        return self.assigned_stores.filter(is_active=True).values_list("id", flat=True)

    def __str__(self):
        full = self.get_full_name().strip()
        return f"{full or self.username} ({self.get_role_display()})"
