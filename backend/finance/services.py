"""
Servicios financieros, punto de equilibrio, metas comerciales y motor de alertas inteligentes.
Todos los cálculos monetarios se realizan estrictamente en Decimal.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import F, Q, Sum
from django.utils import timezone

from analytics.forecasting import DemandIntelligenceService, q1, q2
from cash_register.models import CashRegisterSession
from finance.models import BackupRecord, CommercialGoal, Expense, SmartAlert
from inventory.models import InventoryLot, InventoryShrinkage, StoreStock
from products.models import Product
from purchasing.models import PurchaseOrder, SupplierCostHistory
from sales.models import Sale, SaleItem, SaleReturn
from stores.models import Store, SystemSettings

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")


def resolve_finance_date_range(
    preset: str,
    date_from_str: str | None = None,
    date_to_str: str | None = None,
    store_ids: list[int] | None = None,
) -> tuple[date, date]:
    today = timezone.localdate()
    if preset == "today":
        return today, today
    if preset == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, today
    if preset == "this_month":
        return today.replace(day=1), today
    if preset == "previous_month":
        first_curr = today.replace(day=1)
        last_prev = first_curr - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if preset == "this_quarter":
        q_month = ((today.month - 1) // 3) * 3 + 1
        return date(today.year, q_month, 1), today
    if preset == "this_year":
        return date(today.year, 1, 1), today
    if preset == "custom" and date_from_str and date_to_str:
        d1 = date.fromisoformat(date_from_str)
        d2 = date.fromisoformat(date_to_str)
        return (d1, d2) if d1 <= d2 else (d2, d1)

    # Por defecto ('auto'): mes actual si hay ventas o gastos, si no último mes con ventas
    curr_start = today.replace(day=1)
    has_curr = (
        Sale.objects.filter(
            store_id__in=store_ids or [],
            status=Sale.Status.COMPLETED,
            sold_at__date__gte=curr_start,
            sold_at__date__lte=today,
        ).exists()
        or Expense.objects.filter(
            store_id__in=store_ids or [],
            expense_date__gte=curr_start,
            expense_date__lte=today,
        )
        .exclude(status=Expense.Status.VOIDED)
        .exists()
    )
    if has_curr:
        return curr_start, today

    latest = (
        Sale.objects.filter(
            store_id__in=store_ids or [], status=Sale.Status.COMPLETED
        )
        .order_by("-sold_at")
        .first()
    )
    if latest:
        d = timezone.localtime(latest.sold_at).date()
        last_day = calendar.monthrange(d.year, d.month)[1]
        return date(d.year, d.month, 1), date(d.year, d.month, last_day)
    return curr_start, today


def project_recurring_expenses(
    store_ids: list[int], year: int, month: int
) -> list[dict]:
    """
    Proyecta gastos recurrentes para un año/mes sin duplicar gastos reales ya registrados
    en ese mes para la misma (tienda, categoría, descripción).
    """
    recurring_templates = (
        Expense.objects.select_related("store")
        .filter(
            store_id__in=store_ids,
            frequency=Expense.Frequency.RECURRING,
        )
        .exclude(status=Expense.Status.VOIDED)
        .order_by("store_id", "category", "description", "-expense_date")
    )

    last_day = calendar.monthrange(year, month)[1]
    month_start = date(year, month, 1)
    month_end = date(year, month, last_day)

    existing_keys = set(
        Expense.objects.filter(
            store_id__in=store_ids,
            expense_date__gte=month_start,
            expense_date__lte=month_end,
        )
        .exclude(status=Expense.Status.VOIDED)
        .values_list("store_id", "category", "description")
    )

    seen_templates: set[tuple[int, str, str]] = set()
    projected: list[dict] = []
    for tpl in recurring_templates:
        key = (tpl.store_id, tpl.category, tpl.description)
        if key in seen_templates or key in existing_keys:
            continue
        seen_templates.add(key)
        day = min(tpl.recurrence_day or tpl.expense_date.day, last_day)
        projected.append(
            {
                "template_expense_id": tpl.id,
                "store_id": tpl.store_id,
                "store_code": tpl.store.code,
                "store_name": tpl.store.name,
                "category": tpl.category,
                "category_label": tpl.get_category_display(),
                "description": tpl.description,
                "amount": str(q2(tpl.amount)),
                "projected_date": date(year, month, day).isoformat(),
                "expense_type": tpl.expense_type,
                "status": "projected",
            }
        )
    return projected


def _compute_period_core(store_ids: list[int], date_from: date, date_to: date) -> dict:
    """Núcleo contable en Decimal para un rango dado."""
    sales_qs = Sale.objects.select_related("store").filter(
        store_id__in=store_ids,
        status=Sale.Status.COMPLETED,
        sold_at__date__gte=date_from,
        sold_at__date__lte=date_to,
    )
    items_qs = SaleItem.objects.select_related("sale", "product").filter(
        sale__in=sales_qs
    )

    gross_revenue = ZERO
    discounts = ZERO
    units_sold = ZERO
    store_buckets: dict[int, dict] = {}
    daily_map: dict[str, dict] = {}

    for s in sales_qs:
        gross_revenue += s.subtotal
        discounts += s.discount_amount
        st_b = store_buckets.setdefault(
            s.store_id,
            {
                "store_id": s.store_id,
                "store_code": s.store.code,
                "store_name": s.store.name,
                "gross_revenue": ZERO,
                "discounts": ZERO,
                "returns": ZERO,
                "cogs": ZERO,
                "operating_expenses": ZERO,
                "shrinkage_cost": ZERO,
            },
        )
        st_b["gross_revenue"] += s.subtotal
        st_b["discounts"] += s.discount_amount

        d_str = timezone.localtime(s.sold_at).date().isoformat()
        day_b = daily_map.setdefault(
            d_str,
            {
                "date": d_str,
                "net_revenue": ZERO,
                "cogs": ZERO,
                "operating_expenses": ZERO,
            },
        )
        day_b["net_revenue"] += s.total

    # Devoluciones parciales/totales registradas en SaleReturn
    returns_qs = SaleReturn.objects.select_related("store").filter(
        store_id__in=store_ids,
        created_at__date__gte=date_from,
        created_at__date__lte=date_to,
    )
    returns_total = ZERO
    for ret in returns_qs:
        returns_total += ret.total_refund
        st_b = store_buckets.setdefault(
            ret.store_id,
            {
                "store_id": ret.store_id,
                "store_code": ret.store.code,
                "store_name": ret.store.name,
                "gross_revenue": ZERO,
                "discounts": ZERO,
                "returns": ZERO,
                "cogs": ZERO,
                "operating_expenses": ZERO,
                "shrinkage_cost": ZERO,
            },
        )
        st_b["returns"] += ret.total_refund
        d_str = timezone.localtime(ret.created_at).date().isoformat()
        day_b = daily_map.setdefault(
            d_str,
            {
                "date": d_str,
                "net_revenue": ZERO,
                "cogs": ZERO,
                "operating_expenses": ZERO,
            },
        )
        day_b["net_revenue"] -= ret.total_refund

    # COGS con trazabilidad de costos históricos vs estimados
    cogs = ZERO
    estimated_cost_items = 0
    unknown_cost_items = 0
    for it in items_qs:
        units_sold += it.quantity
        unit_c = it.unit_cost
        if unit_c <= ZERO:
            if it.product.cost_price > ZERO:
                unit_c = it.product.cost_price
                estimated_cost_items += 1
            else:
                unknown_cost_items += 1
                continue
        line_c = q2(it.quantity * unit_c)
        cogs += line_c
        st_b = store_buckets.get(it.sale.store_id)
        if st_b:
            st_b["cogs"] += line_c
        d_str = timezone.localtime(it.sale.sold_at).date().isoformat()
        if d_str in daily_map:
            daily_map[d_str]["cogs"] += line_c

    # Gastos operativos (pagados vs pendientes; excluye anulados)
    expenses_qs = Expense.objects.select_related("store").filter(
        store_id__in=store_ids,
        expense_date__gte=date_from,
        expense_date__lte=date_to,
    ).exclude(status=Expense.Status.VOIDED)

    paid_expenses = ZERO
    pending_expenses = ZERO
    fixed_expenses = ZERO
    variable_expenses = ZERO
    expense_by_category: dict[str, dict] = {}
    has_manual_loss_expense = False

    for exp in expenses_qs:
        if exp.status == Expense.Status.PENDING:
            pending_expenses += exp.amount
            continue
        paid_expenses += exp.amount
        if exp.expense_type == Expense.ExpenseType.FIXED:
            fixed_expenses += exp.amount
        else:
            variable_expenses += exp.amount
        if exp.category == Expense.Category.LOSSES:
            has_manual_loss_expense = True

        cat_entry = expense_by_category.setdefault(
            exp.category,
            {
                "category": exp.category,
                "label": exp.get_category_display(),
                "amount": ZERO,
                "count": 0,
            },
        )
        cat_entry["amount"] += exp.amount
        cat_entry["count"] += 1

        st_b = store_buckets.setdefault(
            exp.store_id,
            {
                "store_id": exp.store_id,
                "store_code": exp.store.code,
                "store_name": exp.store.name,
                "gross_revenue": ZERO,
                "discounts": ZERO,
                "returns": ZERO,
                "cogs": ZERO,
                "operating_expenses": ZERO,
                "shrinkage_cost": ZERO,
            },
        )
        st_b["operating_expenses"] += exp.amount

        d_str = exp.expense_date.isoformat()
        day_b = daily_map.setdefault(
            d_str,
            {
                "date": d_str,
                "net_revenue": ZERO,
                "cogs": ZERO,
                "operating_expenses": ZERO,
            },
        )
        day_b["operating_expenses"] += exp.amount

    # Mermas trazables (se integran como pérdida operativa sin duplicar gastos de categoría 'losses')
    shrinkages_qs = InventoryShrinkage.objects.select_related("store").filter(
        store_id__in=store_ids,
        occurred_date__gte=date_from,
        occurred_date__lte=date_to,
    )
    shrinkage_total = ZERO
    for sh in shrinkages_qs:
        shrinkage_total += sh.total_cost
        st_b = store_buckets.setdefault(
            sh.store_id,
            {
                "store_id": sh.store_id,
                "store_code": sh.store.code,
                "store_name": sh.store.name,
                "gross_revenue": ZERO,
                "discounts": ZERO,
                "returns": ZERO,
                "cogs": ZERO,
                "operating_expenses": ZERO,
                "shrinkage_cost": ZERO,
            },
        )
        st_b["shrinkage_cost"] += sh.total_cost

    if shrinkage_total > ZERO:
        sh_entry = expense_by_category.setdefault(
            "inventory_shrinkage",
            {
                "category": "inventory_shrinkage",
                "label": "Mermas de inventario",
                "amount": ZERO,
                "count": 0,
            },
        )
        sh_entry["amount"] += shrinkage_total
        sh_entry["count"] += shrinkages_qs.count()

    # Fórmulas oficiales del Estado de Resultados
    net_revenue = q2(gross_revenue - discounts - returns_total)
    gross_profit = q2(net_revenue - cogs)
    gross_margin_pct = (
        q2((gross_profit / net_revenue) * HUNDRED) if net_revenue > ZERO else None
    )
    total_operating_expenses = q2(paid_expenses + shrinkage_total)
    operating_profit = q2(gross_profit - total_operating_expenses)
    operating_margin_pct = (
        q2((operating_profit / net_revenue) * HUNDRED) if net_revenue > ZERO else None
    )

    return {
        "gross_revenue": q2(gross_revenue),
        "discounts": q2(discounts),
        "returns": q2(returns_total),
        "net_revenue": net_revenue,
        "cogs": q2(cogs),
        "gross_profit": gross_profit,
        "gross_margin_pct": gross_margin_pct,
        "paid_expenses": q2(paid_expenses),
        "shrinkage_cost": q2(shrinkage_total),
        "operating_expenses": total_operating_expenses,
        "fixed_expenses": q2(fixed_expenses),
        "variable_expenses": q2(variable_expenses),
        "pending_expenses": q2(pending_expenses),
        "operating_profit": operating_profit,
        "operating_margin_pct": operating_margin_pct,
        "units_sold": q2(units_sold),
        "estimated_cost_items": estimated_cost_items,
        "unknown_cost_items": unknown_cost_items,
        "has_manual_loss_expense": has_manual_loss_expense,
        "store_buckets": store_buckets,
        "daily_map": daily_map,
        "expense_by_category": expense_by_category,
    }


def compute_income_statement(
    store_ids: list[int], date_from: date, date_to: date
) -> dict:
    """Estado de resultados simplificado con período anterior, desglose por tienda y waterfall."""
    curr = _compute_period_core(store_ids, date_from, date_to)
    span_days = (date_to - date_from).days + 1
    prev_to = date_from - timedelta(days=1)
    prev_from = prev_to - timedelta(days=span_days - 1)
    prev = _compute_period_core(store_ids, prev_from, prev_to)

    def pct_change(cur_val: Decimal, prev_val: Decimal) -> str | None:
        if prev_val == ZERO:
            return None
        return str(q1(((cur_val - prev_val) / abs(prev_val)) * HUNDRED))

    waterfall = [
        {"step": "Ingresos brutos", "amount": float(curr["gross_revenue"]), "type": "positive"},
        {"step": "Descuentos", "amount": float(-curr["discounts"]), "type": "negative"},
        {"step": "Devoluciones", "amount": float(-curr["returns"]), "type": "negative"},
        {"step": "Ingresos netos", "amount": float(curr["net_revenue"]), "type": "subtotal"},
        {"step": "Costo de ventas", "amount": float(-curr["cogs"]), "type": "negative"},
        {"step": "Ganancia bruta", "amount": float(curr["gross_profit"]), "type": "subtotal"},
        {"step": "Gastos y mermas", "amount": float(-curr["operating_expenses"]), "type": "negative"},
        {"step": "Ganancia operativa", "amount": float(curr["operating_profit"]), "type": "total"},
    ]

    daily_series = []
    for d_str in sorted(curr["daily_map"].keys()):
        d = curr["daily_map"][d_str]
        gp = q2(d["net_revenue"] - d["cogs"])
        op = q2(gp - d["operating_expenses"])
        daily_series.append(
            {
                "date": d_str,
                "net_revenue": float(q2(d["net_revenue"])),
                "cogs": float(q2(d["cogs"])),
                "gross_profit": float(gp),
                "operating_expenses": float(q2(d["operating_expenses"])),
                "operating_profit": float(op),
            }
        )

    store_profitability = []
    for st in sorted(
        curr["store_buckets"].values(),
        key=lambda x: x["gross_revenue"],
        reverse=True,
    ):
        s_net = q2(st["gross_revenue"] - st["discounts"] - st["returns"])
        s_gp = q2(s_net - st["cogs"])
        s_opex = q2(st["operating_expenses"] + st["shrinkage_cost"])
        s_op = q2(s_gp - s_opex)
        store_profitability.append(
            {
                "store_id": st["store_id"],
                "store_code": st["store_code"],
                "store_name": st["store_name"],
                "net_revenue": str(s_net),
                "cogs": str(q2(st["cogs"])),
                "gross_profit": str(s_gp),
                "gross_margin_pct": (
                    str(q2((s_gp / s_net) * HUNDRED)) if s_net > ZERO else None
                ),
                "operating_expenses": str(s_opex),
                "operating_profit": str(s_op),
                "operating_margin_pct": (
                    str(q2((s_op / s_net) * HUNDRED)) if s_net > ZERO else None
                ),
            }
        )

    expense_distribution = [
        {
            "category": e["category"],
            "label": e["label"],
            "amount": float(q2(e["amount"])),
            "count": e["count"],
        }
        for e in sorted(
            curr["expense_by_category"].values(),
            key=lambda x: x["amount"],
            reverse=True,
        )
    ]

    notes = [
        "La ganancia operativa se calcula antes de impuestos y gastos financieros; no equivale a utilidad neta tributaria.",
        "Las compras de inventario no se incluyen como gasto operativo para evitar doble contabilización con el costo de ventas (COGS).",
    ]
    if curr["estimated_cost_items"] > 0:
        notes.append(
            f"{curr['estimated_cost_items']} línea(s) sin costo histórico registrado se estimaron con el costo unitario vigente."
        )
    if curr["unknown_cost_items"] > 0:
        notes.append(
            f"{curr['unknown_cost_items']} línea(s) tienen costo desconocido ($0,00) y no se asumieron como costo cero."
        )
    if curr["has_manual_loss_expense"] and curr["shrinkage_cost"] > ZERO:
        notes.append(
            "Existen gastos manuales en categoría 'Pérdidas' y mermas de inventario en el mismo período; verifica que no correspondan al mismo evento."
        )

    return {
        "period": {
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "previous_from": prev_from.isoformat(),
            "previous_to": prev_to.isoformat(),
            "days": span_days,
        },
        "summary": {
            "gross_revenue": str(curr["gross_revenue"]),
            "discounts": str(curr["discounts"]),
            "returns": str(curr["returns"]),
            "net_revenue": str(curr["net_revenue"]),
            "cogs": str(curr["cogs"]),
            "gross_profit": str(curr["gross_profit"]),
            "gross_margin_pct": (
                str(curr["gross_margin_pct"])
                if curr["gross_margin_pct"] is not None
                else None
            ),
            "paid_expenses": str(curr["paid_expenses"]),
            "shrinkage_cost": str(curr["shrinkage_cost"]),
            "operating_expenses": str(curr["operating_expenses"]),
            "fixed_expenses": str(curr["fixed_expenses"]),
            "variable_expenses": str(curr["variable_expenses"]),
            "pending_expenses": str(curr["pending_expenses"]),
            "operating_profit": str(curr["operating_profit"]),
            "operating_margin_pct": (
                str(curr["operating_margin_pct"])
                if curr["operating_margin_pct"] is not None
                else None
            ),
            "units_sold": str(curr["units_sold"]),
            "variations": {
                "net_revenue_pct": pct_change(curr["net_revenue"], prev["net_revenue"]),
                "gross_profit_pct": pct_change(curr["gross_profit"], prev["gross_profit"]),
                "operating_expenses_pct": pct_change(
                    curr["operating_expenses"], prev["operating_expenses"]
                ),
                "operating_profit_pct": pct_change(
                    curr["operating_profit"], prev["operating_profit"]
                ),
            },
            "previous_period": {
                "net_revenue": str(prev["net_revenue"]),
                "gross_profit": str(prev["gross_profit"]),
                "operating_expenses": str(prev["operating_expenses"]),
                "operating_profit": str(prev["operating_profit"]),
            },
        },
        "charts": {
            "waterfall": waterfall,
            "daily_series": daily_series,
            "expense_distribution": expense_distribution,
            "store_profitability": store_profitability,
        },
        "notes": notes,
    }


def compute_break_even(store_ids: list[int], date_from: date, date_to: date) -> dict:
    """
    Calculadora de punto de equilibrio diferenciando margen bruto vs margen de contribución.
    Costos variables = COGS + gastos operativos variables + mermas.
    """
    core = _compute_period_core(store_ids, date_from, date_to)
    net_revenue = core["net_revenue"]
    fixed_costs = core["fixed_expenses"]
    other_variable_costs = q2(core["variable_expenses"] + core["shrinkage_cost"])
    total_variable_costs = q2(core["cogs"] + other_variable_costs)
    contribution_margin = q2(net_revenue - total_variable_costs)

    if net_revenue > ZERO:
        contribution_ratio = contribution_margin / net_revenue
        contribution_margin_pct = q2(contribution_ratio * HUNDRED)
    else:
        contribution_ratio = ZERO
        contribution_margin_pct = None

    achievable = contribution_ratio > ZERO and fixed_costs >= ZERO
    if achievable:
        break_even_revenue = q2(fixed_costs / contribution_ratio)
        gap = q2(max(ZERO, break_even_revenue - net_revenue))
        surplus = q2(max(ZERO, net_revenue - break_even_revenue))
        achievement_pct = (
            q1((net_revenue / break_even_revenue) * HUNDRED)
            if break_even_revenue > ZERO
            else Decimal("100.0")
        )
    else:
        break_even_revenue = None
        gap = None
        surplus = None
        achievement_pct = None

    span_days = max(1, (date_to - date_from).days + 1)
    daily_avg_rev = q2(net_revenue / Decimal(span_days)) if net_revenue > ZERO else ZERO
    monthly_projected_rev = q2(daily_avg_rev * Decimal("30"))

    scenarios = []
    if break_even_revenue is not None and contribution_ratio > ZERO:
        for label, factor in (
            ("Conservador (-15%)", Decimal("0.85")),
            ("Base (actual)", Decimal("1.00")),
            ("Optimista (+15%)", Decimal("1.15")),
            ("Meta (+30%)", Decimal("1.30")),
        ):
            s_rev = q2(net_revenue * factor)
            s_op = q2((s_rev * contribution_ratio) - fixed_costs)
            scenarios.append(
                {
                    "label": label,
                    "revenue": float(s_rev),
                    "operating_profit": float(s_op),
                    "covers_break_even": s_rev >= break_even_revenue,
                }
            )

    explanation = (
        "No existe un punto de equilibrio alcanzable bajo las condiciones actuales porque el margen de contribución es cero o negativo."
        if not achievable
        else (
            f"Con un margen de contribución del {contribution_margin_pct}%, necesitas generar "
            f"${break_even_revenue} en ventas netas para cubrir ${fixed_costs} en costos fijos."
        )
    )

    return {
        "period": {
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "days": span_days,
        },
        "achievable": achievable,
        "explanation": explanation,
        "metrics": {
            "net_revenue": str(net_revenue),
            "fixed_costs": str(fixed_costs),
            "cogs": str(core["cogs"]),
            "other_variable_costs": str(other_variable_costs),
            "total_variable_costs": str(total_variable_costs),
            "contribution_margin": str(contribution_margin),
            "contribution_margin_pct": (
                str(contribution_margin_pct)
                if contribution_margin_pct is not None
                else None
            ),
            "gross_margin_pct": (
                str(core["gross_margin_pct"])
                if core["gross_margin_pct"] is not None
                else None
            ),
            "break_even_revenue": (
                str(break_even_revenue) if break_even_revenue is not None else None
            ),
            "gap_to_break_even": str(gap) if gap is not None else None,
            "surplus_above_break_even": str(surplus) if surplus is not None else None,
            "achievement_pct": (
                str(achievement_pct) if achievement_pct is not None else None
            ),
            "monthly_projected_revenue": str(monthly_projected_rev),
        },
        "scenarios": scenarios,
    }


def compute_commercial_goals_progress(store_ids: list[int]) -> list[dict]:
    """Evalúa metas comerciales activas contra ventas reales de PostgreSQL."""
    today = timezone.localdate()
    goals = (
        CommercialGoal.objects.select_related("store")
        .filter(store_id__in=store_ids, is_active=True)
        .order_by("-end_date", "store__code")
    )
    rows = []
    for g in goals:
        sales_qs = Sale.objects.filter(
            store_id=g.store_id,
            status=Sale.Status.COMPLETED,
            sold_at__date__gte=g.start_date,
            sold_at__date__lte=g.end_date,
        )
        if g.metric == CommercialGoal.Metric.REVENUE:
            actual = sum((s.total for s in sales_qs), ZERO)
            returns = sum(
                (
                    r.total_refund
                    for r in SaleReturn.objects.filter(
                        store_id=g.store_id,
                        created_at__date__gte=g.start_date,
                        created_at__date__lte=g.end_date,
                    )
                ),
                ZERO,
            )
            actual = q2(actual - returns)
        elif g.metric == CommercialGoal.Metric.GROSS_PROFIT:
            items = SaleItem.objects.filter(sale__in=sales_qs)
            rev = sum((it.line_total for it in items), ZERO)
            cost = sum((q2(it.quantity * it.unit_cost) for it in items), ZERO)
            actual = q2(rev - cost)
        else:
            actual = q2(
                SaleItem.objects.filter(sale__in=sales_qs).aggregate(
                    u=Sum("quantity")
                )["u"]
                or ZERO
            )

        target = g.target_value
        pct = q1((actual / target) * HUNDRED) if target > ZERO else ZERO
        remaining = q2(max(ZERO, target - actual))

        total_days = max(1, (g.end_date - g.start_date).days + 1)
        elapsed_days = max(
            1, min(total_days, (min(today, g.end_date) - g.start_date).days + 1)
        )
        remaining_days = max(0, (g.end_date - today).days)
        required_daily_pace = (
            q2(remaining / Decimal(remaining_days)) if remaining_days > 0 else remaining
        )
        current_daily_pace = q2(actual / Decimal(elapsed_days))
        projected_final = q2(current_daily_pace * Decimal(total_days))

        rows.append(
            {
                "id": g.id,
                "store": g.store_id,
                "store_code": g.store.code,
                "store_name": g.store.name,
                "period_type": g.period_type,
                "period_label": g.get_period_type_display(),
                "metric": g.metric,
                "metric_label": g.get_metric_display(),
                "target_value": str(q2(target)),
                "actual_value": str(actual),
                "achievement_pct": str(pct),
                "remaining_value": str(remaining),
                "required_daily_pace": str(required_daily_pace),
                "projected_final_value": str(projected_final),
                "projected_will_meet": projected_final >= target,
                "start_date": g.start_date.isoformat(),
                "end_date": g.end_date.isoformat(),
                "disclaimer": "Proyección basada en ritmo actual; no garantiza cumplimiento final.",
            }
        )
    return rows


def sync_smart_alerts(store_ids: list[int]) -> dict:
    """
    Genera y actualiza alertas inteligentes deduplicadas mediante dedup_key.
    No duplica alertas ya existentes y marca como resueltas las que dejaron de aplicar
    si el usuario no las había resuelto aún.
    """
    today = timezone.localdate()
    settings_obj = SystemSettings.get_solo()
    enabled_cats = set(settings_obj.enabled_alert_categories or [])

    def is_enabled(alert_type: str) -> bool:
        return (not enabled_cats) or (alert_type in enabled_cats)

    active_keys: set[str] = set()
    created_count = 0
    updated_count = 0

    def upsert_alert(
        *,
        dedup_key: str,
        alert_type: str,
        priority: str,
        store_id: int | None,
        title: str,
        description: str,
        entity_type: str = "",
        entity_id: str = "",
        action_url: str = "",
        recommended_action: str = "",
    ):
        nonlocal created_count, updated_count
        if not is_enabled(alert_type):
            return
        active_keys.add(dedup_key)
        existing = SmartAlert.objects.filter(dedup_key=dedup_key).first()
        if existing:
            changed = (
                existing.priority != priority
                or existing.title != title
                or existing.description != description
                or existing.is_resolved
            )
            if changed:
                existing.priority = priority
                existing.title = title
                existing.description = description
                existing.recommended_action = recommended_action
                existing.action_url = action_url
                existing.is_resolved = False
                existing.resolved_at = None
                existing.save()
                updated_count += 1
        else:
            SmartAlert.objects.create(
                dedup_key=dedup_key,
                alert_type=alert_type,
                priority=priority,
                store_id=store_id,
                title=title,
                description=description,
                entity_type=entity_type,
                entity_id=entity_id,
                action_url=action_url,
                recommended_action=recommended_action,
            )
            created_count += 1

    # 1. Demanda, stockout, exceso y frescura de datos
    demand = DemandIntelligenceService(store_ids=store_ids).run(include_detail=False)
    if demand["meta"]["is_stale"]:
        upsert_alert(
            dedup_key="stale_data:global",
            alert_type=SmartAlert.AlertType.STALE_DATA,
            priority=SmartAlert.Priority.MEDIUM,
            store_id=store_ids[0] if len(store_ids) == 1 else None,
            title="Datos históricos desactualizados",
            description=demand["meta"]["freshness_warning"]
            or "Los registros más recientes tienen más de 7 días de antigüedad.",
            action_url="/demand",
            recommended_action="Registra ventas actuales en POS o selecciona una fecha de referencia histórica.",
        )

    for it in demand["items"]:
        sid = it["store_id"]
        pid = it["product_id"]
        cur_stock = Decimal(it["current_stock"])
        if cur_stock <= ZERO:
            upsert_alert(
                dedup_key=f"out_of_stock:{sid}:{pid}",
                alert_type=SmartAlert.AlertType.OUT_OF_STOCK,
                priority=SmartAlert.Priority.CRITICAL,
                store_id=sid,
                title=f"Stock agotado: {it['name']} ({it['store_code']})",
                description=f"{it['sku']} no tiene existencias disponibles en {it['store_name']}.",
                entity_type="Product",
                entity_id=str(pid),
                action_url="/demand",
                recommended_action="Generar orden de compra o revisar transferencia desde otra tienda.",
            )
        elif it["recommendation_status"] == "urgent_purchase":
            upsert_alert(
                dedup_key=f"stockout_risk:{sid}:{pid}",
                alert_type=SmartAlert.AlertType.STOCKOUT_RISK,
                priority=SmartAlert.Priority.HIGH,
                store_id=sid,
                title=f"Riesgo de agotamiento: {it['name']} ({it['store_code']})",
                description=it["recommendation_reason"],
                entity_type="Product",
                entity_id=str(pid),
                action_url="/demand",
                recommended_action=f"Reponer {it['recommended_purchase_qty']} {it['unit']}.",
            )
        elif it["recommendation_status"] == "excess_inventory":
            upsert_alert(
                dedup_key=f"excess_inventory:{sid}:{pid}",
                alert_type=SmartAlert.AlertType.EXCESS_INVENTORY,
                priority=SmartAlert.Priority.LOW,
                store_id=sid,
                title=f"Exceso de inventario: {it['name']} ({it['store_code']})",
                description=it["recommendation_reason"],
                entity_type="Product",
                entity_id=str(pid),
                action_url="/product-intelligence",
                recommended_action="Reducir compras, aplicar promoción o evaluar transferencia.",
            )
        if it["trend_direction"] == "up" and it["weekly_trend_pct"] is not None:
            if Decimal(it["weekly_trend_pct"]) >= Decimal("25.0"):
                upsert_alert(
                    dedup_key=f"rising_demand:{sid}:{pid}",
                    alert_type=SmartAlert.AlertType.RISING_DEMAND,
                    priority=SmartAlert.Priority.MEDIUM,
                    store_id=sid,
                    title=f"Demanda creciente: {it['name']} (+{it['weekly_trend_pct']}%)",
                    description=f"Incremento relevante en ventas recientes en {it['store_name']}.",
                    entity_type="Product",
                    entity_id=str(pid),
                    action_url="/demand",
                    recommended_action="Asegurar stock de seguridad y disponibilidad con el proveedor.",
                )

    # 2. Márgenes bajos y ventas por debajo del costo
    global_target = settings_obj.default_target_margin_pct
    for prod in Product.objects.select_related("category").filter(is_active=True):
        if prod.cost_price > ZERO and prod.sale_price > ZERO:
            if prod.sale_price < prod.cost_price:
                upsert_alert(
                    dedup_key=f"below_cost:{prod.id}",
                    alert_type=SmartAlert.AlertType.BELOW_COST,
                    priority=SmartAlert.Priority.CRITICAL,
                    store_id=None,
                    title=f"Venta bajo costo: {prod.sku} {prod.name}",
                    description=f"Precio (${prod.sale_price}) menor al costo (${prod.cost_price}).",
                    entity_type="Product",
                    entity_id=str(prod.id),
                    action_url="/product-intelligence",
                    recommended_action="Revisar precio de venta o costo en el simulador de precios.",
                )
            else:
                target = (
                    prod.target_gross_margin_pct
                    if prod.target_gross_margin_pct is not None
                    else (
                        prod.category.target_gross_margin_pct
                        if prod.category.target_gross_margin_pct is not None
                        else global_target
                    )
                )
                if prod.gross_margin_pct < target:
                    upsert_alert(
                        dedup_key=f"low_margin:{prod.id}",
                        alert_type=SmartAlert.AlertType.LOW_MARGIN,
                        priority=SmartAlert.Priority.MEDIUM,
                        store_id=None,
                        title=f"Margen bajo objetivo: {prod.name} ({prod.gross_margin_pct}%)",
                        description=f"El margen actual ({prod.gross_margin_pct}%) es menor al objetivo ({target}%).",
                        entity_type="Product",
                        entity_id=str(prod.id),
                        action_url="/product-intelligence",
                        recommended_action="Evaluar ajuste de precio o negociación con proveedor.",
                    )

    # 3. Lotes vencidos y próximos a vencer
    expiry_limit = today + timedelta(days=settings_obj.expiry_alert_days)
    lots = InventoryLot.objects.select_related("store", "product").filter(
        store_id__in=store_ids,
        is_active=True,
        available_quantity__gt=ZERO,
        expiration_date__isnull=False,
        expiration_date__lte=expiry_limit,
    )
    for lot in lots:
        if lot.expiration_date < today:
            upsert_alert(
                dedup_key=f"expired_lot:{lot.id}",
                alert_type=SmartAlert.AlertType.EXPIRED_LOT,
                priority=SmartAlert.Priority.CRITICAL,
                store_id=lot.store_id,
                title=f"Lote vencido: {lot.product.name} ({lot.lot_number})",
                description=f"Venció el {lot.expiration_date.isoformat()} con {lot.available_quantity} unidades en {lot.store.code}.",
                entity_type="InventoryLot",
                entity_id=str(lot.id),
                action_url="/advanced-inventory",
                recommended_action="Retirar de venta y registrar merma por caducidad.",
            )
        else:
            days_left = (lot.expiration_date - today).days
            upsert_alert(
                dedup_key=f"expiring_soon:{lot.id}",
                alert_type=SmartAlert.AlertType.EXPIRING_SOON,
                priority=SmartAlert.Priority.HIGH,
                store_id=lot.store_id,
                title=f"Próximo a vencer ({days_left}d): {lot.product.name}",
                description=f"Lote {lot.lot_number} vence el {lot.expiration_date.isoformat()} ({lot.available_quantity} u.).",
                entity_type="InventoryLot",
                entity_id=str(lot.id),
                action_url="/advanced-inventory",
                recommended_action="Priorizar salida FEFO o aplicar promoción de liquidación.",
            )

    # 4. Órdenes de compra retrasadas
    delayed_orders = PurchaseOrder.objects.select_related("store", "supplier").filter(
        store_id__in=store_ids,
        status__in=[
            PurchaseOrder.Status.CONFIRMED,
            PurchaseOrder.Status.SENT,
            PurchaseOrder.Status.PARTIALLY_RECEIVED,
        ],
        expected_delivery_date__lt=today,
    )
    for po in delayed_orders:
        delay = (today - po.expected_delivery_date).days
        upsert_alert(
            dedup_key=f"delayed_order:{po.id}",
            alert_type=SmartAlert.AlertType.DELAYED_ORDER,
            priority=SmartAlert.Priority.HIGH,
            store_id=po.store_id,
            title=f"Orden retrasada ({delay}d): {po.order_number}",
            description=f"Proveedor {po.supplier.name} tenía entrega estimada el {po.expected_delivery_date.isoformat()}.",
            entity_type="PurchaseOrder",
            entity_id=str(po.id),
            action_url="/purchases",
            recommended_action="Contactar al proveedor y confirmar nueva fecha de recepción.",
        )

    # 5. Gastos pendientes
    for exp in Expense.objects.select_related("store").filter(
        store_id__in=store_ids, status=Expense.Status.PENDING
    )[:25]:
        upsert_alert(
            dedup_key=f"pending_expense:{exp.id}",
            alert_type=SmartAlert.AlertType.PENDING_EXPENSE,
            priority=SmartAlert.Priority.MEDIUM,
            store_id=exp.store_id,
            title=f"Gasto pendiente: {exp.description} (${exp.amount})",
            description=f"{exp.get_category_display()} en {exp.store.code} con fecha {exp.expense_date.isoformat()}.",
            entity_type="Expense",
            entity_id=str(exp.id),
            action_url="/expenses",
            recommended_action="Confirmar pago o actualizar fecha en el módulo de Gastos.",
        )

    # 6. Diferencias de caja recientes (últimos 7 días)
    for cs in CashRegisterSession.objects.select_related("store").filter(
        store_id__in=store_ids,
        status=CashRegisterSession.Status.CLOSED,
        closed_at__date__gte=today - timedelta(days=7),
    ).exclude(difference=ZERO)[:10]:
        if cs.difference is not None and abs(cs.difference) >= Decimal("1.00"):
            upsert_alert(
                dedup_key=f"cash_diff:{cs.id}",
                alert_type=SmartAlert.AlertType.CASH_DIFFERENCE,
                priority=SmartAlert.Priority.HIGH,
                store_id=cs.store_id,
                title=f"Diferencia de caja #{cs.id} ({cs.store.code}): ${cs.difference}",
                description=f"Arqueo cerrado con diferencia de ${cs.difference} USD.",
                entity_type="CashRegisterSession",
                entity_id=str(cs.id),
                action_url="/cash-register",
                recommended_action="Revisar movimientos de caja y tickets en efectivo del turno.",
            )

    # 7. Aumento reciente de costos de proveedores (últimos 30 días)
    for hist in SupplierCostHistory.objects.select_related("supplier", "product").filter(
        created_at__date__gte=today - timedelta(days=30),
        new_cost__gt=F("old_cost"),
    )[:15]:
        if hist.old_cost > ZERO:
            pct = q1(((hist.new_cost - hist.old_cost) / hist.old_cost) * HUNDRED)
            if pct >= Decimal("5.0"):
                upsert_alert(
                    dedup_key=f"supplier_cost_up:{hist.id}",
                    alert_type=SmartAlert.AlertType.SUPPLIER_COST_UP,
                    priority=SmartAlert.Priority.MEDIUM,
                    store_id=None,
                    title=f"Alza de costo (+{pct}%): {hist.product.name}",
                    description=f"{hist.supplier.name} subió el costo de ${hist.old_cost} a ${hist.new_cost}.",
                    entity_type="Product",
                    entity_id=str(hist.product_id),
                    action_url="/purchases",
                    recommended_action="Comparar proveedores alternativos o revisar margen objetivo.",
                )

    # 8. Respaldo pendiente (> 7 días sin respaldo exitoso)
    last_ok_backup = (
        BackupRecord.objects.filter(status=BackupRecord.Status.SUCCESS)
        .order_by("-created_at")
        .first()
    )
    if (
        last_ok_backup is None
        or (today - timezone.localtime(last_ok_backup.created_at).date()).days > 7
    ):
        upsert_alert(
            dedup_key="backup_pending:global",
            alert_type=SmartAlert.AlertType.BACKUP_PENDING,
            priority=SmartAlert.Priority.MEDIUM,
            store_id=None,
            title="Respaldo de base de datos pendiente",
            description=(
                "No se registra un respaldo exitoso en los últimos 7 días."
                if last_ok_backup
                else "Aún no se ha registrado ningún respaldo de PostgreSQL."
            ),
            action_url="/security-backups",
            recommended_action="Ejecutar el comando de respaldo seguro de PostgreSQL.",
        )

    return {
        "created": created_count,
        "updated": updated_count,
        "active_evaluated": len(active_keys),
    }
