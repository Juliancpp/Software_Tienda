"""
Vistas de Inventario Avanzado (V3.0):
- Lotes y caducidad (FEFO, vencidos, próximos a vencer, valor en riesgo).
- Mermas con actualización atómica y analítica por causa/producto/tienda.
- Conteos físicos con conciliación de movimientos concurrentes.
- Transferencias entre tiendas con estado 'en tránsito' y sugerencias desde demanda.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import uuid

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStoreAdminOrSuperAdmin, resolve_authorized_store_ids
from audit.models import log_audit
from inventory.models import (
    InventoryLot,
    InventoryMovement,
    InventoryShrinkage,
    PhysicalCountLine,
    PhysicalCountSession,
    StockTransfer,
    StockTransferItem,
    StoreStock,
)
from products.models import Product
from stores.models import Store, SystemSettings

ZERO = Decimal("0.00")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def deduct_lots_fefo(store_id: int, product_id: int, qty: Decimal, allow_expired: bool = False):
    """
    Descuenta lotes disponibles usando FEFO (primero en vencer, primero en salir)
    cuando el producto tiene lotes activos. Bloquea venta de lotes vencidos si allow_expired=False.
    """
    today = timezone.localdate()
    lots = list(
        InventoryLot.objects.select_for_update()
        .filter(
            store_id=store_id,
            product_id=product_id,
            is_active=True,
            available_quantity__gt=ZERO,
        )
        .order_by("expiration_date", "received_date", "id")
    )
    if not lots:
        return None  # Producto sin lotes registrados: mantiene política tradicional

    usable = []
    for lot in lots:
        if lot.expiration_date and lot.expiration_date < today and not allow_expired:
            continue
        usable.append(lot)

    total_usable = sum((l.available_quantity for l in usable), ZERO)
    if total_usable < qty and not allow_expired:
        expired_qty = sum(
            (l.available_quantity for l in lots if l.expiration_date and l.expiration_date < today),
            ZERO,
        )
        if expired_qty > ZERO:
            return "EXPIRED_BLOCK"

    remaining = qty
    for lot in usable:
        if remaining <= ZERO:
            break
        take = min(lot.available_quantity, remaining)
        lot.available_quantity = _q2(lot.available_quantity - take)
        if lot.available_quantity <= ZERO:
            lot.is_active = False
        lot.save(update_fields=["available_quantity", "is_active", "updated_at"])
        remaining -= take
    return None


# ---------------------------------------------------------------------------
# Lotes y caducidad
# ---------------------------------------------------------------------------


class InventoryLotSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", default=None, read_only=True)
    days_remaining = serializers.SerializerMethodField()
    expiry_status = serializers.SerializerMethodField()
    value_at_risk = serializers.SerializerMethodField()

    class Meta:
        model = InventoryLot
        fields = [
            "id",
            "store",
            "store_code",
            "product",
            "product_sku",
            "product_name",
            "supplier",
            "supplier_name",
            "lot_number",
            "received_date",
            "expiration_date",
            "initial_quantity",
            "available_quantity",
            "unit_cost",
            "is_active",
            "days_remaining",
            "expiry_status",
            "value_at_risk",
        ]

    def get_days_remaining(self, obj):
        if not obj.expiration_date:
            return None
        return (obj.expiration_date - timezone.localdate()).days

    def get_expiry_status(self, obj):
        if not obj.expiration_date:
            return "no_expiry"
        days = (obj.expiration_date - timezone.localdate()).days
        alert_days = self.context.get("expiry_alert_days", 15)
        if days < 0:
            return "expired"
        if days <= alert_days:
            return "expiring_soon"
        return "ok"

    def get_value_at_risk(self, obj):
        return str(_q2(obj.available_quantity * obj.unit_cost))


class InventoryLotListCreateView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        settings_obj = SystemSettings.get_solo()
        alert_days = settings_obj.expiry_alert_days
        today = timezone.localdate()

        qs = InventoryLot.objects.select_related("store", "product", "supplier").filter(
            store_id__in=store_ids, available_quantity__gt=ZERO, is_active=True
        )
        status_filter = request.query_params.get("expiry_status")
        if status_filter == "expired":
            qs = qs.filter(expiration_date__lt=today)
        elif status_filter == "expiring_soon":
            qs = qs.filter(
                expiration_date__gte=today,
                expiration_date__lte=today + timedelta(days=alert_days),
            )

        lots = list(qs[:300])
        expired_units = ZERO
        expiring_units = ZERO
        risk_value = ZERO
        for l in lots:
            if l.expiration_date:
                if l.expiration_date < today:
                    expired_units += l.available_quantity
                    risk_value += _q2(l.available_quantity * l.unit_cost)
                elif l.expiration_date <= today + timedelta(days=alert_days):
                    expiring_units += l.available_quantity
                    risk_value += _q2(l.available_quantity * l.unit_cost)

        return Response(
            {
                "expiry_alert_days": alert_days,
                "summary": {
                    "active_lots": len(lots),
                    "expired_units": str(_q2(expired_units)),
                    "expiring_soon_units": str(_q2(expiring_units)),
                    "value_at_risk": str(_q2(risk_value)),
                },
                "items": InventoryLotSerializer(
                    lots, many=True, context={"expiry_alert_days": alert_days}
                ).data,
            }
        )

    def post(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        store = generics.get_object_or_404(Store, pk=store_ids[0])
        product = generics.get_object_or_404(Product, pk=request.data.get("product_id"))
        try:
            qty = _q2(Decimal(str(request.data.get("quantity", "0"))))
            unit_cost = (
                Decimal(str(request.data.get("unit_cost")))
                if request.data.get("unit_cost") not in (None, "")
                else product.cost_price
            )
        except (InvalidOperation, ValueError):
            return Response({"detail": "Cantidad o costo inválido."}, status=status.HTTP_400_BAD_REQUEST)
        if qty <= ZERO or unit_cost < ZERO:
            return Response({"detail": "Cantidad debe ser > 0 y costo >= 0."}, status=status.HTTP_400_BAD_REQUEST)

        lot_number = str(request.data.get("lot_number", "")).strip() or f"LOTE-{timezone.localdate().strftime('%Y%m%d')}"
        rec_date = date.fromisoformat(request.data["received_date"]) if request.data.get("received_date") else timezone.localdate()
        exp_date = date.fromisoformat(request.data["expiration_date"]) if request.data.get("expiration_date") else None
        add_to_stock = bool(request.data.get("add_to_stock", False))

        with transaction.atomic():
            lot = InventoryLot.objects.create(
                store=store,
                product=product,
                supplier_id=request.data.get("supplier_id") or product.supplier_id,
                lot_number=lot_number,
                received_date=rec_date,
                expiration_date=exp_date,
                initial_quantity=qty,
                available_quantity=qty,
                unit_cost=unit_cost,
            )
            if add_to_stock:
                stock, _ = StoreStock.objects.select_for_update().get_or_create(
                    store=store, product=product, defaults={"quantity": ZERO}
                )
                stock.quantity = _q2(stock.quantity + qty)
                stock.save(update_fields=["quantity", "updated_at"])
                InventoryMovement.objects.create(
                    store=store,
                    product=product,
                    movement_type=InventoryMovement.MovementType.ADJUSTMENT_IN,
                    quantity=qty,
                    unit_amount=unit_cost,
                    total_amount=_q2(qty * unit_cost),
                    source=InventoryMovement.Source.MANUAL,
                    movement_date=rec_date,
                    user=request.user,
                    reason=f"Ingreso de lote {lot_number}",
                )
        return Response(InventoryLotSerializer(lot).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Control de mermas
# ---------------------------------------------------------------------------


class InventoryShrinkageSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    category_name = serializers.CharField(source="product.category.name", read_only=True)
    cause_display = serializers.CharField(source="get_cause_display", read_only=True)
    lot_number = serializers.CharField(source="lot.lot_number", default=None, read_only=True)
    username = serializers.CharField(source="user.username", default="Sistema", read_only=True)

    class Meta:
        model = InventoryShrinkage
        fields = [
            "id",
            "store",
            "store_code",
            "product",
            "product_sku",
            "product_name",
            "category_name",
            "lot",
            "lot_number",
            "cause",
            "cause_display",
            "quantity",
            "unit_cost",
            "total_cost",
            "occurred_date",
            "username",
            "notes",
            "created_at",
        ]


class InventoryShrinkageListCreateView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        qs = InventoryShrinkage.objects.select_related(
            "store", "product", "product__category", "lot", "user"
        ).filter(store_id__in=store_ids)
        date_from = request.query_params.get("date_from")
        if date_from:
            qs = qs.filter(occurred_date__gte=date_from)
        date_to = request.query_params.get("date_to")
        if date_to:
            qs = qs.filter(occurred_date__lte=date_to)
        cause = request.query_params.get("cause")
        if cause and cause != "all":
            qs = qs.filter(cause=cause)

        items = list(qs[:300])
        total_cost = sum((s.total_cost for s in items), ZERO)
        total_qty = sum((s.quantity for s in items), ZERO)

        by_cause: dict[str, Decimal] = defaultdict(lambda: ZERO)
        by_store: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for s in items:
            by_cause[s.get_cause_display()] += s.total_cost
            by_store[s.store.code] += s.total_cost

        return Response(
            {
                "summary": {
                    "count": len(items),
                    "total_quantity": str(_q2(total_qty)),
                    "total_cost": str(_q2(total_cost)),
                },
                "charts": {
                    "by_cause": [
                        {"cause": k, "cost": float(_q2(v))}
                        for k, v in sorted(by_cause.items(), key=lambda x: x[1], reverse=True)
                    ],
                    "by_store": [
                        {"store_code": k, "cost": float(_q2(v))}
                        for k, v in sorted(by_store.items(), key=lambda x: x[1], reverse=True)
                    ],
                },
                "items": InventoryShrinkageSerializer(items, many=True).data,
            }
        )

    def post(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        store = generics.get_object_or_404(Store, pk=store_ids[0])
        product = generics.get_object_or_404(Product, pk=request.data.get("product_id"))
        cause = request.data.get("cause")
        if cause not in dict(InventoryShrinkage.Cause.choices):
            return Response({"detail": "Motivo de merma inválido."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            qty = _q2(Decimal(str(request.data.get("quantity", "0"))))
        except (InvalidOperation, ValueError):
            return Response({"detail": "Cantidad inválida."}, status=status.HTTP_400_BAD_REQUEST)
        if qty <= ZERO:
            return Response({"detail": "La cantidad debe ser mayor a 0."}, status=status.HTTP_400_BAD_REQUEST)

        lot_id = request.data.get("lot_id")
        occurred = date.fromisoformat(request.data["occurred_date"]) if request.data.get("occurred_date") else timezone.localdate()
        notes = str(request.data.get("notes", "")).strip()
        settings_obj = SystemSettings.get_solo()

        with transaction.atomic():
            stock, _ = StoreStock.objects.select_for_update().get_or_create(
                store=store, product=product, defaults={"quantity": ZERO}
            )
            if not settings_obj.allow_negative_stock and stock.quantity < qty:
                return Response(
                    {"detail": f"Stock insuficiente en {store.code} (actual: {stock.quantity})."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            stock.quantity = _q2(stock.quantity - qty)
            stock.save(update_fields=["quantity", "updated_at"])

            lot = None
            unit_cost = product.cost_price
            if lot_id:
                lot = generics.get_object_or_404(
                    InventoryLot.objects.select_for_update(),
                    pk=lot_id,
                    store=store,
                    product=product,
                )
                lot.available_quantity = _q2(max(ZERO, lot.available_quantity - qty))
                if lot.available_quantity <= ZERO:
                    lot.is_active = False
                lot.save(update_fields=["available_quantity", "is_active", "updated_at"])
                if lot.unit_cost > ZERO:
                    unit_cost = lot.unit_cost

            total_cost = _q2(qty * unit_cost)
            mov = InventoryMovement.objects.create(
                store=store,
                product=product,
                movement_type=InventoryMovement.MovementType.LOSS,
                quantity=qty,
                unit_amount=unit_cost,
                total_amount=total_cost,
                source=InventoryMovement.Source.MANUAL,
                movement_date=occurred,
                user=request.user,
                reason=f"Merma ({dict(InventoryShrinkage.Cause.choices)[cause]}): {notes or 'Sin observaciones'}",
            )
            sh = InventoryShrinkage.objects.create(
                store=store,
                product=product,
                lot=lot,
                cause=cause,
                quantity=qty,
                unit_cost=unit_cost,
                total_cost=total_cost,
                occurred_date=occurred,
                user=request.user,
                notes=notes,
                movement=mov,
            )
            log_audit(
                user=request.user,
                store=store,
                action="shrinkage",
                entity_type="InventoryShrinkage",
                entity_id=str(sh.id),
                description=f"Merma registrada: -{qty} {product.sku} en {store.code} por {sh.get_cause_display()} (${total_cost}).",
            )
        return Response(InventoryShrinkageSerializer(sh).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Conteo físico con conciliación de movimientos concurrentes
# ---------------------------------------------------------------------------


class PhysicalCountLineSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit = serializers.CharField(source="product.unit", read_only=True)

    class Meta:
        model = PhysicalCountLine
        fields = [
            "id",
            "product",
            "product_sku",
            "product_name",
            "unit",
            "system_stock_at_start",
            "counted_quantity",
            "concurrent_delta",
            "final_difference",
        ]


class PhysicalCountSessionSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    started_by_name = serializers.CharField(source="started_by.username", default="Sistema", read_only=True)
    lines = PhysicalCountLineSerializer(many=True, read_only=True)

    class Meta:
        model = PhysicalCountSession
        fields = [
            "id",
            "store",
            "store_code",
            "store_name",
            "status",
            "status_display",
            "started_by_name",
            "started_at",
            "completed_at",
            "notes",
            "lines",
        ]


class PhysicalCountListCreateView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        qs = (
            PhysicalCountSession.objects.select_related("store", "started_by")
            .prefetch_related("lines__product")
            .filter(store_id__in=store_ids)[:30]
        )
        return Response(PhysicalCountSessionSerializer(qs, many=True).data)

    def post(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        store = generics.get_object_or_404(Store, pk=store_ids[0])
        notes = str(request.data.get("notes", "")).strip()

        with transaction.atomic():
            session = PhysicalCountSession.objects.create(
                store=store, started_by=request.user, notes=notes
            )
            stocks = StoreStock.objects.select_related("product").filter(
                store=store, product__is_active=True
            )
            lines = [
                PhysicalCountLine(
                    session=session,
                    product=st.product,
                    system_stock_at_start=st.quantity,
                )
                for st in stocks
            ]
            PhysicalCountLine.objects.bulk_create(lines)
        return Response(
            PhysicalCountSessionSerializer(session).data,
            status=status.HTTP_201_CREATED,
        )


class PhysicalCountUpdateConfirmView(APIView):
    """Guarda conteos parciales (PATCH) o confirma aplicando movimientos trazables (POST)."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def patch(self, request, pk: int):
        session = generics.get_object_or_404(PhysicalCountSession, pk=pk)
        resolve_authorized_store_ids(request.user, session.store_id)
        if session.status != PhysicalCountSession.Status.OPEN:
            return Response({"detail": "Esta sesión de conteo ya está cerrada."}, status=status.HTTP_400_BAD_REQUEST)
        for row in request.data.get("lines") or []:
            line = session.lines.filter(pk=row.get("id")).first()
            if not line:
                continue
            raw_c = row.get("counted_quantity")
            line.counted_quantity = _q2(Decimal(str(raw_c))) if raw_c not in (None, "") else None
            if line.counted_quantity is not None:
                line.final_difference = _q2(line.counted_quantity - line.system_stock_at_start)
            line.save(update_fields=["counted_quantity", "final_difference"])
        return Response(PhysicalCountSessionSerializer(session).data)

    def post(self, request, pk: int):
        """Confirma el conteo físico considerando movimientos ocurridos después de started_at."""
        with transaction.atomic():
            session = generics.get_object_or_404(
                PhysicalCountSession.objects.select_for_update(), pk=pk
            )
            resolve_authorized_store_ids(request.user, session.store_id)
            if session.status != PhysicalCountSession.Status.OPEN:
                return Response({"detail": "Esta sesión ya fue confirmada o cancelada."}, status=status.HTTP_400_BAD_REQUEST)

            today = timezone.localdate()
            adjusted_count = 0
            for line in session.lines.select_related("product").all():
                if line.counted_quantity is None:
                    continue
                # Movimientos concurrentes registrados desde que se inició la sesión
                concurrent_movs = InventoryMovement.objects.filter(
                    store=session.store,
                    product=line.product,
                    created_at__gt=session.started_at,
                )
                delta = sum((m.signed_quantity for m in concurrent_movs), ZERO)
                line.concurrent_delta = _q2(delta)
                expected_now = _q2(line.system_stock_at_start + delta)
                diff = _q2(line.counted_quantity - expected_now)
                line.final_difference = diff

                if diff != ZERO:
                    stock, _ = StoreStock.objects.select_for_update().get_or_create(
                        store=session.store, product=line.product, defaults={"quantity": ZERO}
                    )
                    stock.quantity = _q2(stock.quantity + diff)
                    stock.save(update_fields=["quantity", "updated_at"])
                    mov_type = (
                        InventoryMovement.MovementType.ADJUSTMENT_IN
                        if diff > ZERO
                        else InventoryMovement.MovementType.ADJUSTMENT_OUT
                    )
                    mov = InventoryMovement.objects.create(
                        store=session.store,
                        product=line.product,
                        movement_type=mov_type,
                        quantity=abs(diff),
                        unit_amount=line.product.cost_price,
                        total_amount=_q2(abs(diff) * line.product.cost_price),
                        source=InventoryMovement.Source.MANUAL,
                        movement_date=today,
                        user=request.user,
                        reason=f"Ajuste por conteo físico #{session.id}",
                        reference_code=f"COUNT-{session.id}",
                    )
                    line.applied_movement = mov
                    adjusted_count += 1
                line.save()

            session.status = PhysicalCountSession.Status.COMPLETED
            session.completed_by = request.user
            session.completed_at = timezone.now()
            session.save(update_fields=["status", "completed_by", "completed_at"])

            log_audit(
                user=request.user,
                store=session.store,
                action="physical_count",
                entity_type="PhysicalCountSession",
                entity_id=str(session.id),
                description=f"Conteo físico #{session.id} confirmado en {session.store.code}: {adjusted_count} producto(s) ajustados.",
            )
        return Response(PhysicalCountSessionSerializer(session).data)


