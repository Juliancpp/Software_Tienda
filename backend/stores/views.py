from decimal import Decimal
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import (
    IsStoreAdminOrSuperAdmin,
    IsSuperAdmin,
    resolve_authorized_store_ids,
)
from audit.models import log_audit
from stores.models import DemandPlanningSettings, Store, SystemSettings
from stores.serializers import (
    DemandPlanningSettingsSerializer,
    StoreSerializer,
    SystemSettingsSerializer,
)


def _json_safe(data: dict) -> dict:
    return {
        k: (str(v) if isinstance(v, Decimal) else v)
        for k, v in data.items()
    }


class StoreListCreateView(generics.ListCreateAPIView):
    serializer_class = StoreSerializer
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSuperAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.is_superadmin:
            return Store.objects.all()
        return user.assigned_stores.filter(is_active=True)


class StoreDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = StoreSerializer

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsSuperAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.is_superadmin:
            return Store.objects.all()
        return user.assigned_stores.filter(is_active=True)


class SystemSettingsView(APIView):
    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsSuperAdmin()]
        return [IsAuthenticated()]

    def get(self, request):
        obj = SystemSettings.get_solo()
        return Response(SystemSettingsSerializer(obj).data)

    def patch(self, request):
        obj = SystemSettings.get_solo()
        prev = SystemSettingsSerializer(obj).data
        serializer = SystemSettingsSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        log_audit(
            user=request.user,
            action="settings_change",
            entity_type="SystemSettings",
            entity_id="1",
            description="Actualización de configuración general",
            previous_data=_json_safe(prev),
            new_data=_json_safe(serializer.data),
        )
        return Response(serializer.data)


class DemandPlanningSettingsView(APIView):
    """Configuración de planificación de demanda (global o por tienda)."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def _resolve_target_store(self, request, for_write: bool = False) -> Store | None:
        raw_store = request.query_params.get("store_id")
        if raw_store is None and isinstance(request.data, dict):
            raw_store = request.data.get("store_id")

        if raw_store in (None, "", "all", "global"):
            if for_write and not request.user.is_superadmin:
                raise PermissionDenied(
                    "Solo el superadministrador puede modificar la configuración global de planificación de demanda."
                )
            return None

        store_ids = resolve_authorized_store_ids(request.user, raw_store)
        return generics.get_object_or_404(Store, pk=store_ids[0])

    def _get_or_create_settings(self, store: Store | None, create_if_missing: bool = False):
        if store is None:
            return DemandPlanningSettings.get_global(), False
        existing = DemandPlanningSettings.objects.filter(store=store).first()
        if existing is not None:
            return existing, False
        if not create_if_missing:
            global_cfg = DemandPlanningSettings.get_global()
            return global_cfg, True
        global_cfg = DemandPlanningSettings.get_global()
        obj = DemandPlanningSettings.objects.create(
            store=store,
            default_horizon=global_cfg.default_horizon,
            history_days=global_cfg.history_days,
            safety_stock_pct=global_cfg.safety_stock_pct,
            default_lead_time_days=global_cfg.default_lead_time_days,
            forecast_method=global_cfg.forecast_method,
            coverage_alert_days=global_cfg.coverage_alert_days,
            show_financial_projection=global_cfg.show_financial_projection,
            show_purchase_recommendations=global_cfg.show_purchase_recommendations,
        )
        return obj, False

    def get(self, request):
        store = self._resolve_target_store(request, for_write=False)
        obj, inherited = self._get_or_create_settings(store, create_if_missing=False)
        data = DemandPlanningSettingsSerializer(obj).data
        data["scope"] = "store" if (store is not None and not inherited) else "global"
        data["inherited_from_global"] = inherited
        data["requested_store_id"] = store.id if store else None
        data["defaults"] = {
            "default_horizon": DemandPlanningSettings.DEFAULTS["default_horizon"],
            "history_days": DemandPlanningSettings.DEFAULTS["history_days"],
            "safety_stock_pct": str(DemandPlanningSettings.DEFAULTS["safety_stock_pct"]),
            "default_lead_time_days": DemandPlanningSettings.DEFAULTS["default_lead_time_days"],
            "forecast_method": DemandPlanningSettings.DEFAULTS["forecast_method"],
            "coverage_alert_days": DemandPlanningSettings.DEFAULTS["coverage_alert_days"],
            "show_financial_projection": DemandPlanningSettings.DEFAULTS["show_financial_projection"],
            "show_purchase_recommendations": DemandPlanningSettings.DEFAULTS["show_purchase_recommendations"],
        }
        return Response(data)

    def patch(self, request):
        store = self._resolve_target_store(request, for_write=True)
        obj, _ = self._get_or_create_settings(store, create_if_missing=True)
        prev = DemandPlanningSettingsSerializer(obj).data
        serializer = DemandPlanningSettingsSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        log_audit(
            user=request.user,
            store=store,
            action="settings_change",
            entity_type="DemandPlanningSettings",
            entity_id=str(obj.id),
            description=(
                f"Actualización de planificación de demanda ({store.code if store else 'Global'})"
            ),
            previous_data=_json_safe(prev),
            new_data=_json_safe(serializer.data),
        )
        data = dict(serializer.data)
        data["scope"] = "store" if store is not None else "global"
        data["inherited_from_global"] = False
        data["requested_store_id"] = store.id if store else None
        return Response(data)

    def post(self, request):
        """Restaura valores predeterminados cuando action='reset'."""
        action = request.data.get("action")
        if action != "reset":
            return Response(
                {"detail": "Acción no soportada. Usa action='reset' para restaurar valores predeterminados."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        store = self._resolve_target_store(request, for_write=True)
        obj, _ = self._get_or_create_settings(store, create_if_missing=True)
        prev = DemandPlanningSettingsSerializer(obj).data
        obj.reset_to_defaults(user=request.user)
        new_data = DemandPlanningSettingsSerializer(obj).data
        log_audit(
            user=request.user,
            store=store,
            action="settings_change",
            entity_type="DemandPlanningSettings",
            entity_id=str(obj.id),
            description=(
                f"Restauración de valores predeterminados de planificación de demanda ({store.code if store else 'Global'})"
            ),
            previous_data=_json_safe(prev),
            new_data=_json_safe(new_data),
        )
        data = dict(new_data)
        data["scope"] = "store" if store is not None else "global"
        data["inherited_from_global"] = False
        data["requested_store_id"] = store.id if store else None
        return Response(data)
