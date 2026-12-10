"""
Servicios de Inteligencia de Productos y Comparativa Multitienda (V3.0):
- Clasificación ABC (Pareto por ingresos, ganancia bruta o unidades).
- Clasificación XYZ (estabilidad estadística por CV) + Matriz ABC-XYZ 3x3.
- Inventario estancado (7/15/30/60/90d) diferenciando agotado, nuevo y sin datos.
- Productos comprados juntos (Market Basket: soporte, confianza, lift SOLO sobre tickets POS).
- Mapa de calor comercial día × hora (America/Guayaquil, SOLO sobre tickets POS con hora real).
- Optimización de márgenes y precios objetivo.
- Sugerencias de transferencia entre tiendas integradas con demanda.
- Resumen ejecutivo determinista basado en reglas.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations
from statistics import stdev

from django.db.models import Sum
from django.utils import timezone

from analytics.forecasting import DemandIntelligenceService, q1, q2, q4, to_dec
from inventory.models import InventoryMovement, StoreStock
from products.models import Product
from purchasing.models import SupplierCostHistory
from sales.models import Sale, SaleItem
from stores.models import SystemSettings

ZERO = Decimal("0.00")
HUNDRED = Decimal("100")

WEEKDAY_NAMES_ES = [
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
]


def compute_abc_xyz(
    *,
    store_ids: list[int],
    date_from: date,
    date_to: date,
    metric: str = "revenue",
    a_threshold: Decimal | None = None,
    b_threshold: Decimal | None = None,
    x_cv: Decimal | None = None,
    y_cv: Decimal | None = None,
) -> dict:
    """Clasificación ABC por contribución acumulada + XYZ por CV diario."""
    settings_obj = SystemSettings.get_solo()
    a_lim = a_threshold if a_threshold is not None else settings_obj.abc_a_threshold_pct
    b_lim = b_threshold if b_threshold is not None else settings_obj.abc_b_threshold_pct
    x_lim = x_cv if x_cv is not None else settings_obj.xyz_x_cv_threshold
    y_lim = y_cv if y_cv is not None else settings_obj.xyz_y_cv_threshold

    items_qs = SaleItem.objects.select_related(
        "sale", "product", "product__category"
    ).filter(
        sale__store_id__in=store_ids,
        sale__status=Sale.Status.COMPLETED,
        sale__sold_at__date__gte=date_from,
        sale__sold_at__date__lte=date_to,
    )

    prod_map: dict[int, dict] = {}
    daily_qty_by_prod: dict[int, dict[date, Decimal]] = defaultdict(
        lambda: defaultdict(lambda: ZERO)
    )
    store_observed_days: set[date] = set()

    for it in items_qs:
        d = timezone.localtime(it.sale.sold_at).date()
        store_observed_days.add(d)
        daily_qty_by_prod[it.product_id][d] += it.quantity
        entry = prod_map.setdefault(
            it.product_id,
            {
                "product_id": it.product_id,
                "sku": it.product.sku,
                "name": it.product.name,
                "category_name": it.product.category.name,
                "revenue": ZERO,
                "cogs": ZERO,
                "units": ZERO,
            },
        )
        entry["revenue"] += it.line_total
        entry["cogs"] += q2(it.quantity * it.unit_cost)
        entry["units"] += it.quantity

    # Evaluar contribución por métrica elegida
    rows = []
    positive_total = ZERO
    for pid, e in prod_map.items():
        gp = q2(e["revenue"] - e["cogs"])
        val = (
            e["revenue"]
            if metric == "revenue"
            else (gp if metric == "gross_profit" else e["units"])
        )
        if val > ZERO:
            positive_total += val
        rows.append(
            {
                "product_id": pid,
                "sku": e["sku"],
                "name": e["name"],
                "category_name": e["category_name"],
                "revenue": q2(e["revenue"]),
                "gross_profit": gp,
                "units": q2(e["units"]),
                "metric_value": q2(val),
            }
        )

    rows.sort(key=lambda r: r["metric_value"], reverse=True)

    # Clasificación ABC por contribución acumulada + XYZ por CV cuando existen >=7 días observados
    cumulative = ZERO
    category_profit: dict[str, dict] = {}
    abc_counts = {"A": 0, "B": 0, "C": 0, "N": 0}
    xyz_counts = {"X": 0, "Y": 0, "Z": 0, "I": 0}
    matrix_cells: dict[str, dict] = {}

    strategy_map = {
        "AX": ("Prioridad máxima", "Mantener disponibilidad continua con reposición frecuente y bajo riesgo."),
        "AY": ("Control estrecho", "Ajustar stock de seguridad según estacionalidad y monitorear semanalmente."),
        "AZ": ("Alto impacto e irregular", "Revisar tendencias antes de comprar; evitar quiebres sin sobrestock."),
        "BX": ("Reposición estándar", "Automatizar sugerencias periódicas con stock de seguridad moderado."),
        "BY": ("Seguimiento periódico", "Revisar cobertura semanal y validar cambios de rotación."),
        "BZ": ("Compra bajo demanda", "Limitar inventario en bodega y ajustar compras según rotación reciente."),
        "CX": ("Simplificar compra", "Pedir en lotes prácticos de baja frecuencia con control mínimo."),
        "CY": ("Vigilar capital", "Evitar compras excesivas; revisar rotación mensual."),
        "CZ": ("Evaluar surtido", "Candidato a promociones, reducción de stock o revisión de continuidad."),
    }

    enriched = []
    for r in rows:
        val = r["metric_value"]
        if val <= ZERO or positive_total <= ZERO:
            share_pct = ZERO
            cum_pct = HUNDRED if positive_total > ZERO else ZERO
            abc_class = "C" if val == ZERO else "N"  # N = contribución negativa
        else:
            prev_cum_pct = (cumulative / positive_total) * HUNDRED
            cumulative += val
            share_pct = q2((val / positive_total) * HUNDRED)
            cum_pct = q2((cumulative / positive_total) * HUNDRED)
            if prev_cum_pct < a_lim:
                abc_class = "A"
            elif prev_cum_pct < b_lim:
                abc_class = "B"
            else:
                abc_class = "C"

        # XYZ sobre días con actividad comercial de la tienda
        prod_days = daily_qty_by_prod[r["product_id"]]
        obs_vals = [float(prod_days.get(d, ZERO)) for d in sorted(store_observed_days)]
        active_days = sum(1 for v in obs_vals if v > 0)
        if len(obs_vals) < 7 or active_days < 4:
            xyz_class = "I"  # Insuficiente historial para predecibilidad
            cv_val = None
        else:
            mean_v = sum(obs_vals) / len(obs_vals)
            sd_v = stdev(obs_vals) if len(obs_vals) >= 2 else 0.0
            cv_dec = q2(to_dec(sd_v / mean_v)) if mean_v > 0 else None
            cv_val = str(cv_dec) if cv_dec is not None else None
            if cv_dec is None:
                xyz_class = "I"
            elif cv_dec <= x_lim:
                xyz_class = "X"
            elif cv_dec <= y_lim:
                xyz_class = "Y"
            else:
                xyz_class = "Z"

        abc_counts[abc_class] = abc_counts.get(abc_class, 0) + 1
        xyz_counts[xyz_class] = xyz_counts.get(xyz_class, 0) + 1

        if abc_class in ("A", "B", "C") and xyz_class in ("X", "Y", "Z"):
            cell_key = f"{abc_class}{xyz_class}"
            risk_label, strat = strategy_map[cell_key]
            cell = matrix_cells.setdefault(
                cell_key,
                {
                    "cell": cell_key,
                    "abc": abc_class,
                    "xyz": xyz_class,
                    "count": 0,
                    "contribution": ZERO,
                    "risk": risk_label,
                    "strategy": strat,
                },
            )
            cell["count"] += 1
            cell["contribution"] += max(ZERO, r["metric_value"])

        cat = category_profit.setdefault(
            r["category_name"],
            {"category": r["category_name"], "revenue": ZERO, "gross_profit": ZERO, "units": ZERO},
        )
        cat["revenue"] += r["revenue"]
        cat["gross_profit"] += r["gross_profit"]
        cat["units"] += r["units"]

        enriched.append(
            {
                "product_id": r["product_id"],
                "sku": r["sku"],
                "name": r["name"],
                "category_name": r["category_name"],
                "revenue": str(r["revenue"]),
                "gross_profit": str(r["gross_profit"]),
                "units": str(r["units"]),
                "metric_value": str(r["metric_value"]),
                "share_pct": str(share_pct),
                "cumulative_pct": str(cum_pct),
                "abc_class": abc_class,
                "xyz_class": xyz_class,
                "cv": cv_val,
                "active_days": active_days,
                "matrix_cell": f"{abc_class}{xyz_class}" if xyz_class != "I" else f"{abc_class}?",
            }
        )

    # Completar las 9 celdas estándar A/B/C x X/Y/Z
    matrix = []
    for a in ("A", "B", "C"):
        for x in ("X", "Y", "Z"):
            k = f"{a}{x}"
            if k in matrix_cells:
                c = matrix_cells[k]
                matrix.append({**c, "contribution": str(q2(c["contribution"]))})
            else:
                risk_label, strat = strategy_map[k]
                matrix.append(
                    {
                        "cell": k,
                        "abc": a,
                        "xyz": x,
                        "count": 0,
                        "contribution": "0.00",
                        "risk": risk_label,
                        "strategy": strat,
                    }
                )

    return {
        "config": {
            "metric": metric,
            "a_threshold_pct": str(a_lim),
            "b_threshold_pct": str(b_lim),
            "x_cv_threshold": str(x_lim),
            "y_cv_threshold": str(y_lim),
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "observed_store_days": len(store_observed_days),
        },
        "abc_summary": [
            {
                "group": "A",
                "count": abc_counts["A"],
                "recommendation": "Productos clave (~80% del valor): priorizar stock continuo, seguimiento semanal y control de margen.",
            },
            {
                "group": "B",
                "count": abc_counts["B"],
                "recommendation": "Contribución intermedia (~15%): equilibrar cobertura y rotación, evaluar oportunidades de crecer a grupo A.",
            },
            {
                "group": "C",
                "count": abc_counts["C"],
                "recommendation": "Baja contribución (~5%): evitar inmovilizar capital, simplificar pedidos o evaluar surtido.",
            },
            {
                "group": "N",
                "count": abc_counts["N"],
                "recommendation": "Contribución negativa (margen negativo): corregir precios o costos urgentemente.",
            },
        ],
        "xyz_summary": xyz_counts,
        "matrix": matrix,
        "category_profitability": [
            {
                "category": v["category"],
                "revenue": float(q2(v["revenue"])),
                "gross_profit": float(q2(v["gross_profit"])),
                "units": float(q2(v["units"])),
            }
            for v in sorted(category_profit.values(), key=lambda x: x["revenue"], reverse=True)
        ],
        "items": enriched,
    }


def compute_stagnant_inventory(*, store_ids: list[int], days: int = 30) -> dict:
    """Detecta inventario estancado diferenciando agotado, nuevo y falta de datos."""
    days = days if days in (7, 15, 30, 60, 90) else 30
    today = timezone.localdate()

    # Última fecha con datos reales en las tiendas para no confundir falta de registros con falta de demanda
    latest_sale = (
        Sale.objects.filter(
            store_id__in=store_ids, status=Sale.Status.COMPLETED
        )
        .order_by("-sold_at")
        .first()
    )
    ref_date = timezone.localtime(latest_sale.sold_at).date() if latest_sale else today
    window_start = ref_date - timedelta(days=days - 1)

    sales_items = SaleItem.objects.select_related("sale").filter(
        sale__store_id__in=store_ids,
        sale__status=Sale.Status.COMPLETED,
    )
    last_sale_by_pair: dict[tuple[int, int], date] = {}
    window_qty_by_pair: dict[tuple[int, int], Decimal] = defaultdict(lambda: ZERO)
    prev_window_qty_by_pair: dict[tuple[int, int], Decimal] = defaultdict(lambda: ZERO)
    prev_start = window_start - timedelta(days=days)

    for it in sales_items.iterator():
        d = timezone.localtime(it.sale.sold_at).date()
        pair = (it.sale.store_id, it.product_id)
        if pair not in last_sale_by_pair or d > last_sale_by_pair[pair]:
            last_sale_by_pair[pair] = d
        if window_start <= d <= ref_date:
            window_qty_by_pair[pair] += it.quantity
        elif prev_start <= d < window_start:
            prev_window_qty_by_pair[pair] += it.quantity

    stocks = StoreStock.objects.select_related(
        "store", "product", "product__category"
    ).filter(store_id__in=store_ids, product__is_active=True)

    rows = []
    total_immobilized = ZERO
    counts = {
        "no_demand": 0,
        "slow_moving": 0,
        "out_of_stock": 0,
        "new_product": 0,
        "insufficient_info": 0,
    }

    for st in stocks:
        pair = (st.store_id, st.product_id)
        last_d = last_sale_by_pair.get(pair)
        days_since = (ref_date - last_d).days if last_d else None
        win_qty = window_qty_by_pair[pair]
        prev_qty = prev_window_qty_by_pair[pair]
        inv_value = (
            q2(st.quantity * st.product.cost_price)
            if (st.quantity > ZERO and st.product.cost_price > ZERO)
            else None
        )
        avg_daily = q2(win_qty / Decimal(days)) if win_qty > ZERO else ZERO
        coverage_days = (
            q1(st.quantity / avg_daily) if (avg_daily > ZERO and st.quantity > ZERO) else None
        )
        turnover = (
            q2(win_qty / st.quantity) if (st.quantity > ZERO and win_qty > ZERO) else ZERO
        )
        created_days = (today - timezone.localtime(st.product.created_at).date()).days

        # Clasificación cuidadosa
        if st.quantity <= ZERO:
            classification = "out_of_stock"
            class_label = "Agotado"
            suggestion = "No es estancamiento; evaluar reposición si tiene demanda histórica."
        elif latest_sale is None:
            classification = "insufficient_info"
            class_label = "Sin información suficiente"
            suggestion = "Aún no existen ventas registradas en la tienda para evaluar rotación."
        elif last_d is None and created_days <= min(14, days):
            classification = "new_product"
            class_label = "Producto nuevo"
            suggestion = "Producto incorporado recientemente; dar seguimiento a su adopción inicial."
        elif win_qty == ZERO:
            classification = "no_demand"
            class_label = "Sin ventas en el período"
            suggestion = "Suspender compras, aplicar promoción, revisar precio o transferir a otra tienda."
        elif (coverage_days is not None and coverage_days > Decimal(days * 2)) or (
            prev_qty > ZERO and win_qty < prev_qty * Decimal("0.60")
        ):
            classification = "slow_moving"
            class_label = "Rotación reducida / exceso"
            suggestion = "Reducir compras futuras, evaluar descuento promocional o transferencia entre tiendas."
        else:
            continue

        counts[classification] += 1
        if classification in ("no_demand", "slow_moving") and inv_value is not None:
            total_immobilized += inv_value

        rows.append(
            {
                "store_id": st.store_id,
                "store_code": st.store.code,
                "store_name": st.store.name,
                "product_id": st.product_id,
                "sku": st.product.sku,
                "name": st.product.name,
                "category_name": st.product.category.name,
                "current_stock": str(q2(st.quantity)),
                "window_units_sold": str(q2(win_qty)),
                "days_since_last_sale": days_since,
                "last_sale_date": last_d.isoformat() if last_d else None,
                "inventory_value": str(inv_value) if inv_value is not None else None,
                "turnover": str(turnover),
                "coverage_days": str(coverage_days) if coverage_days is not None else None,
                "classification": classification,
                "classification_label": class_label,
                "suggestion": suggestion,
            }
        )

    rows.sort(
        key=lambda r: (
            Decimal(r["inventory_value"]) if r["inventory_value"] is not None else Decimal("-1")
        ),
        reverse=True,
    )

    return {
        "days": days,
        "reference_date": ref_date.isoformat(),
        "total_immobilized_capital": str(q2(total_immobilized)),
        "counts": counts,
        "items": rows,
    }


def compute_market_basket(
    *,
    store_ids: list[int],
    date_from: date | None = None,
    date_to: date | None = None,
    min_support_pct: Decimal = Decimal("2.0"),
    min_confidence_pct: Decimal = Decimal("15.0"),
) -> dict:
    """
    Análisis de productos comprados juntos usando EXCLUSIVAMENTE tickets reales del POS.
    Nunca utiliza movimientos agregados de Excel.
    """
    qs = Sale.objects.filter(
        store_id__in=store_ids,
        source=Sale.Source.POS,
        status=Sale.Status.COMPLETED,
    ).prefetch_related("items__product")
    if date_from:
        qs = qs.filter(sold_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(sold_at__date__lte=date_to)

    baskets: list[set[int]] = []
    prod_meta: dict[int, tuple[str, str]] = {}
    for sale in qs:
        pids = set()
        for it in sale.items.all():
            pids.add(it.product_id)
            prod_meta[it.product_id] = (it.product.sku, it.product.name)
        if pids:
            baskets.append(pids)

    total_tx = len(baskets)
    if total_tx < 5:
        return {
            "transactions_used": total_tx,
            "evidence_level": "insufficient",
            "explanation": (
                f"Actualmente existen {total_tx} ticket(s) individuales del POS en el rango seleccionado. "
                "Se requieren al menos 5 tickets reales con múltiples productos para calcular asociaciones fiables "
                "(los registros agregados del Excel histórico no representan tickets individuales y se excluyen)."
            ),
            "pairs": [],
        }

    item_counts: dict[int, int] = defaultdict(int)
    pair_counts: dict[tuple[int, int], int] = defaultdict(int)
    for b in baskets:
        for pid in b:
            item_counts[pid] += 1
        if len(b) >= 2:
            for a, c in combinations(sorted(b), 2):
                pair_counts[(a, c)] += 1

    rules = []
    for (a, b), count_ab in pair_counts.items():
        if count_ab < 2:
            continue
        support = (Decimal(count_ab) / Decimal(total_tx)) * HUNDRED
        if support < min_support_pct:
            continue
        conf_a_to_b = (Decimal(count_ab) / Decimal(item_counts[a])) * HUNDRED
        conf_b_to_a = (Decimal(count_ab) / Decimal(item_counts[b])) * HUNDRED
        best_conf = max(conf_a_to_b, conf_b_to_a)
        if best_conf < min_confidence_pct:
            continue
        prob_a = Decimal(item_counts[a]) / Decimal(total_tx)
        prob_b = Decimal(item_counts[b]) / Decimal(total_tx)
        prob_ab = Decimal(count_ab) / Decimal(total_tx)
        lift = q2(prob_ab / (prob_a * prob_b)) if (prob_a * prob_b) > ZERO else ZERO

        sku_a, name_a = prod_meta[a]
        sku_b, name_b = prod_meta[b]
        rules.append(
            {
                "product_a_id": a,
                "product_a_sku": sku_a,
                "product_a_name": name_a,
                "product_b_id": b,
                "product_b_sku": sku_b,
                "product_b_name": name_b,
                "co_occurrences": count_ab,
                "support_pct": str(q2(support)),
                "confidence_pct": str(q1(best_conf)),
                "lift": str(lift),
                "suggestion": (
                    f"Evaluar combo o exhibición conjunta entre {name_a} y {name_b}."
                    if lift >= Decimal("1.10")
                    else f"Aparecen juntos frecuentemente ({count_ab} tickets)."
                ),
            }
        )

    rules.sort(key=lambda r: (Decimal(r["lift"]), r["co_occurrences"]), reverse=True)
    evidence = "high" if total_tx >= 100 else ("medium" if total_tx >= 30 else "low")
    return {
        "transactions_used": total_tx,
        "evidence_level": evidence,
        "explanation": (
            f"Análisis calculado exclusivamente sobre {total_tx} tickets individuales reales del POS."
        ),
        "pairs": rules[:30],
    }


def compute_sales_heatmap(
    *,
    store_ids: list[int],
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    """
    Mapa de calor día de la semana × hora (America/Guayaquil).
    Utiliza EXCLUSIVAMENTE tickets POS con hora real (no inventa horas de registros Excel).
    """
    qs = Sale.objects.filter(
        store_id__in=store_ids,
        source=Sale.Source.POS,
        status=Sale.Status.COMPLETED,
    ).prefetch_related("items")
    if date_from:
        qs = qs.filter(sold_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(sold_at__date__lte=date_to)

    grid: dict[tuple[int, int], dict] = {}
    day_totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
    hour_totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
    tx_count = 0

    for sale in qs:
        tx_count += 1
        local_dt = timezone.localtime(sale.sold_at)
        dow = local_dt.weekday()
        hr = local_dt.hour
        cell = grid.setdefault(
            (dow, hr),
            {"transactions": 0, "revenue": ZERO, "units": ZERO, "gross_profit": ZERO},
        )
        cell["transactions"] += 1
        cell["revenue"] += sale.total
        cogs = ZERO
        for it in sale.items.all():
            cell["units"] += it.quantity
            cogs += q2(it.quantity * it.unit_cost)
        cell["gross_profit"] += q2(sale.total - cogs)
        day_totals[dow] += sale.total
        hour_totals[hr] += sale.total

    if tx_count == 0:
        return {
            "transactions_used": 0,
            "has_data": False,
            "explanation": (
                "No existen tickets POS con hora registrada en el período seleccionado. "
                "Los registros importados del Excel solo contienen fecha diaria y no se inventan horarios."
            ),
            "peak_day": None,
            "peak_hour": None,
            "quiet_hour": None,
            "recommendations": [],
            "cells": [],
        }

    peak_dow = max(day_totals.items(), key=lambda x: x[1])[0]
    peak_hr = max(hour_totals.items(), key=lambda x: x[1])[0]
    quiet_hr = min(hour_totals.items(), key=lambda x: x[1])[0]

    cells = []
    for dow in range(7):
        for hr in range(6, 23):
            c = grid.get((dow, hr))
            cells.append(
                {
                    "weekday": dow,
                    "weekday_label": WEEKDAY_NAMES_ES[dow],
                    "hour": hr,
                    "hour_label": f"{hr:02d}:00",
                    "transactions": c["transactions"] if c else 0,
                    "revenue": float(q2(c["revenue"])) if c else 0.0,
                    "units": float(q2(c["units"])) if c else 0.0,
                    "gross_profit": float(q2(c["gross_profit"])) if c else 0.0,
                }
            )

    return {
        "transactions_used": tx_count,
        "has_data": True,
        "explanation": f"Distribución horaria real (America/Guayaquil) sobre {tx_count} ticket(s) POS.",
        "peak_day": WEEKDAY_NAMES_ES[peak_dow],
        "peak_hour": f"{peak_hr:02d}:00 - {peak_hr + 1:02d}:00",
        "quiet_hour": f"{quiet_hr:02d}:00 - {quiet_hr + 1:02d}:00",
        "recommendations": [
            f"Reforzar caja y reposición previa al horario pico ({peak_hr:02d}:00) y los días {WEEKDAY_NAMES_ES[peak_dow]}.",
            f"Aprovechar la franja más tranquila ({quiet_hr:02d}:00) para conteos físicos, recepción de proveedores y limpieza.",
        ],
        "cells": cells,
    }


def compute_margin_optimization(store_ids: list[int]) -> dict:
    """Detecta oportunidades y riesgos de rentabilidad con precio sugerido según margen objetivo."""
    settings_obj = SystemSettings.get_solo()
    global_target = settings_obj.default_target_margin_pct

    # Volumen vendido últimos 30 días respecto a último dato
    latest = (
        Sale.objects.filter(store_id__in=store_ids, status=Sale.Status.COMPLETED)
        .order_by("-sold_at")
        .first()
    )
    ref_d = timezone.localtime(latest.sold_at).date() if latest else timezone.localdate()
    win_start = ref_d - timedelta(days=29)

    vol_qs = (
        SaleItem.objects.filter(
            sale__store_id__in=store_ids,
            sale__status=Sale.Status.COMPLETED,
            sale__sold_at__date__gte=win_start,
            sale__sold_at__date__lte=ref_d,
        )
        .values("product_id")
        .annotate(units=Sum("quantity"))
    )
    vol_map = {r["product_id"]: r["units"] for r in vol_qs}
    median_vol = (
        sorted(vol_map.values())[len(vol_map) // 2] if vol_map else Decimal("0")
    )

    recent_cost_ups = set(
        SupplierCostHistory.objects.filter(
            created_at__date__gte=timezone.localdate() - timedelta(days=30),
            new_cost__gt=0,
        ).values_list("product_id", flat=True)
    )

    rows = []
    counts = {
        "below_cost": 0,
        "zero_margin": 0,
        "below_target": 0,
        "high_demand_low_margin": 0,
        "low_demand_high_margin": 0,
        "cost_increased": 0,
    }

    for prod in Product.objects.select_related("category").filter(is_active=True):
        target = (
            prod.target_gross_margin_pct
            if prod.target_gross_margin_pct is not None
            else (
                prod.category.target_gross_margin_pct
                if prod.category.target_gross_margin_pct is not None
                else global_target
            )
        )
        cost = prod.cost_price
        price = prod.sale_price
        margin = prod.gross_margin_pct
        units_30d = vol_map.get(prod.id, ZERO)

        # Precio objetivo = costo / (1 - margen objetivo)
        denom = Decimal("1") - (target / HUNDRED)
        suggested_price = (
            q2(cost / denom) if (cost > ZERO and denom > ZERO) else None
        )

        flags: list[str] = []
        if cost > ZERO and price < cost:
            flags.append("below_cost")
            counts["below_cost"] += 1
        elif cost > ZERO and price == cost:
            flags.append("zero_margin")
            counts["zero_margin"] += 1
        elif cost > ZERO and margin < target:
            flags.append("below_target")
            counts["below_target"] += 1

        if units_30d > median_vol and cost > ZERO and margin < target:
            flags.append("high_demand_low_margin")
            counts["high_demand_low_margin"] += 1
        elif units_30d <= median_vol and cost > ZERO and margin >= target + Decimal("10"):
            flags.append("low_demand_high_margin")
            counts["low_demand_high_margin"] += 1

        if prod.id in recent_cost_ups:
            flags.append("cost_increased")
            counts["cost_increased"] += 1

        if "below_cost" in flags:
            rec_txt = f"Precio (${price}) inferior al costo (${cost}). Se sugiere ajustar al menos a ${suggested_price} para alcanzar {target}% de margen."
        elif "zero_margin" in flags:
            rec_txt = f"Margen 0%: el precio iguala al costo. Precio objetivo sugerido: ${suggested_price} ({target}% margen)."
        elif "below_target" in flags:
            rec_txt = f"Margen actual ({margin}%) por debajo del objetivo ({target}%). Precio objetivo de referencia: ${suggested_price}."
        else:
            rec_txt = "Margen alineado con el objetivo configurado."

        rows.append(
            {
                "product_id": prod.id,
                "sku": prod.sku,
                "name": prod.name,
                "category_name": prod.category.name,
                "cost_price": str(q4(cost)),
                "sale_price": str(q4(price)),
                "gross_margin_pct": str(margin),
                "markup_pct": str(prod.markup_pct),
                "target_margin_pct": str(target),
                "suggested_price": str(suggested_price) if suggested_price is not None else None,
                "units_30d": str(q2(units_30d)),
                "flags": flags,
                "recommendation": rec_txt,
            }
        )

    rows.sort(
        key=lambda r: (
            0 if "below_cost" in r["flags"] else (1 if "zero_margin" in r["flags"] else (2 if "below_target" in r["flags"] else 3)),
            Decimal(r["gross_margin_pct"]),
        )
    )

    return {
        "global_target_margin_pct": str(global_target),
        "counts": counts,
        "disclaimer": "Un precio sugerido responde a una meta de margen y no garantiza que el volumen de demanda se mantenga constante.",
        "items": rows,
    }


def compute_transfer_suggestions(store_ids: list[int]) -> list[dict]:
    """
    Sugiere transferencias entre tiendas cuando una tienda tiene exceso de inventario
    y otra necesita reposición urgente/recomendada del mismo producto.
    No ejecuta transferencias automáticamente.
    """
    if len(store_ids) < 2:
        return []
    demand = DemandIntelligenceService(store_ids=store_ids).run(include_detail=False)
    by_prod: dict[int, list[dict]] = defaultdict(list)
    for it in demand["items"]:
        by_prod[it["product_id"]].append(it)

    suggestions = []
    for pid, store_rows in by_prod.items():
        donors = [
            r
            for r in store_rows
            if r["recommendation_status"] == "excess_inventory"
            and Decimal(r["current_stock"]) > ZERO
        ]
        receivers = [
            r
            for r in store_rows
            if r["needs_restock"]
            and r["recommended_purchase_qty"] is not None
            and Decimal(r["recommended_purchase_qty"]) > ZERO
        ]
        if not donors or not receivers:
            continue
        for rec in receivers:
            needed = Decimal(rec["recommended_purchase_qty"])
            for don in donors:
                if don["store_id"] == rec["store_id"]:
                    continue
                don_stock = Decimal(don["current_stock"])
                don_cov = Decimal(don["coverage_demand"] or "0") + Decimal(
                    don["safety_stock"] or "0"
                )
                surplus = max(ZERO, don_stock - don_cov)
                transfer_qty = min(needed, surplus).to_integral_value(
                    rounding=ROUND_HALF_UP
                )
                if transfer_qty <= ZERO:
                    continue
                suggestions.append(
                    {
                        "product_id": pid,
                        "sku": rec["sku"],
                        "product_name": rec["name"],
                        "from_store_id": don["store_id"],
                        "from_store_code": don["store_code"],
                        "from_store_name": don["store_name"],
                        "from_store_stock": don["current_stock"],
                        "to_store_id": rec["store_id"],
                        "to_store_code": rec["store_code"],
                        "to_store_name": rec["store_name"],
                        "to_store_stock": rec["current_stock"],
                        "suggested_qty": str(transfer_qty),
                        "unit": rec["unit"],
                        "reason": (
                            f"{don['store_code']} presenta exceso ({don['current_stock']} {rec['unit']}) "
                            f"mientras {rec['store_code']} requiere reposición ({rec['recommended_purchase_qty']}). "
                            f"Transferir {transfer_qty} reduce la compra externa."
                        ),
                    }
                )
    return suggestions[:25]


def compute_executive_summary(
    *,
    store_ids: list[int],
    revenue: Decimal,
    gross_profit: Decimal,
    gross_margin_pct: Decimal | None,
    intelligence: dict,
    out_of_stock_count: int,
) -> dict:
    """Resumen ejecutivo por reglas (sin LLM): ocurrió, está ocurriendo, podría ocurrir, acciones."""
    what_happened = (
        f"En el período analizado se registraron ingresos reales por ${q2(revenue)} "
        f"y una ganancia bruta de ${q2(gross_profit)}"
        + (f" (margen bruto {gross_margin_pct}%)." if gross_margin_pct is not None else ".")
    )
    what_is_happening = (
        f"Actualmente hay {out_of_stock_count} producto(s) agotado(s) y "
        f"{intelligence['products_needing_attention']} producto(s) que requieren atención de reposición."
    )
    what_could_happen = (
        f"Para el horizonte {intelligence['horizon_label']}, se proyectan ingresos de "
        f"${intelligence['projected_revenue']} y una ganancia bruta estimada de "
        f"${intelligence['projected_gross_profit']} (sin reposición podrían perderse "
        f"${intelligence['unrealized_revenue']} en ingresos)."
    )
    actions = []
    if intelligence["products_at_stockout_risk"] > 0:
        actions.append(
            f"Priorizar {intelligence['products_at_stockout_risk']} producto(s) en riesgo urgente en Inteligencia de demanda."
        )
    if Decimal(intelligence["recommended_investment"]) > ZERO:
        actions.append(
            f"Revisar el Plan de compras por ${intelligence['recommended_investment']} y generar órdenes a proveedores."
        )
    if intelligence["products_with_excess_inventory"] > 0:
        actions.append(
            f"Evaluar promociones o transferencias para {intelligence['products_with_excess_inventory']} producto(s) con exceso de stock."
        )
    if not actions:
        actions.append("Mantener monitoreo habitual de caja, inventario y metas comerciales.")

    return {
        "what_happened": what_happened,
        "what_is_happening": what_is_happening,
        "what_could_happen": what_could_happen,
        "recommended_actions": actions,
    }
