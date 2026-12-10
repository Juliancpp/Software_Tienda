from decimal import Decimal
from rest_framework import serializers
from stores.models import DemandPlanningSettings, Store, SystemSettings


class StoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = [
            "id",
            "code",
            "name",
            "neighborhood",
            "address",
            "schedule",
            "closed_days",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class SystemSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSettings
        fields = [
            "app_name",
            "tagline",
            "primary_color",
            "logo_url",
            "allow_negative_stock",
            "max_cashier_discount_pct",
            "receipt_footer_note",
            "receipt_paper_width",
            "business_phone",
            "business_address",
            "default_target_margin_pct",
            "abc_a_threshold_pct",
            "abc_b_threshold_pct",
            "xyz_x_cv_threshold",
            "xyz_y_cv_threshold",
            "stagnant_days_default",
            "expiry_alert_days",
            "allow_expired_sale",
            "loyalty_enabled",
            "loyalty_points_per_usd",
            "loyalty_point_value_usd",
            "enabled_alert_categories",
            "backup_retention_days",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate(self, attrs):
        a = attrs.get("abc_a_threshold_pct", getattr(self.instance, "abc_a_threshold_pct", Decimal("80.00")))
        b = attrs.get("abc_b_threshold_pct", getattr(self.instance, "abc_b_threshold_pct", Decimal("95.00")))
        if a <= Decimal("0") or a >= b or b > Decimal("100"):
            raise serializers.ValidationError(
                {"abc_a_threshold_pct": "Los umbrales ABC deben cumplir 0 < A < B <= 100."}
            )
        x = attrs.get("xyz_x_cv_threshold", getattr(self.instance, "xyz_x_cv_threshold", Decimal("0.35")))
        y = attrs.get("xyz_y_cv_threshold", getattr(self.instance, "xyz_y_cv_threshold", Decimal("0.75")))
        if x <= Decimal("0") or x >= y:
            raise serializers.ValidationError(
                {"xyz_x_cv_threshold": "Los umbrales XYZ deben cumplir 0 < X < Y."}
            )
        margin = attrs.get("default_target_margin_pct", getattr(self.instance, "default_target_margin_pct", Decimal("25.00")))
        if margin < Decimal("0") or margin >= Decimal("95"):
            raise serializers.ValidationError(
                {"default_target_margin_pct": "El margen bruto objetivo debe estar entre 0% y 94.99%."}
            )
        return attrs


class DemandPlanningSettingsSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True, default=None)
    store_name = serializers.CharField(source="store.name", read_only=True, default=None)

    class Meta:
        model = DemandPlanningSettings
        fields = [
            "id",
            "store",
            "store_code",
            "store_name",
            "default_horizon",
            "history_days",
            "safety_stock_pct",
            "default_lead_time_days",
            "forecast_method",
            "coverage_alert_days",
            "show_financial_projection",
            "show_purchase_recommendations",
            "updated_at",
        ]
        read_only_fields = ["id", "store", "store_code", "store_name", "updated_at"]

    def validate_history_days(self, value: int) -> int:
        if value < 7 or value > 365:
            raise serializers.ValidationError(
                "Los días de historial deben estar entre 7 y 365."
            )
        return value

    def validate_safety_stock_pct(self, value: Decimal) -> Decimal:
        if value < Decimal("0.00") or value > Decimal("200.00"):
            raise serializers.ValidationError(
                "El stock de seguridad debe estar entre 0% y 200%."
            )
        return value

    def validate_default_lead_time_days(self, value: int) -> int:
        if value < 0 or value > 180:
            raise serializers.ValidationError(
                "El plazo de entrega debe estar entre 0 y 180 días."
            )
        return value

    def validate_coverage_alert_days(self, value: int) -> int:
        if value < 1 or value > 180:
            raise serializers.ValidationError(
                "El umbral de cobertura para alertas debe estar entre 1 y 180 días."
            )
        return value
