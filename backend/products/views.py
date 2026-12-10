from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStoreAdminOrSuperAdmin, resolve_authorized_store_ids
from audit.models import log_audit
from inventory.models import InventoryMovement, StoreStock
from products.models import Category, PriceHistory, Product, StoreProductPrice
from products.serializers import (
    CategorySerializer,
    PriceHistorySerializer,
    ProductAdminSerializer,
    ProductCashierSerializer,
)
from sales.models import SaleItem


class CategoryListCreateView(generics.ListCreateAPIView):
    serializer_class = CategorySerializer
    queryset = Category.objects.all()
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsStoreAdminOrSuperAdmin()]
        return [IsAuthenticated()]


class ProductListCreateView(generics.ListCreateAPIView):
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsStoreAdminOrSuperAdmin()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.request.user.is_cashier:
            return ProductCashierSerializer
        return ProductAdminSerializer

    def get_queryset(self):
        qs = Product.objects.select_related("category", "supplier").all()
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(sku__icontains=search)
                | Q(barcode__icontains=search)
            )
        cat = self.request.query_params.get("category")
        if cat:
            qs = qs.filter(category_id=cat)
        active = self.request.query_params.get("active")
        if active == "true":
            qs = qs.filter(is_active=True)
        elif active == "false":
            qs = qs.filter(is_active=False)
        return qs

    def perform_create(self, serializer):
        with transaction.atomic():
            product = serializer.save()
            PriceHistory.objects.create(
                product=product,
                old_cost=Decimal("0.0000"),
                new_cost=product.cost_price,
                old_price=Decimal("0.0000"),
                new_price=product.sale_price,
                changed_by=self.request.user,
                reason="Creación inicial de producto",
            )
            store_id = self.request.data.get("store_id")
            if store_id and str(store_id) != "all":
                store_ids = resolve_authorized_store_ids(self.request.user, store_id)
                target_store_id = store_ids[0]
                try:
                    init_qty = Decimal(str(self.request.data.get("initial_stock") or "0"))
                except (InvalidOperation, ValueError):
                    init_qty = Decimal("0.00")
                raw_min = self.request.data.get("min_stock")
                try:
                    min_qty = (
                        Decimal(str(raw_min))
                        if raw_min not in (None, "")
                        else None
                    )
                except (InvalidOperation, ValueError):
                    min_qty = None

                if init_qty > 0 or min_qty is not None:
                    StoreStock.objects.update_or_create(
                        store_id=target_store_id,
                        product=product,
                        defaults={
                            "initial_stock": max(Decimal("0.00"), init_qty),
                            "initial_count_date": timezone.localdate(),
                            "quantity": max(Decimal("0.00"), init_qty),
                            "min_stock": min_qty,
                        },
                    )
                    if init_qty > 0:
                        total_val = (init_qty * product.cost_price).quantize(
                            Decimal("0.01"), rounding=ROUND_HALF_UP
                        )
                        InventoryMovement.objects.create(
                            store_id=target_store_id,
                            product=product,
                            movement_type=InventoryMovement.MovementType.ADJUSTMENT_IN,
                            quantity=init_qty,
                            unit_amount=product.cost_price,
                            total_amount=total_val,
                            source=InventoryMovement.Source.MANUAL,
                            movement_date=timezone.localdate(),
                            user=self.request.user,
                            reason="Stock inicial al crear producto",
                        )


class ProductDetailView(generics.RetrieveUpdateAPIView):
    queryset = Product.objects.select_related("category", "supplier").all()

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH"):
            return [IsStoreAdminOrSuperAdmin()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.request.user.is_cashier:
            return ProductCashierSerializer
        return ProductAdminSerializer

    def perform_update(self, serializer):
        instance = self.get_object()
        old_cost = instance.cost_price
        old_price = instance.sale_price
        reason = str(self.request.data.get("reason") or "Actualización de producto")[:255]
        updated = serializer.save()

        if old_cost != updated.cost_price or old_price != updated.sale_price:
            PriceHistory.objects.create(
                product=updated,
                old_cost=old_cost,
                new_cost=updated.cost_price,
                old_price=old_price,
                new_price=updated.sale_price,
                changed_by=self.request.user,
                reason=reason,
            )
            if old_price != updated.sale_price:
                log_audit(
                    user=self.request.user,
                    action="price_change",
                    entity_type="Product",
                    entity_id=str(updated.id),
                    description=f"Cambio de precio en {updated.sku}: {old_price} -> {updated.sale_price}",
                    previous_data={"sale_price": str(old_price)},
                    new_data={"sale_price": str(updated.sale_price)},
                )
            if old_cost != updated.cost_price:
                log_audit(
                    user=self.request.user,
                    action="cost_change",
                    entity_type="Product",
                    entity_id=str(updated.id),
                    description=f"Cambio de costo en {updated.sku}: {old_cost} -> {updated.cost_price}",
                    previous_data={"cost_price": str(old_cost)},
                    new_data={"cost_price": str(updated.cost_price)},
                )


class ProductPriceHistoryView(generics.ListAPIView):
    serializer_class = PriceHistorySerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]
    pagination_class = None

    def get_queryset(self):
        return PriceHistory.objects.select_related("changed_by", "store").filter(
            product_id=self.kwargs["pk"]
        )


