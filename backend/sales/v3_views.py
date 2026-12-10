"""
Vistas V3.0 del módulo POS y Clientes:
- Clientes frecuentes (datos mínimos LOPDP) y programa de puntos.
- Promociones y descuentos con advertencia de pérdida.
- Ventas suspendidas (sin descontar inventario).
- Devoluciones parciales y totales con opción reingreso o merma.
- Comprobante PDF no fiscal.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import uuid

from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStoreAdminOrSuperAdmin, resolve_authorized_store_ids
from audit.models import log_audit
from cash_register.models import CashRegisterSession
from finance.pdf_utils import build_simple_pdf
from inventory.models import InventoryMovement, InventoryShrinkage, StoreStock
from sales.models import (
    Customer,
    CustomerPointsLog,
    Promotion,
    Sale,
    SaleItem,
    SaleReturn,
    SaleReturnItem,
    SuspendedSale,
)
from stores.models import Store, SystemSettings

ZERO = Decimal("0.00")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Clientes frecuentes y fidelización (LOPDP)
# ---------------------------------------------------------------------------


class CustomerSerializer(serializers.ModelSerializer):
    purchases_count = serializers.SerializerMethodField()
    total_spent = serializers.SerializerMethodField()
    average_ticket = serializers.SerializerMethodField()
    last_purchase_at = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            "id",
            "name",
            "phone",
            "email",
            "preferences_consent",
            "notes",
            "points_balance",
            "is_active",
            "created_at",
            "purchases_count",
            "total_spent",
            "average_ticket",
            "last_purchase_at",
        ]
        read_only_fields = ["points_balance", "created_at"]

    def _stats(self, obj):
        if not hasattr(obj, "_cached_stats"):
            agg = obj.sales.filter(status=Sale.Status.COMPLETED).aggregate(
                cnt=Count("id"),
                tot=Sum("total"),
                last=Max("sold_at"),
            )
            cnt = agg["cnt"] or 0
            tot = agg["tot"] or ZERO
            avg = _q2(tot / Decimal(cnt)) if cnt > 0 else ZERO
            obj._cached_stats = (cnt, _q2(tot), avg, agg["last"])
        return obj._cached_stats

    def get_purchases_count(self, obj):
        return self._stats(obj)[0]

    def get_total_spent(self, obj):
        return str(self._stats(obj)[1])

    def get_average_ticket(self, obj):
        return str(self._stats(obj)[2])

    def get_last_purchase_at(self, obj):
        last = self._stats(obj)[3]
        return last.isoformat() if last else None


class CustomerListCreateView(generics.ListCreateAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        qs = Customer.objects.filter(is_active=True)
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(phone__icontains=search))
        return qs[:200]


class CustomerDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]
    queryset = Customer.objects.all()


class CustomerPointsHistoryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk: int):
        customer = generics.get_object_or_404(Customer, pk=pk)
        logs = customer.points_logs.all()[:50]
        return Response(
            {
                "customer_id": customer.id,
                "points_balance": str(customer.points_balance),
                "logs": [
                    {
                        "id": l.id,
                        "event_type": l.event_type,
                        "event_type_display": l.get_event_type_display(),
                        "points": str(l.points),
                        "description": l.description,
                        "created_at": l.created_at.isoformat(),
                    }
                    for l in logs
                ],
            }
        )


# ---------------------------------------------------------------------------
# Promociones y descuentos
# ---------------------------------------------------------------------------


class PromotionSerializer(serializers.ModelSerializer):
    promo_type_display = serializers.CharField(
        source="get_promo_type_display", read_only=True
    )
    product_name = serializers.CharField(source="product.name", default=None, read_only=True)
    loss_warning = serializers.SerializerMethodField()

    class Meta:
        model = Promotion
        fields = [
            "id",
            "name",
            "promo_type",
            "promo_type_display",
            "store",
            "product",
            "product_name",
            "min_quantity",
            "discount_value",
            "start_date",
            "end_date",
            "stackable",
            "is_active",
            "loss_warning",
            "created_at",
        ]

    def get_loss_warning(self, obj):
        if not obj.product or obj.product.cost_price <= ZERO:
            return None
        sale_p = obj.product.sale_price
        if obj.promo_type == Promotion.PromoType.PERCENT:
            net_p = sale_p * (Decimal("1") - obj.discount_value / Decimal("100"))
        else:
            net_p = sale_p - obj.discount_value
        if net_p < obj.product.cost_price:
            return f"Advertencia: esta promoción dejaría el precio (${_q2(net_p)}) por debajo del costo (${_q2(obj.product.cost_price)})."
        return None


class PromotionListCreateView(generics.ListCreateAPIView):
    serializer_class = PromotionSerializer
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsStoreAdminOrSuperAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = Promotion.objects.select_related("product", "store").all()
        if self.request.query_params.get("active_only") == "true":
            today = timezone.localdate()
            qs = qs.filter(is_active=True).filter(
                Q(start_date__isnull=True) | Q(start_date__lte=today)
            ).filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        return qs


class PromotionDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PromotionSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]
    queryset = Promotion.objects.all()


# ---------------------------------------------------------------------------
# Ventas suspendidas (sin descontar inventario)
# ---------------------------------------------------------------------------


class SuspendedSaleSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True)
    cashier_name = serializers.CharField(source="cashier.username", read_only=True)
    customer_name = serializers.CharField(source="customer.name", default=None, read_only=True)

    class Meta:
        model = SuspendedSale
        fields = [
            "id",
            "store",
            "store_code",
            "cashier",
            "cashier_name",
            "customer",
            "customer_name",
            "label",
            "items_json",
            "discount_amount",
            "notes",
            "created_at",
        ]
        read_only_fields = ["cashier", "created_at"]


class SuspendedSaleListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        qs = SuspendedSale.objects.select_related("store", "cashier", "customer").filter(
            store_id__in=store_ids, is_active=True
        )
        if request.user.is_cashier:
            qs = qs.filter(cashier=request.user)
        return Response(SuspendedSaleSerializer(qs[:50], many=True).data)

    def post(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        store = generics.get_object_or_404(Store, pk=store_ids[0])
        items_json = request.data.get("items") or []
        if not isinstance(items_json, list) or not items_json:
            return Response(
                {"detail": "El carrito a suspender está vacío."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj = SuspendedSale.objects.create(
            store=store,
            cashier=request.user,
            customer_id=request.data.get("customer_id") or None,
            label=str(request.data.get("label", "")).strip() or f"Carrito {timezone.localtime().strftime('%H:%M')}",
            items_json=items_json,
            discount_amount=_q2(Decimal(str(request.data.get("discount_amount", "0.00")))),
            notes=str(request.data.get("notes", "")).strip(),
        )
        return Response(SuspendedSaleSerializer(obj).data, status=status.HTTP_201_CREATED)


class SuspendedSaleDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk: int):
        obj = generics.get_object_or_404(SuspendedSale, pk=pk, is_active=True)
        resolve_authorized_store_ids(request.user, obj.store_id)
        obj.is_active = False
        obj.save(update_fields=["is_active"])
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Devoluciones parciales y totales (sin eliminar la venta original)
# ---------------------------------------------------------------------------


class SaleReturnSerializer(serializers.ModelSerializer):
    ticket_number = serializers.CharField(source="sale.ticket_number", read_only=True)
    store_code = serializers.CharField(source="store.code", read_only=True)
    refund_method_display = serializers.CharField(source="get_refund_method_display", read_only=True)
    processed_by_name = serializers.CharField(source="processed_by.username", default="Sistema", read_only=True)
    items = serializers.SerializerMethodField()

    class Meta:
        model = SaleReturn
        fields = [
            "id",
            "return_number",
            "sale",
            "ticket_number",
            "store",
            "store_code",
            "reason",
            "refund_method",
            "refund_method_display",
            "total_refund",
            "processed_by_name",
            "created_at",
            "items",
        ]

    def get_items(self, obj):
        return [
            {
                "id": it.id,
                "product_sku": it.product.sku,
                "product_name": it.product.name,
                "quantity": str(it.quantity),
                "line_total": str(it.line_total),
                "restock_action": it.restock_action,
                "restock_action_display": it.get_restock_action_display(),
            }
            for it in obj.items.select_related("product").all()
        ]


class SaleReturnListCreateView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        qs = (
            SaleReturn.objects.select_related("sale", "store", "processed_by")
            .prefetch_related("items__product")
            .filter(store_id__in=store_ids)[:100]
        )
        return Response(SaleReturnSerializer(qs, many=True).data)

    def post(self, request):
        sale_id = request.data.get("sale_id")
        reason = str(request.data.get("reason", "")).strip()
        refund_method = request.data.get("refund_method", SaleReturn.RefundMethod.CASH)
        items_payload = request.data.get("items") or []

        if not sale_id or not reason or not items_payload:
            return Response(
                {"detail": "Venta, motivo y productos a devolver son obligatorios."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if refund_method not in dict(SaleReturn.RefundMethod.choices):
            return Response({"detail": "Método de devolución inválido."}, status=status.HTTP_400_BAD_REQUEST)

        today = timezone.localdate()
        with transaction.atomic():
            sale = generics.get_object_or_404(
                Sale.objects.select_for_update().prefetch_related("items__product"),
                pk=sale_id,
            )
            resolve_authorized_store_ids(request.user, sale.store_id)
            if sale.source != Sale.Source.POS:
                return Response(
                    {"detail": "No se pueden procesar devoluciones parciales sobre registros históricos del Excel."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if sale.status == Sale.Status.VOIDED:
                return Response({"detail": "Esta venta ya fue anulada."}, status=status.HTTP_400_BAD_REQUEST)

            sale_items_map = {it.id: it for it in sale.items.all()}
            open_cash = CashRegisterSession.objects.filter(
                store=sale.store, status=CashRegisterSession.Status.OPEN
            ).first()

            total_refund = ZERO
            prepared = []
            for row in items_payload:
                si_id = int(row["sale_item_id"])
                si = sale_items_map.get(si_id)
                if not si:
                    return Response({"detail": f"Línea de venta #{si_id} no encontrada."}, status=status.HTTP_400_BAD_REQUEST)
                qty = _q2(Decimal(str(row.get("quantity", "0"))))
                if qty <= ZERO:
                    continue
                already_returned = (
                    SaleReturnItem.objects.filter(sale_item=si).aggregate(t=Sum("quantity"))["t"]
                    or ZERO
                )
                max_allowed = _q2(si.quantity - already_returned)
                if qty > max_allowed:
                    return Response(
                        {
                            "detail": f"No puedes devolver {qty} de {si.product.name}; máximo disponible para devolver: {max_allowed}."
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                restock_action = row.get("restock_action", SaleReturnItem.RestockAction.RESTOCK)
                if restock_action not in dict(SaleReturnItem.RestockAction.choices):
                    restock_action = SaleReturnItem.RestockAction.RESTOCK
                line_total = _q2(qty * si.unit_price)
                total_refund += line_total
                prepared.append((si, qty, line_total, restock_action))

            if not prepared:
                return Response({"detail": "Debes indicar al menos una cantidad > 0."}, status=status.HTTP_400_BAD_REQUEST)

            ret_num = f"DEV-{sale.store.code}-{today.strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
            sale_return = SaleReturn.objects.create(
                return_number=ret_num,
                sale=sale,
                store=sale.store,
                cash_session=open_cash,
                reason=reason,
                refund_method=refund_method,
                total_refund=_q2(total_refund),
                processed_by=request.user,
            )

            for si, qty, line_total, restock_action in prepared:
                SaleReturnItem.objects.create(
                    sale_return=sale_return,
                    sale_item=si,
                    product=si.product,
                    quantity=qty,
                    unit_price=si.unit_price,
                    line_total=line_total,
                    restock_action=restock_action,
                )
                if restock_action == SaleReturnItem.RestockAction.RESTOCK:
                    stock, _ = StoreStock.objects.select_for_update().get_or_create(
                        store=sale.store, product=si.product, defaults={"quantity": ZERO}
                    )
                    stock.quantity = _q2(stock.quantity + qty)
                    stock.save(update_fields=["quantity", "updated_at"])
                    InventoryMovement.objects.create(
                        store=sale.store,
                        product=si.product,
                        movement_type=InventoryMovement.MovementType.RETURN_IN,
                        quantity=qty,
                        unit_amount=si.unit_price,
                        total_amount=line_total,
                        source=InventoryMovement.Source.POS,
                        movement_date=today,
                        user=request.user,
                        reason=f"Devolución {ret_num}: {reason}",
                        reference_code=ret_num,
                        sale=sale,
                    )
                else:
                    # Producto devuelto dañado -> registrar merma sin reingresar a stock vendible
                    InventoryShrinkage.objects.create(
                        store=sale.store,
                        product=si.product,
                        cause=InventoryShrinkage.Cause.DAMAGE,
                        quantity=qty,
                        unit_cost=si.unit_cost,
                        total_cost=_q2(qty * si.unit_cost),
                        occurred_date=today,
                        user=request.user,
                        notes=f"Devolución no reingresable {ret_num} ({sale.ticket_number}): {reason}",
                    )

            # Si se devolvió el 100% de todas las líneas, marcar venta como Devuelta (sin eliminarla)
            all_returned = True
            for si in sale.items.all():
                ret_sum = (
                    SaleReturnItem.objects.filter(sale_item=si).aggregate(t=Sum("quantity"))["t"]
                    or ZERO
                )
                if ret_sum < si.quantity:
                    all_returned = False
                    break
            if all_returned:
                sale.status = Sale.Status.RETURNED
                sale.save(update_fields=["status"])

            log_audit(
                user=request.user,
                store=sale.store,
                action="sale_return",
                entity_type="SaleReturn",
                entity_id=str(sale_return.id),
                description=f"Devolución {ret_num} sobre {sale.ticket_number} (${sale_return.total_refund}). Motivo: {reason}",
            )
        return Response(SaleReturnSerializer(sale_return).data, status=status.HTTP_201_CREATED)


class SaleReceiptPdfView(APIView):
    """Genera comprobante PDF no fiscal de una venta."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk: int):
        sale = generics.get_object_or_404(
            Sale.objects.select_related("store", "cashier", "customer").prefetch_related(
                "items__product", "payments"
            ),
            pk=pk,
        )
        resolve_authorized_store_ids(request.user, sale.store_id)
        settings_obj = SystemSettings.get_solo()

        pay_lines = [
            f"{p.get_method_display()}: ${p.amount}" for p in sale.payments.all()
        ]
        pay_str = " | ".join(pay_lines) if pay_lines else f"{sale.get_payment_method_display()}: ${sale.total}"

        pdf = build_simple_pdf(
            brand_name=settings_obj.app_name,
            title=f"COMPROBANTE INTERNO {sale.ticket_number}",
            subtitle=f"{sale.store.code} - {sale.store.name}",
            meta_lines=[
                f"Fecha: {timezone.localtime(sale.sold_at).strftime('%Y-%m-%d %H:%M')} (America/Guayaquil)",
                f"Cajero: {sale.cashier.username if sale.cashier else 'Histórico'}"
                + (f" | Cliente: {sale.customer.name}" if sale.customer else ""),
                f"Pago: {pay_str}",
            ],
            kpis=[
                ("Subtotal", f"${sale.subtotal}"),
                ("Descuento", f"${sale.discount_amount}"),
                ("Total Pagado", f"${sale.total}"),
            ],
            table_headers=["SKU", "Producto", "Cant.", "Precio u.", "Total"],
            table_rows=[
                [it.product.sku, it.product.name, str(it.quantity), f"${it.unit_price}", f"${it.line_total}"]
                for it in sale.items.all()
            ],
            summary_lines=[
                (
                    f"Efectivo recibido: ${sale.amount_received} | Cambio: ${sale.change_given}"
                    if sale.amount_received is not None
                    else f"Método registrado: {sale.get_payment_method_display()}"
                ),
                settings_obj.receipt_footer_note,
            ],
            footer_note=settings_obj.receipt_footer_note,
        )
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{sale.ticket_number}.pdf"'
        return resp
