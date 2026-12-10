from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
import uuid

import openpyxl
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStoreAdminOrSuperAdmin, resolve_authorized_store_ids
from audit.models import log_audit
from cash_register.models import CashRegisterSession
from inventory.advanced_views import deduct_lots_fefo
from inventory.models import InventoryMovement, StoreStock
from products.models import Product
from sales.models import (
    Customer,
    CustomerPointsLog,
    Sale,
    SaleItem,
    SalePayment,
)
from stores.models import Store, SystemSettings


class SaleItemSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = SaleItem
        fields = [
            "id",
            "product",
            "product_sku",
            "product_name",
            "quantity",
            "unit_price",
            "line_total",
        ]


class SalePaymentSerializer(serializers.ModelSerializer):
    method_display = serializers.CharField(source="get_method_display", read_only=True)

    class Meta:
        model = SalePayment
        fields = ["id", "method", "method_display", "amount"]


class SaleSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    cashier_name = serializers.CharField(
        source="cashier.username", default="Histórico", read_only=True
    )
    customer_name = serializers.CharField(
        source="customer.name", default=None, read_only=True
    )
    payment_method_display = serializers.CharField(
        source="get_payment_method_display", read_only=True
    )
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    source_display = serializers.CharField(source="get_source_display", read_only=True)
    items = SaleItemSerializer(many=True, read_only=True)
    payments = SalePaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Sale
        fields = [
            "id",
            "ticket_number",
            "store",
            "store_code",
            "store_name",
            "cash_session",
            "cashier",
            "cashier_name",
            "customer",
            "customer_name",
            "points_earned",
            "points_redeemed",
            "source",
            "source_display",
            "status",
            "status_display",
            "payment_method",
            "payment_method_display",
            "subtotal",
            "discount_amount",
            "total",
            "amount_received",
            "change_given",
            "void_reason",
            "sold_at",
            "items",
            "payments",
        ]


class CreatePosSaleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        idempotency_key = str(request.data.get("idempotency_key", "")).strip() or None
        if idempotency_key:
            existing = (
                Sale.objects.prefetch_related("items__product")
                .filter(idempotency_key=idempotency_key)
                .first()
            )
            if existing:
                return Response(SaleSerializer(existing).data, status=status.HTTP_200_OK)

        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        store = generics.get_object_or_404(Store, pk=store_ids[0], is_active=True)

        payment_method = request.data.get("payment_method")
        if payment_method not in (
            Sale.PaymentMethod.CASH,
            Sale.PaymentMethod.CARD,
            Sale.PaymentMethod.TRANSFER,
            Sale.PaymentMethod.MIXED,
        ):
            return Response(
                {"detail": "Método de pago inválido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        items_payload = request.data.get("items") or []
        if not isinstance(items_payload, list) or len(items_payload) == 0:
            return Response(
                {"detail": "El carrito está vacío."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            discount_amount = Decimal(str(request.data.get("discount_amount", "0.00")))
        except (InvalidOperation, ValueError):
            return Response(
                {"detail": "Descuento inválido."}, status=status.HTTP_400_BAD_REQUEST
            )
        if discount_amount < 0:
            return Response(
                {"detail": "El descuento no puede ser negativo."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        settings_obj = SystemSettings.get_solo()

        with transaction.atomic():
            cash_session = (
                CashRegisterSession.objects.select_for_update()
                .filter(store=store, status=CashRegisterSession.Status.OPEN)
                .first()
            )
            if not cash_session:
                return Response(
                    {"detail": "No hay una sesión de caja abierta en esta tienda."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Re-check idempotency inside lock
            if idempotency_key:
                existing = Sale.objects.filter(idempotency_key=idempotency_key).first()
                if existing:
                    return Response(SaleSerializer(existing).data, status=status.HTTP_200_OK)

            try:
                product_ids = [int(item["product_id"]) for item in items_payload]
            except (TypeError, ValueError, KeyError):
                return Response(
                    {"detail": "Formato de productos inválido en el carrito."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            products_map = {
                p.id: p
                for p in Product.objects.prefetch_related("store_prices").filter(
                    id__in=product_ids, is_active=True
                )
            }
            stocks_map = {
                s.product_id: s
                for s in StoreStock.objects.select_for_update().filter(
                    store=store, product_id__in=product_ids
                )
            }
            remaining_stock = {
                pid: (stocks_map[pid].quantity if pid in stocks_map else Decimal("0.00"))
                for pid in product_ids
            }

            subtotal = Decimal("0.00")
            prepared_items = []

            for entry in items_payload:
                pid = int(entry["product_id"])
                product = products_map.get(pid)
                if not product:
                    return Response(
                        {"detail": f"Producto #{pid} no disponible o inactivo."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                try:
                    qty = Decimal(str(entry["quantity"]))
                except (InvalidOperation, ValueError, KeyError):
                    return Response(
                        {"detail": "Cantidad inválida en el carrito."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if qty <= 0:
                    return Response(
                        {"detail": "La cantidad debe ser mayor a 0."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                stock = stocks_map.get(pid)
                current_qty = remaining_stock[pid]
                if not settings_obj.allow_negative_stock and current_qty < qty:
                    return Response(
                        {
                            "detail": f"Stock insuficiente para {product.name} (disponible: {current_qty})."
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                remaining_stock[pid] = current_qty - qty

                unit_price = product.get_effective_sale_price(store.id)
                line_total = (unit_price * qty).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                subtotal += line_total
                prepared_items.append((product, stock, qty, unit_price, line_total))

            if discount_amount > subtotal:
                return Response(
                    {"detail": "El descuento no puede superar el subtotal."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if request.user.is_cashier and subtotal > 0:
                max_disc = (
                    subtotal * settings_obj.max_cashier_discount_pct / Decimal("100")
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if discount_amount > max_disc:
                    return Response(
                        {
                            "detail": f"Descuento excede el máximo autorizado para cajero ({settings_obj.max_cashier_discount_pct}%)."
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

            # Cliente opcional y canje de puntos (si fidelización está activa)
            customer = None
            customer_id = request.data.get("customer_id")
            if customer_id:
                customer = Customer.objects.select_for_update().filter(
                    pk=customer_id, is_active=True
                ).first()
                if not customer:
                    return Response(
                        {"detail": "Cliente no encontrado o inactivo."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            points_redeemed = Decimal("0.00")
            points_discount = Decimal("0.00")
            raw_redeem = request.data.get("redeem_points")
            if customer and settings_obj.loyalty_enabled and raw_redeem not in (None, "", 0, "0"):
                try:
                    points_redeemed = Decimal(str(raw_redeem)).quantize(Decimal("0.01"))
                except (InvalidOperation, ValueError):
                    return Response({"detail": "Puntos a canjear inválidos."}, status=status.HTTP_400_BAD_REQUEST)
                if points_redeemed < 0 or points_redeemed > customer.points_balance:
                    return Response(
                        {"detail": f"Puntos insuficientes (saldo: {customer.points_balance})."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                points_discount = (
                    points_redeemed * settings_obj.loyalty_point_value_usd
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            effective_discount = min(subtotal, (discount_amount + points_discount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            total = max(
                Decimal("0.00"),
                (subtotal - effective_discount).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                ),
            )

            amount_received = None
            change_given = None
            mixed_payments_clean: list[tuple[str, Decimal]] = []

            if payment_method == Sale.PaymentMethod.MIXED:
                raw_payments = request.data.get("payments") or []
                if not isinstance(raw_payments, list) or len(raw_payments) < 1:
                    return Response(
                        {"detail": "Debes indicar el desglose de pagos para pago mixto."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                paid_sum = Decimal("0.00")
                for rp in raw_payments:
                    m = rp.get("method")
                    if m not in (
                        SalePayment.Method.CASH,
                        SalePayment.Method.CARD,
                        SalePayment.Method.TRANSFER,
                    ):
                        return Response({"detail": "Método inválido en pago mixto."}, status=status.HTTP_400_BAD_REQUEST)
                    try:
                        amt = Decimal(str(rp.get("amount", "0"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    except (InvalidOperation, ValueError):
                        return Response({"detail": "Monto inválido en pago mixto."}, status=status.HTTP_400_BAD_REQUEST)
                    if amt <= 0:
                        continue
                    mixed_payments_clean.append((m, amt))
                    paid_sum += amt
                if paid_sum != total:
                    return Response(
                        {"detail": f"La suma del pago mixto (${paid_sum}) debe coincidir exactamente con el total (${total})."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            elif payment_method == Sale.PaymentMethod.CASH:
                try:
                    amount_received = Decimal(str(request.data.get("amount_received", "")))
                except (InvalidOperation, ValueError):
                    return Response(
                        {"detail": "Ingresa el monto recibido en efectivo."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if amount_received < total:
                    return Response(
                        {"detail": "El efectivo recibido es menor al total a pagar."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                change_given = (amount_received - total).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

            points_earned = Decimal("0.00")
            if customer and settings_obj.loyalty_enabled and total > 0:
                points_earned = (
                    total * settings_obj.loyalty_points_per_usd
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            now = timezone.now()
            ticket_number = f"POS-{store.code}-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
            sale = Sale.objects.create(
                ticket_number=ticket_number,
                idempotency_key=idempotency_key,
                store=store,
                cash_session=cash_session,
                cashier=request.user,
                customer=customer,
                points_earned=points_earned,
                points_redeemed=points_redeemed,
                source=Sale.Source.POS,
                status=Sale.Status.COMPLETED,
                payment_method=payment_method,
                subtotal=subtotal,
                discount_amount=effective_discount,
                total=total,
                amount_received=amount_received,
                change_given=change_given,
                sold_at=now,
            )

            if payment_method == Sale.PaymentMethod.MIXED:
                for m, amt in mixed_payments_clean:
                    SalePayment.objects.create(sale=sale, method=m, amount=amt)
            else:
                SalePayment.objects.create(sale=sale, method=payment_method, amount=total)

            if customer and settings_obj.loyalty_enabled:
                if points_redeemed > 0:
                    customer.points_balance -= points_redeemed
                    CustomerPointsLog.objects.create(
                        customer=customer,
                        sale=sale,
                        event_type=CustomerPointsLog.EventType.REDEEM,
                        points=-points_redeemed,
                        description=f"Canje en venta {ticket_number} (-${points_discount})",
                    )
                if points_earned > 0:
                    customer.points_balance += points_earned
                    CustomerPointsLog.objects.create(
                        customer=customer,
                        sale=sale,
                        event_type=CustomerPointsLog.EventType.EARN,
                        points=points_earned,
                        description=f"Acumulados en venta {ticket_number}",
                    )
                customer.save(update_fields=["points_balance", "updated_at"])

            for product, stock, qty, unit_price, line_total in prepared_items:
                # Descuento FEFO en lotes si el producto maneja lotes activos
                lot_err = deduct_lots_fefo(
                    store.id,
                    product.id,
                    qty,
                    allow_expired=settings_obj.allow_expired_sale,
                )
                if lot_err == "EXPIRED_BLOCK":
                    transaction.set_rollback(True)
                    return Response(
                        {
                            "detail": f"Venta bloqueada: {product.name} tiene lotes vencidos y no hay suficientes lotes vigentes."
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                SaleItem.objects.create(
                    sale=sale,
                    product=product,
                    quantity=qty,
                    unit_price=unit_price,
                    unit_cost=product.cost_price,
                    line_total=line_total,
                )
                if stock is None:
                    stock = StoreStock.objects.create(
                        store=store, product=product, quantity=-qty
                    )
                else:
                    stock.quantity -= qty
                    stock.save(update_fields=["quantity", "updated_at"])

                InventoryMovement.objects.create(
                    store=store,
                    product=product,
                    movement_type=InventoryMovement.MovementType.SALE,
                    quantity=qty,
                    unit_amount=unit_price,
                    total_amount=line_total,
                    source=InventoryMovement.Source.POS,
                    movement_date=timezone.localdate(now),
                    user=request.user,
                    reason=f"Venta POS {ticket_number}",
                    reference_code=ticket_number,
                    sale=sale,
                )

        return Response(SaleSerializer(sale).data, status=status.HTTP_201_CREATED)


def _filtered_sales_queryset(request):
    store_ids = resolve_authorized_store_ids(
        request.user, request.query_params.get("store_id")
    )
    qs = (
        Sale.objects.select_related("store", "cashier", "customer")
        .prefetch_related("items__product", "payments")
        .filter(store_id__in=store_ids)
    )
    if request.user.is_cashier:
        qs = qs.filter(cashier=request.user)

    source = request.query_params.get("source")
    if source:
        qs = qs.filter(source=source)
    payment_method = request.query_params.get("payment_method")
    if payment_method:
        qs = qs.filter(payment_method=payment_method)
    status_p = request.query_params.get("status")
    if status_p:
        qs = qs.filter(status=status_p)
    cashier_id = request.query_params.get("cashier_id")
    if cashier_id:
        qs = qs.filter(cashier_id=cashier_id)
    product_id = request.query_params.get("product_id")
    if product_id:
        qs = qs.filter(items__product_id=product_id).distinct()
    date_from = request.query_params.get("date_from")
    if date_from:
        qs = qs.filter(sold_at__date__gte=date_from)
    date_to = request.query_params.get("date_to")
    if date_to:
        qs = qs.filter(sold_at__date__lte=date_to)
    search = request.query_params.get("search", "").strip()
    if search:
        qs = qs.filter(
            Q(ticket_number__icontains=search)
            | Q(items__product__name__icontains=search)
        ).distinct()
    return qs


class SaleListView(generics.ListAPIView):
    serializer_class = SaleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _filtered_sales_queryset(self.request)


class SaleDetailView(generics.RetrieveAPIView):
    serializer_class = SaleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _filtered_sales_queryset(self.request)


class SaleVoidOrReturnView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request, pk, action_type):
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            return Response(
                {"detail": "El motivo es obligatorio para anular o devolver una venta."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            sale = generics.get_object_or_404(
                Sale.objects.select_for_update().prefetch_related("items__product"),
                pk=pk,
            )
            resolve_authorized_store_ids(request.user, sale.store_id)
            if sale.source != Sale.Source.POS:
                return Response(
                    {"detail": "Los registros históricos importados no pueden anularse desde el POS."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if sale.status != Sale.Status.COMPLETED:
                return Response(
                    {"detail": "Esta venta ya fue anulada o devuelta."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            new_status = (
                Sale.Status.VOIDED
                if action_type == "void"
                else Sale.Status.RETURNED
            )
            sale.status = new_status
            sale.void_reason = reason
            sale.voided_by = request.user
            sale.voided_at = timezone.now()
            sale.save(update_fields=["status", "void_reason", "voided_by", "voided_at"])

            for item in sale.items.all():
                stock, _ = StoreStock.objects.select_for_update().get_or_create(
                    store=sale.store,
                    product=item.product,
                    defaults={"quantity": Decimal("0.00")},
                )
                stock.quantity += item.quantity
                stock.save(update_fields=["quantity", "updated_at"])

                InventoryMovement.objects.create(
                    store=sale.store,
                    product=item.product,
                    movement_type=InventoryMovement.MovementType.RETURN_IN,
                    quantity=item.quantity,
                    unit_amount=item.unit_price,
                    total_amount=item.line_total,
                    source=InventoryMovement.Source.POS,
                    movement_date=timezone.localdate(),
                    user=request.user,
                    reason=f"{sale.get_status_display()}: {reason}",
                    reference_code=sale.ticket_number,
                    sale=sale,
                )

            log_audit(
                user=request.user,
                store=sale.store,
                action="sale_void" if action_type == "void" else "sale_return",
                entity_type="Sale",
                entity_id=str(sale.id),
                description=f"{sale.get_status_display()} de {sale.ticket_number} (${sale.total}). Motivo: {reason}",
            )
        return Response(SaleSerializer(sale).data)


class ExportSalesExcelView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        sales = _filtered_sales_queryset(request)[:2000]
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Ventas"
        ws.append(
            [
                "Ticket",
                "Origen",
                "Tienda",
                "Fecha",
                "Cajero",
                "Método de Pago",
                "Estado",
                "Subtotal (USD)",
                "Descuento (USD)",
                "Total (USD)",
            ]
        )
        for s in sales:
            ws.append(
                [
                    s.ticket_number,
                    s.get_source_display(),
                    s.store.code,
                    timezone.localtime(s.sold_at).strftime("%Y-%m-%d %H:%M"),
                    s.cashier.username if s.cashier else "Histórico",
                    s.get_payment_method_display(),
                    s.get_status_display(),
                    float(s.subtotal),
                    float(s.discount_amount),
                    float(s.total),
                ]
            )
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        resp = HttpResponse(
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = 'attachment; filename="ventas_pos_manager.xlsx"'
        return resp