class ProductStorePriceView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def put(self, request, pk):
        product = generics.get_object_or_404(Product, pk=pk)
        store_id = request.data.get("store_id")
        store_ids = resolve_authorized_store_ids(request.user, store_id)
        target_store_id = store_ids[0]
        new_price = Decimal(str(request.data.get("sale_price", "0")))
        if new_price <= 0:
            return Response(
                {"detail": "El precio de venta debe ser mayor a 0."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        override, _ = StoreProductPrice.objects.update_or_create(
            store_id=target_store_id,
            product=product,
            defaults={"sale_price": new_price},
        )
        log_audit(
            user=request.user,
            store=override.store,
            action="price_change",
            entity_type="StoreProductPrice",
            entity_id=str(override.id),
            description=f"Precio específico en tienda #{target_store_id} para {product.sku}: ${new_price}",
            new_data={"sale_price": str(new_price)},
        )
        return Response({"store_id": target_store_id, "product_id": product.id, "sale_price": str(new_price)})


class PosCatalogView(APIView):
    """Catálogo rápido para el POS: incluye stock de tienda, precio efectivo y sin costos/márgenes."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        store_id_param = request.query_params.get("store_id")
        if not store_id_param:
            return Response(
                {"detail": "Debes indicar store_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        store_ids = resolve_authorized_store_ids(request.user, store_id_param)
        store_id = store_ids[0]

        products = (
            Product.objects.select_related("category")
            .prefetch_related("store_prices")
            .filter(is_active=True)
        )
        search = request.query_params.get("search", "").strip()
        if search:
            products = products.filter(
                Q(name__icontains=search)
                | Q(sku__icontains=search)
                | Q(barcode__icontains=search)
            )
        cat = request.query_params.get("category")
        if cat:
            products = products.filter(category_id=cat)

        stock_map = {
            s.product_id: s
            for s in StoreStock.objects.filter(store_id=store_id)
        }
        freq_qs = (
            SaleItem.objects.filter(sale__store_id=store_id, sale__status="completed")
            .values("product_id")
            .annotate(total_qty=Sum("quantity"))
        )
        freq_map = {row["product_id"]: row["total_qty"] for row in freq_qs}

        result = []
        for p in products:
            st = stock_map.get(p.id)
            qty = st.quantity if st else Decimal("0.00")
            min_qty = st.min_stock if st else None
            effective_price = p.get_effective_sale_price(store_id)
            result.append(
                {
                    "id": p.id,
                    "sku": p.sku,
                    "barcode": p.barcode,
                    "name": p.name,
                    "category_id": p.category_id,
                    "category_name": p.category.name,
                    "unit": p.unit,
                    "sale_price": str(effective_price.quantize(Decimal("0.01"))),
                    "stock": str(qty),
                    "min_stock": str(min_qty) if min_qty is not None else None,
                    "is_out_of_stock": qty <= 0,
                    "is_favorite": p.is_favorite,
                    "sales_volume": str(freq_map.get(p.id, Decimal("0.00"))),
                    "image_url": p.image_url,
                }
            )
        return Response(result)


class MarginOptimizationView(APIView):
    """Detección de productos bajo costo, bajo objetivo y precios sugeridos."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        from analytics.product_intelligence import compute_margin_optimization

        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        return Response(compute_margin_optimization(store_ids))


class ApplySimulatedPriceView(APIView):
    """Aplica un nuevo precio/costo tras confirmación explícita del administrador y registra historial."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request, pk):
        product = generics.get_object_or_404(Product, pk=pk)
        if not request.data.get("confirm"):
            return Response(
                {"detail": "Se requiere confirmación explícita (confirm=true) para aplicar cambios de precio."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reason = str(request.data.get("reason", "")).strip() or "Ajuste desde simulador de precios"
        try:
            new_price = Decimal(str(request.data.get("sale_price", product.sale_price)))
            new_cost = Decimal(str(request.data.get("cost_price", product.cost_price)))
        except (InvalidOperation, ValueError):
            return Response(
                {"detail": "Precio o costo inválido."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if new_price <= 0 or new_cost < 0:
            return Response(
                {"detail": "El precio de venta debe ser > 0 y el costo >= 0."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            old_cost = product.cost_price
            old_price = product.sale_price
            product.sale_price = new_price.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            product.cost_price = new_cost.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            product.save(update_fields=["sale_price", "cost_price", "updated_at"])

            PriceHistory.objects.create(
                product=product,
                old_cost=old_cost,
                new_cost=product.cost_price,
                old_price=old_price,
                new_price=product.sale_price,
                changed_by=request.user,
                reason=reason[:255],
            )
            log_audit(
                user=request.user,
                action="price_change",
                entity_type="Product",
                entity_id=str(product.id),
                description=f"Precio aplicado desde simulador en {product.sku}: ${old_price} -> ${product.sale_price} (costo ${old_cost} -> ${product.cost_price}). {reason}",
                previous_data={"sale_price": str(old_price), "cost_price": str(old_cost)},
                new_data={"sale_price": str(product.sale_price), "cost_price": str(product.cost_price)},
            )
        return Response(ProductAdminSerializer(product).data)
