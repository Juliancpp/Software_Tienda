from rest_framework import serializers
from products.models import Category, PriceHistory, Product, StoreProductPrice


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "target_gross_margin_pct"]
        read_only_fields = ["slug"]


class ProductCashierSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "sku",
            "barcode",
            "name",
            "description",
            "category",
            "category_name",
            "unit",
            "replenishment_unit",
            "allow_fractional_purchase",
            "units_per_box",
            "sale_price",
            "is_perishable",
            "track_lots",
            "is_favorite",
            "image_url",
            "is_active",
        ]


class ProductAdminSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", default="", read_only=True)
    unit_gross_profit = serializers.DecimalField(
        max_digits=12, decimal_places=4, read_only=True
    )
    gross_margin_pct = serializers.DecimalField(
        max_digits=7, decimal_places=2, read_only=True
    )
    markup_pct = serializers.DecimalField(
        max_digits=7, decimal_places=2, read_only=True
    )

    class Meta:
        model = Product
        fields = [
            "id",
            "sku",
            "barcode",
            "name",
            "description",
            "category",
            "category_name",
            "unit",
            "replenishment_unit",
            "allow_fractional_purchase",
            "units_per_box",
            "supplier",
            "supplier_name",
            "cost_price",
            "sale_price",
            "unit_gross_profit",
            "gross_margin_pct",
            "markup_pct",
            "is_perishable",
            "track_lots",
            "target_gross_margin_pct",
            "is_favorite",
            "image_url",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class PriceHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(
        source="changed_by.username", default="Sistema", read_only=True
    )
    store_code = serializers.CharField(
        source="store.code", default="Global", read_only=True
    )

    class Meta:
        model = PriceHistory
        fields = [
            "id",
            "store_code",
            "old_cost",
            "new_cost",
            "old_price",
            "new_price",
            "changed_by_name",
            "reason",
            "created_at",
        ]


class StoreProductPriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreProductPrice
        fields = ["id", "store", "product", "sale_price", "updated_at"]
        read_only_fields = ["updated_at"]