# ---------------------------------------------------------------------------
# Transferencias entre tiendas
# ---------------------------------------------------------------------------


class StockTransferItemSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = StockTransferItem
        fields = ["id", "product", "product_sku", "product_name", "quantity", "unit_cost"]


class StockTransferSerializer(serializers.ModelSerializer):
    from_store_code = serializers.CharField(source="from_store.code", read_only=True)
    from_store_name = serializers.CharField(source="from_store.name", read_only=True)
    to_store_code = serializers.CharField(source="to_store.code", read_only=True)
    to_store_name = serializers.CharField(source="to_store.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    items = StockTransferItemSerializer(many=True, read_only=True)

    class Meta:
        model = StockTransfer
        fields = [
            "id",
            "transfer_number",
            "from_store",
            "from_store_code",
            "from_store_name",
            "to_store",
            "to_store_code",
            "to_store_name",
            "status",
            "status_display",
            "shipped_at",
            "received_at",
            "notes",
            "created_at",
            "items",
        ]


class StockTransferListCreateView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        qs = (
            StockTransfer.objects.select_related("from_store", "to_store")
            .prefetch_related("items__product")
            .filter(Q(from_store_id__in=store_ids) | Q(to_store_id__in=store_ids))[:100]
        )
        return Response(StockTransferSerializer(qs, many=True).data)

    def post(self, request):
        from_id = request.data.get("from_store_id")
        to_id = request.data.get("to_store_id")
        if not from_id or not to_id or str(from_id) == str(to_id):
            return Response(
                {"detail": "La tienda de origen y destino deben ser diferentes."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        resolve_authorized_store_ids(request.user, from_id)
        resolve_authorized_store_ids(request.user, to_id)
        from_store = generics.get_object_or_404(Store, pk=from_id)
        to_store = generics.get_object_or_404(Store, pk=to_id)
        items_data = request.data.get("items") or []
        if not items_data:
            return Response({"detail": "Agrega al menos un producto."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            num = f"TR-{from_store.code}-{to_store.code}-{uuid.uuid4().hex[:5].upper()}"
            tr = StockTransfer.objects.create(
                transfer_number=num,
                from_store=from_store,
                to_store=to_store,
                status=StockTransfer.Status.DRAFT,
                created_by=request.user,
                notes=str(request.data.get("notes", "")).strip(),
            )
            for row in items_data:
                prod = generics.get_object_or_404(Product, pk=int(row["product_id"]))
                qty = _q2(Decimal(str(row["quantity"])))
                if qty <= ZERO:
                    return Response({"detail": "Cantidad debe ser > 0."}, status=status.HTTP_400_BAD_REQUEST)
                StockTransferItem.objects.create(
                    transfer=tr, product=prod, quantity=qty, unit_cost=prod.cost_price
                )
        return Response(StockTransferSerializer(tr).data, status=status.HTTP_201_CREATED)


class StockTransferActionView(APIView):
    """Transiciones atómicas de transferencia: confirm -> ship (descuenta origen) -> receive (acredita destino)."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request, pk: int, action_name: str):
        today = timezone.localdate()
        with transaction.atomic():
            tr = generics.get_object_or_404(
                StockTransfer.objects.select_for_update().prefetch_related("items__product"),
                pk=pk,
            )
            resolve_authorized_store_ids(request.user, tr.from_store_id)
            resolve_authorized_store_ids(request.user, tr.to_store_id)

            if action_name == "confirm":
                if tr.status != StockTransfer.Status.DRAFT:
                    return Response({"detail": "Solo borradores pueden confirmarse."}, status=status.HTTP_400_BAD_REQUEST)
                tr.status = StockTransfer.Status.CONFIRMED
                tr.save(update_fields=["status", "updated_at"])

            elif action_name == "ship":
                if tr.status not in (StockTransfer.Status.DRAFT, StockTransfer.Status.CONFIRMED):
                    return Response({"detail": "No se puede despachar en el estado actual."}, status=status.HTTP_400_BAD_REQUEST)
                for it in tr.items.all():
                    stock, _ = StoreStock.objects.select_for_update().get_or_create(
                        store=tr.from_store, product=it.product, defaults={"quantity": ZERO}
                    )
                    if stock.quantity < it.quantity:
                        return Response(
                            {"detail": f"Stock insuficiente en {tr.from_store.code} para {it.product.sku} (disponible: {stock.quantity})."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    stock.quantity = _q2(stock.quantity - it.quantity)
                    stock.save(update_fields=["quantity", "updated_at"])
                    InventoryMovement.objects.create(
                        store=tr.from_store,
                        product=it.product,
                        movement_type=InventoryMovement.MovementType.ADJUSTMENT_OUT,
                        quantity=it.quantity,
                        unit_amount=it.unit_cost,
                        total_amount=_q2(it.quantity * it.unit_cost),
                        source=InventoryMovement.Source.MANUAL,
                        movement_date=today,
                        user=request.user,
                        reason=f"Salida por transferencia {tr.transfer_number} hacia {tr.to_store.code}",
                        reference_code=tr.transfer_number,
                    )
                tr.status = StockTransfer.Status.IN_TRANSIT
                tr.shipped_at = timezone.now()
                tr.save(update_fields=["status", "shipped_at", "updated_at"])

            elif action_name == "receive":
                if tr.status != StockTransfer.Status.IN_TRANSIT:
                    return Response({"detail": "Solo transferencias en tránsito pueden recibirse."}, status=status.HTTP_400_BAD_REQUEST)
                for it in tr.items.all():
                    stock, _ = StoreStock.objects.select_for_update().get_or_create(
                        store=tr.to_store, product=it.product, defaults={"quantity": ZERO}
                    )
                    stock.quantity = _q2(stock.quantity + it.quantity)
                    stock.save(update_fields=["quantity", "updated_at"])
                    InventoryMovement.objects.create(
                        store=tr.to_store,
                        product=it.product,
                        movement_type=InventoryMovement.MovementType.ADJUSTMENT_IN,
                        quantity=it.quantity,
                        unit_amount=it.unit_cost,
                        total_amount=_q2(it.quantity * it.unit_cost),
                        source=InventoryMovement.Source.MANUAL,
                        movement_date=today,
                        user=request.user,
                        reason=f"Recepción de transferencia {tr.transfer_number} desde {tr.from_store.code}",
                        reference_code=tr.transfer_number,
                    )
                tr.status = StockTransfer.Status.RECEIVED
                tr.received_by = request.user
                tr.received_at = timezone.now()
                tr.save(update_fields=["status", "received_by", "received_at", "updated_at"])

            elif action_name == "cancel":
                if tr.status in (StockTransfer.Status.IN_TRANSIT, StockTransfer.Status.RECEIVED):
                    return Response({"detail": "No se puede cancelar una transferencia ya despachada o recibida."}, status=status.HTTP_400_BAD_REQUEST)
                tr.status = StockTransfer.Status.CANCELLED
                tr.save(update_fields=["status", "updated_at"])
            else:
                return Response({"detail": "Acción inválida."}, status=status.HTTP_400_BAD_REQUEST)

            log_audit(
                user=request.user,
                store=tr.from_store,
                action="stock_transfer",
                entity_type="StockTransfer",
                entity_id=str(tr.id),
                description=f"Transferencia {tr.transfer_number} ({tr.from_store.code}->{tr.to_store.code}) -> {tr.get_status_display()}.",
            )
        return Response(StockTransferSerializer(tr).data)


class StockTransferSuggestionsView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        from analytics.product_intelligence import compute_transfer_suggestions

        store_ids = resolve_authorized_store_ids(request.user)
        return Response({"suggestions": compute_transfer_suggestions(store_ids)})
