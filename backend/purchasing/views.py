from datetime import date
from decimal import Decimal, InvalidOperation

from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStoreAdminOrSuperAdmin, resolve_authorized_store_ids
from audit.models import log_audit
from finance.pdf_utils import build_simple_pdf
from purchasing.models import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseReceipt,
    SupplierCostHistory,
    SupplierProduct,
)
from purchasing.services import (
    compare_suppliers_for_product,
    create_purchase_order,
    evaluate_suppliers,
    receive_purchase_order,
)
from stores.models import Store, SystemSettings
from suppliers.models import Supplier


class SupplierProductSerializer(serializers.ModelSerializer):
    supplier_code = serializers.CharField(source="supplier.code", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = SupplierProduct
        fields = [
            "id",
            "supplier",
            "supplier_code",
            "supplier_name",
            "product",
            "product_sku",
            "product_name",
            "unit_cost",
            "commercial_unit",
            "min_order_qty",
            "lead_time_days",
            "is_available",
            "is_preferred",
            "payment_terms",
            "notes",
            "price_updated_at",
        ]


class SupplierProductListCreateView(generics.ListCreateAPIView):
    serializer_class = SupplierProductSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]
    pagination_class = None

    def get_queryset(self):
        qs = SupplierProduct.objects.select_related("supplier", "product").all()
        pid = self.request.query_params.get("product_id")
        if pid:
            qs = qs.filter(product_id=pid)
        sid = self.request.query_params.get("supplier_id")
        if sid:
            qs = qs.filter(supplier_id=sid)
        return qs

    def perform_create(self, serializer):
        obj = serializer.save()
        SupplierCostHistory.objects.create(
            supplier=obj.supplier,
            product=obj.product,
            old_cost=Decimal("0.0000"),
            new_cost=obj.unit_cost,
            changed_by=self.request.user,
            reason="Registro inicial de proveedor-producto",
        )


class SupplierProductDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SupplierProductSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]
    queryset = SupplierProduct.objects.select_related("supplier", "product").all()

    def perform_update(self, serializer):
        prev = self.get_object()
        old_cost = prev.unit_cost
        updated = serializer.save(price_updated_at=timezone.localdate())
        if old_cost != updated.unit_cost:
            SupplierCostHistory.objects.create(
                supplier=updated.supplier,
                product=updated.product,
                old_cost=old_cost,
                new_cost=updated.unit_cost,
                changed_by=self.request.user,
                reason="Actualización de costo de proveedor",
            )


class SupplierComparisonView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request, product_id: int):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        return Response(compare_suppliers_for_product(product_id, store_ids))


class SupplierEvaluationView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        return Response({"suppliers": evaluate_suppliers(store_ids)})


class PurchaseOrderItemSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    quantity_pending = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = PurchaseOrderItem
        fields = [
            "id",
            "product",
            "product_sku",
            "product_name",
            "quantity_ordered",
            "quantity_received",
            "quantity_pending",
            "unit_cost",
            "line_total",
        ]


class PurchaseOrderSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    supplier_code = serializers.CharField(source="supplier.code", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    created_by_name = serializers.CharField(
        source="created_by.username", default="Sistema", read_only=True
    )
    items = PurchaseOrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = PurchaseOrder
        fields = [
            "id",
            "order_number",
            "store",
            "store_code",
            "store_name",
            "supplier",
            "supplier_code",
            "supplier_name",
            "status",
            "status_display",
            "order_date",
            "expected_delivery_date",
            "subtotal",
            "discount_amount",
            "total",
            "notes",
            "created_by_name",
            "confirmed_at",
            "received_at",
            "created_at",
            "items",
        ]


class PurchaseOrderListCreateView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        qs = (
            PurchaseOrder.objects.select_related("store", "supplier", "created_by")
            .prefetch_related("items__product")
            .filter(store_id__in=store_ids)
        )
        st = request.query_params.get("status")
        if st and st != "all":
            qs = qs.filter(status=st)
        sup_id = request.query_params.get("supplier_id")
        if sup_id and sup_id != "all":
            qs = qs.filter(supplier_id=sup_id)
        return Response(PurchaseOrderSerializer(qs[:200], many=True).data)

    def post(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        store = generics.get_object_or_404(Store, pk=store_ids[0])
        supplier = generics.get_object_or_404(
            Supplier, pk=request.data.get("supplier_id")
        )
        exp_raw = request.data.get("expected_delivery_date")
        exp_date = date.fromisoformat(exp_raw) if exp_raw else None
        try:
            discount = Decimal(str(request.data.get("discount_amount", "0.00")))
        except (InvalidOperation, ValueError):
            return Response({"detail": "Descuento inválido."}, status=status.HTTP_400_BAD_REQUEST)

        po = create_purchase_order(
            store=store,
            supplier=supplier,
            items_data=request.data.get("items") or [],
            user=request.user,
            expected_delivery_date=exp_date,
            discount_amount=discount,
            notes=str(request.data.get("notes", "")).strip(),
        )
        return Response(PurchaseOrderSerializer(po).data, status=status.HTTP_201_CREATED)


class PurchaseOrderFromDemandView(APIView):
    """Genera órdenes de compra en borrador agrupadas por proveedor desde el planificador."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request):
        raw_items = request.data.get("items") or []
        if not raw_items:
            return Response(
                {"detail": "Selecciona al menos un producto para generar órdenes."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        grouped: dict[tuple[int, int], list[dict]] = {}
        skipped_no_supplier = 0
        for row in raw_items:
            store_id = int(row["store_id"])
            resolve_authorized_store_ids(request.user, store_id)
            sup_id = row.get("supplier_id")
            if not sup_id:
                skipped_no_supplier += 1
                continue
            grouped.setdefault((store_id, int(sup_id)), []).append(row)

        created_orders = []
        for (sid, sup_id), lines in grouped.items():
            store = generics.get_object_or_404(Store, pk=sid)
            supplier = generics.get_object_or_404(Supplier, pk=sup_id)
            po = create_purchase_order(
                store=store,
                supplier=supplier,
                items_data=[
                    {
                        "product_id": ln["product_id"],
                        "quantity_ordered": ln["quantity"],
                        "unit_cost": ln.get("unit_cost"),
                    }
                    for ln in lines
                ],
                user=request.user,
                notes="Generada desde el Planificador de Inteligencia de Demanda",
            )
            created_orders.append(po)

        return Response(
            {
                "created_count": len(created_orders),
                "skipped_no_supplier": skipped_no_supplier,
                "orders": PurchaseOrderSerializer(created_orders, many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )


class PurchaseOrderDetailView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request, pk: int):
        po = generics.get_object_or_404(
            PurchaseOrder.objects.select_related("store", "supplier", "created_by").prefetch_related(
                "items__product"
            ),
            pk=pk,
        )
        resolve_authorized_store_ids(request.user, po.store_id)
        return Response(PurchaseOrderSerializer(po).data)

    def patch(self, request, pk: int):
        po = generics.get_object_or_404(PurchaseOrder, pk=pk)
        resolve_authorized_store_ids(request.user, po.store_id)
        if po.status != PurchaseOrder.Status.DRAFT:
            return Response(
                {"detail": "Solo se pueden editar órdenes en estado Borrador."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if "notes" in request.data:
            po.notes = str(request.data["notes"])
        if "expected_delivery_date" in request.data:
            raw = request.data["expected_delivery_date"]
            po.expected_delivery_date = date.fromisoformat(raw) if raw else None
        if "items" in request.data and isinstance(request.data["items"], list):
            po.items.all().delete()
            subtotal = Decimal("0.00")
            for row in request.data["items"]:
                qty = Decimal(str(row["quantity_ordered"]))
                uc = Decimal(str(row["unit_cost"]))
                lt = (qty * uc).quantize(Decimal("0.01"))
                subtotal += lt
                PurchaseOrderItem.objects.create(
                    order=po,
                    product_id=int(row["product_id"]),
                    quantity_ordered=qty,
                    unit_cost=uc,
                    line_total=lt,
                )
            po.subtotal = subtotal
            po.total = max(Decimal("0.00"), subtotal - po.discount_amount)
        po.save()
        return Response(PurchaseOrderSerializer(po).data)


class PurchaseOrderActionView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request, pk: int, action_name: str):
        po = generics.get_object_or_404(PurchaseOrder, pk=pk)
        resolve_authorized_store_ids(request.user, po.store_id)
        if action_name == "confirm":
            if po.status != PurchaseOrder.Status.DRAFT:
                return Response(
                    {"detail": "Solo borradores pueden confirmarse."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            po.status = PurchaseOrder.Status.CONFIRMED
            po.confirmed_at = timezone.now()
            po.save(update_fields=["status", "confirmed_at", "updated_at"])
        elif action_name == "send":
            if po.status not in (PurchaseOrder.Status.DRAFT, PurchaseOrder.Status.CONFIRMED):
                return Response(
                    {"detail": "La orden no puede marcarse como enviada desde su estado actual."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            po.status = PurchaseOrder.Status.SENT
            if not po.confirmed_at:
                po.confirmed_at = timezone.now()
            po.save(update_fields=["status", "confirmed_at", "updated_at"])
        elif action_name == "cancel":
            if po.status in (PurchaseOrder.Status.RECEIVED, PurchaseOrder.Status.PARTIALLY_RECEIVED):
                return Response(
                    {"detail": "No se puede cancelar una orden que ya tiene mercadería recibida."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            po.status = PurchaseOrder.Status.CANCELLED
            po.save(update_fields=["status", "updated_at"])
        else:
            return Response({"detail": "Acción no soportada."}, status=status.HTTP_400_BAD_REQUEST)

        log_audit(
            user=request.user,
            store=po.store,
            action="purchase_order",
            entity_type="PurchaseOrder",
            entity_id=str(po.id),
            description=f"Orden {po.order_number} cambió a estado {po.get_status_display()}.",
        )
        return Response(PurchaseOrderSerializer(po).data)


class PurchaseOrderReceiveView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request, pk: int):
        po = generics.get_object_or_404(PurchaseOrder, pk=pk)
        resolve_authorized_store_ids(request.user, po.store_id)
        idempotency_key = str(request.data.get("idempotency_key", "")).strip() or None
        receipt = receive_purchase_order(
            order=po,
            items_payload=request.data.get("items") or [],
            user=request.user,
            idempotency_key=idempotency_key,
            notes=str(request.data.get("notes", "")).strip(),
        )
        po.refresh_from_db()
        return Response(
            {
                "receipt_id": receipt.id,
                "is_partial": receipt.is_partial,
                "order": PurchaseOrderSerializer(po).data,
            },
            status=status.HTTP_201_CREATED,
        )


class PurchaseOrderPdfView(APIView):
    """Genera PDF profesional (no fiscal) de orden de compra para compartir con proveedor."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request, pk: int):
        po = generics.get_object_or_404(
            PurchaseOrder.objects.select_related("store", "supplier", "created_by").prefetch_related(
                "items__product"
            ),
            pk=pk,
        )
        resolve_authorized_store_ids(request.user, po.store_id)
        settings_obj = SystemSettings.get_solo()

        pdf = build_simple_pdf(
            brand_name=settings_obj.app_name,
            title=f"ORDEN DE COMPRA {po.order_number}",
            subtitle=f"Tienda destino: {po.store.code} - {po.store.name}",
            meta_lines=[
                f"Proveedor: {po.supplier.code} - {po.supplier.name} | Tel: {po.supplier.phone or 'N/D'}",
                f"Fecha emisión: {po.order_date.isoformat()} | Entrega estimada: {po.expected_delivery_date.isoformat() if po.expected_delivery_date else 'Por confirmar'}",
                f"Estado: {po.get_status_display()} | Responsable: {po.created_by.username if po.created_by else 'Sistema'}",
            ],
            kpis=[
                ("Subtotal", f"${po.subtotal}"),
                ("Descuento", f"${po.discount_amount}"),
                ("Total Orden (USD)", f"${po.total}"),
            ],
            table_headers=["SKU", "Producto", "Cant. pedida", "Recibida", "Costo u.", "Total línea"],
            table_rows=[
                [
                    it.product.sku,
                    it.product.name,
                    str(it.quantity_ordered),
                    str(it.quantity_received),
                    f"${it.unit_cost}",
                    f"${it.line_total}",
                ]
                for it in po.items.all()
            ],
            summary_lines=[
                f"Observaciones: {po.notes or 'Sin observaciones adicionales.'}",
                "Este documento es una orden de compra interna y no constituye factura ni comprobante fiscal SRI.",
            ],
            footer_note="Orden de compra comercial no fiscal - POS Manager",
        )
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{po.order_number}.pdf"'
        return resp
