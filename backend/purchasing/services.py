"""
Servicios de Abastecimiento y Compras (V3.0):
- Comparador multicriterio de proveedores (costo, plazo, mínimo, cumplimiento, disponibilidad).
- Generación de órdenes de compra (sin alterar inventario al crear/confirmar).
- Recepción atómica total o parcial con idempotencia, lotes y actualización de costos.
- Evaluación real de desempeño de proveedores (sin puntajes inventados).
- Consulta de pedidos pendientes relevantes para el motor de demanda.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import uuid

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.models import log_audit
from inventory.models import InventoryLot, InventoryMovement, StoreStock
from products.models import Product
from purchasing.models import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseReceipt,
    PurchaseReceiptItem,
    SupplierCostHistory,
    SupplierProduct,
)
from stores.models import Store
from suppliers.models import Supplier

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def get_relevant_pending_orders_by_pair(
    store_ids: list[int],
    horizon_cutoff_date: date,
) -> dict[tuple[int, int], dict]:
    """
    Devuelve cantidades pendientes de recepción en órdenes confirmadas/enviadas/parciales
    cuya fecha estimada de entrega sea relevante dentro del horizonte analizado
    (expected_delivery_date <= horizon_cutoff_date o sin fecha si la orden está activa).
    """
    active_statuses = [
        PurchaseOrder.Status.CONFIRMED,
        PurchaseOrder.Status.SENT,
        PurchaseOrder.Status.PARTIALLY_RECEIVED,
    ]
    items = (
        PurchaseOrderItem.objects.select_related("order")
        .filter(
            order__store_id__in=store_ids,
            order__status__in=active_statuses,
        )
        .filter(
            Q(order__expected_delivery_date__isnull=True)
            | Q(order__expected_delivery_date__lte=horizon_cutoff_date)
        )
    )
    by_pair: dict[tuple[int, int], dict] = {}
    for it in items:
        pending = it.quantity_pending
        if pending <= ZERO:
            continue
        key = (it.order.store_id, it.product_id)
        entry = by_pair.setdefault(
            key,
            {
                "pending_qty": ZERO,
                "next_expected_date": None,
                "order_numbers": [],
            },
        )
        entry["pending_qty"] += pending
        if it.order.expected_delivery_date:
            if (
                entry["next_expected_date"] is None
                or it.order.expected_delivery_date < entry["next_expected_date"]
            ):
                entry["next_expected_date"] = it.order.expected_delivery_date
        if it.order.order_number not in entry["order_numbers"]:
            entry["order_numbers"].append(it.order.order_number)
    return by_pair


def evaluate_suppliers(store_ids: list[int]) -> list[dict]:
    """Calcula métricas reales de proveedores sin inventar puntajes cuando no hay historial."""
    suppliers = Supplier.objects.filter(is_active=True).order_by("code")
    orders_qs = PurchaseOrder.objects.filter(store_id__in=store_ids).prefetch_related("items")

    orders_by_sup: dict[int, list[PurchaseOrder]] = defaultdict(list)
    for po in orders_qs:
        orders_by_sup[po.supplier_id].append(po)

    prod_counts: dict[int, int] = defaultdict(int)
    for sp in SupplierProduct.objects.values_list("supplier_id", flat=True):
        prod_counts[sp] += 1
    for p_sup in Product.objects.filter(is_active=True, supplier__isnull=False).values_list(
        "supplier_id", flat=True
    ):
        prod_counts[p_sup] = max(prod_counts[p_sup], 1)

    cost_hist = SupplierCostHistory.objects.all()
    cost_changes_by_sup: dict[int, list[Decimal]] = defaultdict(list)
    for ch in cost_hist:
        if ch.old_cost > ZERO:
            pct = ((ch.new_cost - ch.old_cost) / ch.old_cost) * HUNDRED
            cost_changes_by_sup[ch.supplier_id].append(pct)

    results = []
    for sup in suppliers:
        sup_orders = orders_by_sup.get(sup.id, [])
        non_cancelled = [o for o in sup_orders if o.status != PurchaseOrder.Status.CANCELLED]
        received = [
            o
            for o in non_cancelled
            if o.status in (PurchaseOrder.Status.RECEIVED, PurchaseOrder.Status.PARTIALLY_RECEIVED)
        ]
        incomplete = [
            o for o in non_cancelled if o.status == PurchaseOrder.Status.PARTIALLY_RECEIVED
        ]

        on_time = 0
        delays: list[int] = []
        evaluated_delivery = 0
        for o in received:
            if o.expected_delivery_date and o.received_at:
                evaluated_delivery += 1
                rec_date = timezone.localtime(o.received_at).date()
                delay = (rec_date - o.expected_delivery_date).days
                delays.append(max(0, delay))
                if delay <= 0:
                    on_time += 1

        fulfillment_pct = (
            _q2((Decimal(on_time) / Decimal(evaluated_delivery)) * HUNDRED)
            if evaluated_delivery > 0
            else None
        )
        avg_delay = (
            _q2(Decimal(sum(delays)) / Decimal(len(delays)))
            if delays
            else None
        )
        changes = cost_changes_by_sup.get(sup.id, [])
        avg_cost_var = (
            _q2(sum(changes, ZERO) / Decimal(len(changes))) if changes else None
        )

        results.append(
            {
                "supplier_id": sup.id,
                "supplier_code": sup.code,
                "supplier_name": sup.name,
                "configured_delivery_days": sup.delivery_days,
                "payment_terms": sup.payment_terms,
                "supplied_products_count": prod_counts.get(sup.id, 0),
                "total_orders": len(non_cancelled),
                "received_orders": len(received),
                "incomplete_orders": len(incomplete),
                "on_time_deliveries": on_time,
                "evaluated_deliveries": evaluated_delivery,
                "fulfillment_pct": str(fulfillment_pct) if fulfillment_pct is not None else None,
                "avg_delay_days": str(avg_delay) if avg_delay is not None else None,
                "avg_cost_variation_pct": str(avg_cost_var) if avg_cost_var is not None else None,
                "has_history": len(received) > 0,
            }
        )
    return results


def compare_suppliers_for_product(product_id: int, store_ids: list[int]) -> dict:
    """Compara proveedores de un producto ponderando costo, entrega, mínimo, disponibilidad y cumplimiento."""
    product = Product.objects.select_related("supplier").get(pk=product_id)
    options = list(
        SupplierProduct.objects.select_related("supplier").filter(product_id=product_id)
    )
    eval_map = {e["supplier_id"]: e for e in evaluate_suppliers(store_ids)}

    rows = []
    for opt in options:
        ev = eval_map.get(opt.supplier_id, {})
        rows.append(
            {
                "id": opt.id,
                "supplier_id": opt.supplier_id,
                "supplier_code": opt.supplier.code,
                "supplier_name": opt.supplier.name,
                "unit_cost": str(_q4(opt.unit_cost)),
                "commercial_unit": opt.commercial_unit,
                "min_order_qty": str(_q2(opt.min_order_qty)),
                "lead_time_days": opt.lead_time_days,
                "is_available": opt.is_available,
                "is_preferred": opt.is_preferred,
                "payment_terms": opt.payment_terms or opt.supplier.payment_terms,
                "price_updated_at": opt.price_updated_at.isoformat(),
                "notes": opt.notes,
                "fulfillment_pct": ev.get("fulfillment_pct"),
                "avg_delay_days": ev.get("avg_delay_days"),
                "evaluated_deliveries": ev.get("evaluated_deliveries", 0),
                "recommended": False,
                "recommendation_reason": "",
            }
        )

    available = [r for r in rows if r["is_available"]]
    if available:
        min_cost = min(Decimal(r["unit_cost"]) for r in available)
        min_lead = min(r["lead_time_days"] for r in available)
        min_moq = min(Decimal(r["min_order_qty"]) for r in available)

        def composite_score(r: dict) -> Decimal:
            cost_val = Decimal(r["unit_cost"])
            cost_ratio = (min_cost / cost_val) if cost_val > ZERO else Decimal("0")
            lead_ratio = Decimal(min_lead + 1) / Decimal(r["lead_time_days"] + 1)
            moq_ratio = (min_moq / Decimal(r["min_order_qty"])) if Decimal(r["min_order_qty"]) > ZERO else Decimal("1")
            fulfill = (
                Decimal(r["fulfillment_pct"]) / HUNDRED
                if r["fulfillment_pct"] is not None
                else Decimal("0.80")
            )
            pref_bonus = Decimal("0.05") if r["is_preferred"] else ZERO
            # 45% costo, 25% plazo, 15% cumplimiento histórico, 15% mínimo de compra
            return (
                cost_ratio * Decimal("0.45")
                + lead_ratio * Decimal("0.25")
                + fulfill * Decimal("0.15")
                + moq_ratio * Decimal("0.15")
                + pref_bonus
            )

        best = max(available, key=composite_score)
        best["recommended"] = True
        reasons = [
            f"costo ${best['unit_cost']}",
            f"entrega en {best['lead_time_days']} día(s)",
            f"mínimo de compra {best['min_order_qty']}",
        ]
        if best["fulfillment_pct"] is not None:
            reasons.append(f"cumplimiento histórico {best['fulfillment_pct']}%")
        if best["is_preferred"]:
            reasons.append("marcado como preferido")
        best["recommendation_reason"] = (
            "Mejor equilibrio entre " + ", ".join(reasons) + "."
        )

    return {
        "product_id": product.id,
        "sku": product.sku,
        "product_name": product.name,
        "catalog_cost": str(_q4(product.cost_price)),
        "default_supplier_name": product.supplier.name if product.supplier else None,
        "options": rows,
    }


def create_purchase_order(
    *,
    store: Store,
    supplier: Supplier,
    items_data: list[dict],
    user,
    expected_delivery_date: date | None = None,
    discount_amount: Decimal = ZERO,
    notes: str = "",
) -> PurchaseOrder:
    """Crea una orden de compra en estado Borrador (NUNCA modifica stock)."""
    if not items_data:
        raise ValidationError("La orden de compra debe incluir al menos un producto.")
    if discount_amount < ZERO:
        raise ValidationError("El descuento no puede ser negativo.")

    today = timezone.localdate()
    if expected_delivery_date is None and supplier.delivery_days:
        expected_delivery_date = today + timedelta(days=supplier.delivery_days)

    with transaction.atomic():
        order_num = f"OC-{store.code}-{today.strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
        po = PurchaseOrder.objects.create(
            order_number=order_num,
            store=store,
            supplier=supplier,
            status=PurchaseOrder.Status.DRAFT,
            order_date=today,
            expected_delivery_date=expected_delivery_date,
            discount_amount=_q2(discount_amount),
            notes=notes,
            created_by=user,
        )
        subtotal = ZERO
        for row in items_data:
            prod = Product.objects.get(pk=int(row["product_id"]))
            qty = Decimal(str(row["quantity_ordered"]))
            if qty <= ZERO:
                raise ValidationError(f"Cantidad inválida para {prod.sku}.")
            raw_cost = row.get("unit_cost")
            if raw_cost not in (None, ""):
                unit_cost = _q4(Decimal(str(raw_cost)))
            else:
                sp = SupplierProduct.objects.filter(
                    supplier=supplier, product=prod
                ).first()
                unit_cost = sp.unit_cost if sp else prod.cost_price
            if unit_cost < ZERO:
                raise ValidationError("El costo unitario no puede ser negativo.")
            line_total = _q2(qty * unit_cost)
            subtotal += line_total
            PurchaseOrderItem.objects.create(
                order=po,
                product=prod,
                quantity_ordered=_q2(qty),
                unit_cost=unit_cost,
                line_total=line_total,
            )

        if discount_amount > subtotal:
            raise ValidationError("El descuento no puede superar el subtotal de la orden.")

        po.subtotal = _q2(subtotal)
        po.total = _q2(subtotal - discount_amount)
        po.save(update_fields=["subtotal", "total", "updated_at"])

        log_audit(
            user=user,
            store=store,
            action="purchase_order",
            entity_type="PurchaseOrder",
            entity_id=str(po.id),
            description=f"Orden de compra {po.order_number} creada en borrador para {supplier.name} (${po.total}).",
        )
    return po


def receive_purchase_order(
    *,
    order: PurchaseOrder,
    items_payload: list[dict],
    user,
    idempotency_key: str | None = None,
    notes: str = "",
) -> PurchaseReceipt:
    """
    Recepción atómica total o parcial de orden de compra:
    - Idempotente vía idempotency_key (evita recepciones duplicadas).
    - Actualiza StoreStock con select_for_update().
    - Crea InventoryMovement(PURCHASE).
    - Crea InventoryLot si se ingresa lote o vencimiento.
    - Actualiza SupplierProduct y SupplierCostHistory si cambió el costo real.
    """
    if idempotency_key:
        existing = PurchaseReceipt.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing

    if order.status in (PurchaseOrder.Status.DRAFT, PurchaseOrder.Status.CANCELLED, PurchaseOrder.Status.RECEIVED):
        raise ValidationError(
            f"No se puede recibir una orden en estado '{order.get_status_display()}'. Confírmala o envíala primero."
        )
    if not items_payload:
        raise ValidationError("Debes especificar al menos una línea recibida.")

    today = timezone.localdate()

    with transaction.atomic():
        locked_order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if idempotency_key:
            existing = PurchaseReceipt.objects.filter(idempotency_key=idempotency_key).first()
            if existing:
                return existing

        order_items = {
            it.id: it
            for it in PurchaseOrderItem.objects.select_for_update()
            .select_related("product")
            .filter(order=locked_order)
        }

        receipt = PurchaseReceipt.objects.create(
            order=locked_order,
            idempotency_key=idempotency_key or None,
            received_by=user,
            notes=notes,
        )

        received_any = False
        for row in items_payload:
            oi_id = int(row["order_item_id"])
            oi = order_items.get(oi_id)
            if oi is None:
                raise ValidationError(f"Ítem de orden #{oi_id} inválido.")
            qty_rec = _q2(Decimal(str(row.get("quantity_received", "0"))))
            if qty_rec <= ZERO:
                continue
            if qty_rec > oi.quantity_pending:
                raise ValidationError(
                    f"No puedes recibir {qty_rec} de {oi.product.sku}; pendiente máximo: {oi.quantity_pending}."
                )
            raw_cost = row.get("actual_unit_cost")
            actual_cost = (
                _q4(Decimal(str(raw_cost))) if raw_cost not in (None, "") else oi.unit_cost
            )
            if actual_cost < ZERO:
                raise ValidationError("El costo real no puede ser negativo.")

            lot_number = str(row.get("lot_number", "")).strip()
            exp_raw = row.get("expiration_date")
            exp_date = date.fromisoformat(exp_raw) if exp_raw else None

            PurchaseReceiptItem.objects.create(
                receipt=receipt,
                order_item=oi,
                quantity_received=qty_rec,
                actual_unit_cost=actual_cost,
                lot_number=lot_number,
                expiration_date=exp_date,
            )

            oi.quantity_received = _q2(oi.quantity_received + qty_rec)
            oi.save(update_fields=["quantity_received"])

            # Actualizar stock de tienda con lock
            stock, _ = StoreStock.objects.select_for_update().get_or_create(
                store=locked_order.store,
                product=oi.product,
                defaults={"quantity": ZERO},
            )
            stock.quantity = _q2(stock.quantity + qty_rec)
            stock.save(update_fields=["quantity", "updated_at"])

            # Movimiento de inventario de entrada
            InventoryMovement.objects.create(
                store=locked_order.store,
                product=oi.product,
                movement_type=InventoryMovement.MovementType.PURCHASE,
                quantity=qty_rec,
                unit_amount=actual_cost,
                total_amount=_q2(qty_rec * actual_cost),
                source=InventoryMovement.Source.MANUAL,
                movement_date=today,
                user=user,
                reason=f"Recepción orden {locked_order.order_number}",
                reference_code=locked_order.order_number,
            )

            # Lote opcional si trae número de lote o vencimiento
            if lot_number or exp_date is not None:
                InventoryLot.objects.create(
                    store=locked_order.store,
                    product=oi.product,
                    supplier=locked_order.supplier,
                    lot_number=lot_number or f"REC-{receipt.id}-{oi.product.sku}",
                    received_date=today,
                    expiration_date=exp_date,
                    initial_quantity=qty_rec,
                    available_quantity=qty_rec,
                    unit_cost=actual_cost,
                )

            # Historial de costo del proveedor si varió
            sp = SupplierProduct.objects.filter(
                supplier=locked_order.supplier, product=oi.product
            ).first()
            if sp and sp.unit_cost != actual_cost:
                SupplierCostHistory.objects.create(
                    supplier=locked_order.supplier,
                    product=oi.product,
                    old_cost=sp.unit_cost,
                    new_cost=actual_cost,
                    changed_by=user,
                    reason=f"Costo real en recepción {locked_order.order_number}",
                )
                sp.unit_cost = actual_cost
                sp.price_updated_at = today
                sp.save(update_fields=["unit_cost", "price_updated_at", "updated_at"])
            received_any = True

        if not received_any:
            raise ValidationError("Debes ingresar una cantidad recibida mayor a 0.")

        all_received = all(it.quantity_pending <= ZERO for it in order_items.values())
        receipt.is_partial = not all_received
        receipt.save(update_fields=["is_partial"])

        locked_order.status = (
            PurchaseOrder.Status.RECEIVED
            if all_received
            else PurchaseOrder.Status.PARTIALLY_RECEIVED
        )
        locked_order.received_at = timezone.now()
        locked_order.save(update_fields=["status", "received_at", "updated_at"])

        log_audit(
            user=user,
            store=locked_order.store,
            action="purchase_receipt",
            entity_type="PurchaseOrder",
            entity_id=str(locked_order.id),
            description=f"Recepción {'parcial' if receipt.is_partial else 'total'} de {locked_order.order_number}.",
        )
    return receipt
