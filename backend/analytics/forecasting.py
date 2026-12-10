"""
Motor estadístico interpretable de inteligencia comercial y predicción de demanda.

Principios:
- Solo biblioteca estándar de Python + ORM de Django (sin APIs externas ni ML opaco).
- Cálculos monetarios estrictamente en Decimal.
- Validación temporal walk-forward sin fuga de información futura.
- Diferenciación explícita entre días sin ventas confirmadas, días sin información y agotamientos.
- Sin doble contabilización entre ventas importadas y tickets POS.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import math
import re
from statistics import stdev

from django.db.models import Q
from django.utils import timezone

from inventory.models import InventoryMovement, StockoutRecord, StoreStock
from products.models import Product
from sales.models import Sale, SaleItem
from stores.models import DemandPlanningSettings, Store

ZERO = Decimal("0")
ZERO_2 = Decimal("0.00")
HUNDRED = Decimal("100")

FRACTIONAL_UNITS = {
    "kg",
    "kilo",
    "kilos",
    "kilogramo",
    "kilogramos",
    "lb",
    "lbs",
    "libra",
    "libras",
    "l",
    "lt",
    "lts",
    "litro",
    "litros",
    "g",
    "gr",
    "gramo",
    "gramos",
    "ml",
    "oz",
    "onza",
    "onzas",
}

HORIZON_DAYS_MAP = {
    "daily": 1,
    "weekly": 7,
    "monthly": 30,
}

HORIZON_LABELS = {
    "daily": "diario (1 día)",
    "weekly": "semanal (7 días)",
    "monthly": "mensual (30 días)",
}

METHOD_LABELS = {
    "moving_average": "Media móvil simple",
    "weighted_moving_average": "Media móvil ponderada",
    "linear_trend": "Tendencia lineal amortiguada",
    "seasonal_dow": "Estacionalidad por día de la semana",
    "daily_average": "Promedio diario",
    "insufficient_data": "Datos insuficientes",
}

QUALITY_LABELS = {
    "high": "Alta",
    "medium": "Media",
    "low": "Baja",
    "insufficient_data": "Datos insuficientes",
}

RECOMMENDATION_LABELS = {
    "urgent_purchase": "Compra urgente",
    "recommended_restock": "Reposición recomendada",
    "sufficient_stock": "Stock suficiente",
    "excess_inventory": "Exceso de inventario",
    "insufficient_data": "Información insuficiente",
}

RECOMMENDATION_PRIORITY = {
    "urgent_purchase": 1,
    "recommended_restock": 2,
    "insufficient_data": 3,
    "sufficient_stock": 4,
    "excess_inventory": 5,
}


def q1(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def q4(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def to_dec(value: float | int | Decimal) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(round(value, 6)))


def format_usd_es(value: Decimal | None) -> str:
    if value is None:
        return "no disponible"
    rounded = q2(value)
    # Formato español: $33,60 o $1.234,50
    formatted = f"{rounded:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"${formatted}"


PACKAGED_SIZE_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:ml|l|lt|lts|litro|litros|g|gr|gramo|gramos|kg|kilo|kilos|oz|lb|cc)\b",
    re.IGNORECASE,
)

UNIT_PLURALS_ES = {
    "unidad": ("unidad", "unidades"),
    "u": ("unidad", "unidades"),
    "und": ("unidad", "unidades"),
    "unid": ("unidad", "unidades"),
    "botella": ("botella", "botellas"),
    "paquete": ("paquete", "paquetes"),
    "funda": ("funda", "fundas"),
    "caja": ("caja", "cajas"),
    "lata": ("lata", "latas"),
    "bolsa": ("bolsa", "bolsas"),
    "sobre": ("sobre", "sobres"),
    "envase": ("envase", "envases"),
    "tarro": ("tarro", "tarros"),
    "frasco": ("frasco", "frascos"),
    "docena": ("docena", "docenas"),
    "cubeta": ("cubeta", "cubetas"),
    "litro": ("litro", "litros"),
    "litros": ("litro", "litros"),
    "lt": ("litro", "litros"),
    "lts": ("litro", "litros"),
    "l": ("litro", "litros"),
    "gramo": ("gramo", "gramos"),
    "gramos": ("gramo", "gramos"),
    "gr": ("gramo", "gramos"),
    "g": ("gramo", "gramos"),
    "kilogramo": ("kilogramo", "kilogramos"),
    "kilogramos": ("kilogramo", "kilogramos"),
    "kilo": ("kilo", "kilos"),
    "kilos": ("kilo", "kilos"),
    "kg": ("kg", "kg"),
    "libra": ("libra", "libras"),
    "libras": ("libra", "libras"),
    "lb": ("lb", "lb"),
    "lbs": ("lb", "lb"),
    "ml": ("ml", "ml"),
}


def pluralize_unit_es(unit: str | None, value: Decimal) -> str:
    raw = (unit or "unidad").strip()
    key = raw.lower()
    is_singular = value == Decimal("1")
    if key in UNIT_PLURALS_ES:
        return UNIT_PLURALS_ES[key][0] if is_singular else UNIT_PLURALS_ES[key][1]
    if is_singular:
        return raw
    if key.endswith("s"):
        return raw
    if key.endswith(("a", "e", "i", "o", "u")):
        return f"{raw}s"
    return f"{raw}es"


def format_num_es(value: Decimal) -> str:
    if value == value.to_integral_value():
        return str(int(value))
    normalized = q2(value).normalize()
    s = format(normalized, "f")
    return s.replace(".", ",")


def format_qty_es(value: Decimal, unit: str = "unidad") -> str:
    num_str = format_num_es(value)
    unit_label = pluralize_unit_es(unit, value)
    return f"{num_str} {unit_label}"


def resolve_commercial_unit(
    product: Product,
    pair_daily_sales: dict[date, dict] | None = None,
) -> dict:
    """
    Determina la unidad comercial de reposición sin alterar datos históricos.
    Evita confundir el contenido neto del envase (ej. 'Cola 1.35 L' con unit='litro',
    'Papas fritas 150 g' con unit='gramo') con una venta a granel fraccionable.
    """
    catalog_unit = (product.unit or "unidad").strip()
    configured_unit = (getattr(product, "replenishment_unit", "") or "").strip()
    explicit_fractional = bool(getattr(product, "allow_fractional_purchase", False))

    if configured_unit:
        is_frac = explicit_fractional and configured_unit.lower() in FRACTIONAL_UNITS
        return {
            "commercial_unit": configured_unit,
            "catalog_unit": catalog_unit,
            "allow_fractional": is_frac,
            "unit_ambiguous": False,
            "unit_warning": None,
        }

    cat_lower = catalog_unit.lower()
    has_packaged_size_in_name = bool(PACKAGED_SIZE_RE.search(product.name or ""))
    has_fractional_sales = False
    if pair_daily_sales:
        for entry in pair_daily_sales.values():
            qty = entry["qty"]
            if qty != qty.to_integral_value():
                has_fractional_sales = True
                break

    if cat_lower in FRACTIONAL_UNITS:
        # Si está marcado explícitamente como granel, o si tiene ventas fraccionadas reales sin envase fijo
        if explicit_fractional or (has_fractional_sales and not has_packaged_size_in_name):
            return {
                "commercial_unit": catalog_unit,
                "catalog_unit": catalog_unit,
                "allow_fractional": True,
                "unit_ambiguous": False,
                "unit_warning": None,
            }

        # Envase comercial indivisible registrado con unidad de contenido neto (ej. litro/gramo)
        warning = (
            f"El catálogo registra unidad '{catalog_unit}', pero '{product.name}' corresponde "
            "a un envase comercial vendido por unidad entera. Las sugerencias de compra se redondean "
            "a enteros sin alterar el historial; puedes ajustar su unidad comercial de reposición en Productos."
        )
        return {
            "commercial_unit": "unidad",
            "catalog_unit": catalog_unit,
            "allow_fractional": False,
            "unit_ambiguous": True,
            "unit_warning": warning,
        }

    return {
        "commercial_unit": catalog_unit,
        "catalog_unit": catalog_unit,
        "allow_fractional": explicit_fractional,
        "unit_ambiguous": False,
        "unit_warning": None,
    }


def round_purchase_quantity(
    raw_qty: Decimal,
    unit: str | None,
    allow_fractional: bool = False,
) -> Decimal:
    """
    Redondea cantidades sugeridas de compra sin negativos.
    Por defecto redondea hacia arriba a enteros para evitar fracciones de botellas/paquetes;
    conserva decimales únicamente cuando el producto realmente se compra/vende a granel.
    """
    if raw_qty <= ZERO:
        return ZERO_2
    u = (unit or "unidad").strip().lower()
    if allow_fractional and u in FRACTIONAL_UNITS:
        return raw_qty.quantize(Decimal("0.01"), rounding=ROUND_CEILING)
    return raw_qty.to_integral_value(rounding=ROUND_CEILING)


# ---------------------------------------------------------------------------
# Núcleo estadístico puro (sin dependencias de BD)
# ---------------------------------------------------------------------------


def predict_daily_average(
    observations: list[tuple[date, Decimal]],
    start_date: date,
    horizon_days: int,
) -> list[tuple[date, Decimal]]:
    if not observations or horizon_days <= 0:
        return []
    avg = max(
        ZERO,
        sum((q for _, q in observations), ZERO) / Decimal(len(observations)),
    )
    return [
        (start_date + timedelta(days=i), q4(avg))
        for i in range(horizon_days)
    ]


def predict_moving_average(
    observations: list[tuple[date, Decimal]],
    start_date: date,
    horizon_days: int,
    window: int = 7,
) -> list[tuple[date, Decimal]]:
    if not observations or horizon_days <= 0:
        return []
    subset = observations[-min(window, len(observations)) :]
    avg = max(
        ZERO,
        sum((q for _, q in subset), ZERO) / Decimal(len(subset)),
    )
    return [
        (start_date + timedelta(days=i), q4(avg))
        for i in range(horizon_days)
    ]


def predict_weighted_moving_average(
    observations: list[tuple[date, Decimal]],
    start_date: date,
    horizon_days: int,
    window: int = 14,
) -> list[tuple[date, Decimal]]:
    if not observations or horizon_days <= 0:
        return []
    subset = observations[-min(window, len(observations)) :]
    k = len(subset)
    weight_sum = Decimal(k * (k + 1) // 2)
    weighted_sum = sum(
        (q * Decimal(idx + 1) for idx, (_, q) in enumerate(subset)),
        ZERO,
    )
    wma = max(ZERO, weighted_sum / weight_sum)
    return [
        (start_date + timedelta(days=i), q4(wma))
        for i in range(horizon_days)
    ]


def predict_linear_trend(
    observations: list[tuple[date, Decimal]],
    start_date: date,
    horizon_days: int,
    damping: float = 0.85,
) -> list[tuple[date, Decimal]]:
    """
    Regresión lineal ordinaria sobre el eje temporal real con amortiguación exponencial
    para evitar extrapolaciones agresivas con muestras pequeñas.
    """
    if not observations or horizon_days <= 0:
        return []
    if len(observations) < 7:
        return predict_weighted_moving_average(observations, start_date, horizon_days)

    d0 = observations[0][0]
    xs = [float((d - d0).days) for d, _ in observations]
    ys = [float(q) for _, q in observations]
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n

    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx <= 1e-9:
        return predict_weighted_moving_average(observations, start_date, horizon_days)

    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x

    last_x = xs[-1]
    fitted_last = intercept + slope * last_x
    recent_slice = ys[-min(7, n) :]
    recent_avg = sum(recent_slice) / len(recent_slice)
    recent_max = max(ys)

    # Ancla suave entre el último punto ajustado y el promedio reciente
    level = max(0.0, 0.65 * fitted_last + 0.35 * recent_avg)
    # Limita extrapolaciones extremas
    upper_cap = max(recent_max * 1.5, recent_avg * 1.6, level * 1.35)

    last_obs_date = observations[-1][0]
    result: list[tuple[date, Decimal]] = []
    for i in range(horizon_days):
        target_d = start_date + timedelta(days=i)
        step = max(1, (target_d - last_obs_date).days)
        # Suma geométrica amortiguada: phi + phi^2 + ... + phi^step
        damped_steps = damping * (1.0 - (damping**step)) / (1.0 - damping)
        pred_val = level + slope * damped_steps
        pred_val = max(0.0, min(pred_val, upper_cap))
        result.append((target_d, q4(to_dec(pred_val))))
    return result


def compute_weekday_factors(
    observations: list[tuple[date, Decimal]],
) -> dict[int, Decimal] | None:
    """Factores amortiguados por día de la semana cuando existen >=14 observaciones."""
    if len(observations) < 14:
        return None
    overall_sum = sum((q for _, q in observations), ZERO)
    if overall_sum <= ZERO:
        return None
    overall_mean = overall_sum / Decimal(len(observations))

    by_dow: dict[int, list[Decimal]] = defaultdict(list)
    for d, q in observations:
        by_dow[d.weekday()].append(q)
    if len(by_dow) < 5:
        return None

    raw_factors: dict[int, Decimal] = {}
    for dow in range(7):
        vals = by_dow.get(dow)
        if vals:
            dow_mean = sum(vals, ZERO) / Decimal(len(vals))
            ratio = dow_mean / overall_mean
            damped = Decimal("0.70") * ratio + Decimal("0.30")
            raw_factors[dow] = max(Decimal("0.65"), min(Decimal("1.45"), damped))
        else:
            raw_factors[dow] = Decimal("1.00")

    mean_factor = sum(raw_factors.values(), ZERO) / Decimal("7")
    if mean_factor <= ZERO:
        return None
    return {dow: q4(val / mean_factor) for dow, val in raw_factors.items()}


def predict_seasonal_dow(
    observations: list[tuple[date, Decimal]],
    start_date: date,
    horizon_days: int,
) -> list[tuple[date, Decimal]]:
    factors = compute_weekday_factors(observations)
    if not factors:
        return predict_weighted_moving_average(observations, start_date, horizon_days)
    base_series = predict_weighted_moving_average(
        observations, start_date, horizon_days, window=14
    )
    return [
        (d, q4(max(ZERO, val * factors[d.weekday()])))
        for d, val in base_series
    ]


def run_forecast_method(
    method: str,
    observations: list[tuple[date, Decimal]],
    start_date: date,
    horizon_days: int,
) -> list[tuple[date, Decimal]]:
    if method == "moving_average":
        return predict_moving_average(observations, start_date, horizon_days)
    if method == "weighted_moving_average":
        return predict_weighted_moving_average(observations, start_date, horizon_days)
    if method == "linear_trend":
        return predict_linear_trend(observations, start_date, horizon_days)
    if method == "seasonal_dow":
        return predict_seasonal_dow(observations, start_date, horizon_days)
    return predict_daily_average(observations, start_date, horizon_days)


@dataclass
class BacktestScore:
    method: str
    mae: Decimal
    wape: Decimal | None
    evaluated_points: int


def evaluate_methods_walk_forward(
    observations: list[tuple[date, Decimal]],
    candidate_methods: list[str],
) -> list[BacktestScore]:
    """
    Validación temporal estrictamente causal (walk-forward):
    cada observación i se predice únicamente usando observations[:i].
    """
    n = len(observations)
    if n < 8:
        return []
    val_size = min(7, max(3, n // 3))
    start_idx = n - val_size
    if start_idx < 5:
        return []

    scores: list[BacktestScore] = []
    for method in candidate_methods:
        if method == "linear_trend" and start_idx < 7:
            continue
        if method == "seasonal_dow" and start_idx < 14:
            continue

        abs_errors: list[Decimal] = []
        actual_sum = ZERO
        for idx in range(start_idx, n):
            train = observations[:idx]
            target_date, actual_qty = observations[idx]
            pred_start = train[-1][0] + timedelta(days=1)
            gap_days = max(1, (target_date - pred_start).days + 1)
            preds = run_forecast_method(method, train, pred_start, gap_days)
            pred_qty = preds[-1][1] if preds else ZERO
            abs_errors.append(abs(actual_qty - pred_qty))
            actual_sum += actual_qty

        if not abs_errors:
            continue
        err_sum = sum(abs_errors, ZERO)
        mae = q2(err_sum / Decimal(len(abs_errors)))
        wape = (
            q1((err_sum / actual_sum) * HUNDRED)
            if actual_sum > ZERO
            else None
        )
        scores.append(
            BacktestScore(
                method=method,
                mae=mae,
                wape=wape,
                evaluated_points=len(abs_errors),
            )
        )

    preference = {
        "weighted_moving_average": 0,
        "moving_average": 1,
        "seasonal_dow": 2,
        "linear_trend": 3,
        "daily_average": 4,
    }
    scores.sort(
        key=lambda s: (
            s.mae,
            s.wape if s.wape is not None else Decimal("999999"),
            preference.get(s.method, 99),
        )
    )
    return scores


def select_best_method(
    observations: list[tuple[date, Decimal]],
    configured_method: str = "auto",
) -> tuple[str, list[BacktestScore], str | None]:
    """
    Selecciona el método de pronóstico respetando configuración o backtesting temporal.
    Retorna: (method_used, backtest_scores, method_note).
    """
    n = len(observations)
    if n < 3:
        return "insufficient_data", [], "Se requieren al menos 3 días observados."

    candidates = ["moving_average", "weighted_moving_average"]
    if n >= 10:
        candidates.append("linear_trend")
    if n >= 18:
        candidates.append("seasonal_dow")

    backtest_scores = evaluate_methods_walk_forward(observations, candidates)

    if configured_method != "auto":
        if configured_method == "linear_trend" and n < 7:
            return (
                "weighted_moving_average",
                backtest_scores,
                "Muestra insuficiente para tendencia lineal (<7 días); se aplicó media móvil ponderada.",
            )
        return configured_method, backtest_scores, None

    if backtest_scores:
        best = backtest_scores[0]
        return best.method, backtest_scores, None

    if n >= 7:
        return "weighted_moving_average", backtest_scores, None
    return "daily_average", backtest_scores, None


def compute_estimation_quality(
    *,
    observed_days: int,
    history_days: int,
    staleness_days: int,
    effective_stockout_days: int,
    selected_wape: Decimal | None,
) -> tuple[str, list[str]]:
    """
    Clasifica la calidad de estimación en Alta, Media, Baja o Datos insuficientes,
    sin inventar porcentajes de confianza estadística.
    """
    reasons: list[str] = []
    if observed_days < 3:
        reasons.append(
            f"Solo existen {observed_days} día(s) con información útil en la ventana de {history_days} días."
        )
        return "insufficient_data", reasons

    score = 0
    coverage_ratio = observed_days / max(1, history_days)
    if observed_days >= 21 and coverage_ratio >= 0.70:
        score += 35
        reasons.append(
            f"Buena cobertura histórica ({observed_days} de {history_days} días)."
        )
    elif observed_days >= 14:
        score += 25
        reasons.append(
            f"Cobertura histórica moderada ({observed_days} de {history_days} días)."
        )
    elif observed_days >= 7:
        score += 15
        reasons.append(
            f"Muestra histórica limitada ({observed_days} de {history_days} días)."
        )
    else:
        score += 5
        reasons.append(
            f"Muestra muy pequeña ({observed_days} días observados); usar con cautela."
        )

    if selected_wape is not None:
        if selected_wape <= Decimal("20.0"):
            score += 30
            reasons.append(f"Error histórico WAPE bajo ({selected_wape}%).")
        elif selected_wape <= Decimal("35.0"):
            score += 20
            reasons.append(f"Error histórico WAPE moderado ({selected_wape}%).")
        elif selected_wape <= Decimal("55.0"):
            score += 10
            reasons.append(f"Error histórico WAPE elevado ({selected_wape}%).")
        else:
            reasons.append(
                f"Alta variabilidad histórica (WAPE {selected_wape}%)."
            )
    else:
        score += 10
        reasons.append("Sin validación temporal suficiente para medir error WAPE.")

    if staleness_days <= 3:
        score += 20
    elif staleness_days <= 14:
        score += 12
        reasons.append(f"Último dato registrado hace {staleness_days} días.")
    elif staleness_days <= 35:
        score += 6
        reasons.append(
            f"Datos históricos con {staleness_days} días de antigüedad respecto a hoy."
        )
    else:
        reasons.append(
            f"Datos desactualizados ({staleness_days} días desde el último registro)."
        )

    if effective_stockout_days == 0:
        score += 15
    elif effective_stockout_days <= 2:
        score += 8
        reasons.append(
            f"{effective_stockout_days} día(s) con agotamiento que podrían haber limitado ventas."
        )
    else:
        reasons.append(
            f"{effective_stockout_days} días con agotamiento detectados; la demanda real podría ser mayor."
        )

    if score >= 75 and observed_days >= 14 and staleness_days <= 35:
        return "high", reasons
    if score >= 45 and observed_days >= 7:
        return "medium", reasons
    return "low", reasons


def compute_trend(
    observations: list[tuple[date, Decimal]],
) -> tuple[str, Decimal | None, Decimal | None, Decimal | None]:
    """
    Compara el tramo reciente contra el tramo anterior comparable.
    Retorna: (direction, variation_pct, recent_sum, previous_sum).
    """
    n = len(observations)
    if n < 6:
        return "insufficient_data", None, None, None
    chunk = 7 if n >= 14 else n // 2
    recent = observations[-chunk:]
    previous = observations[-2 * chunk : -chunk]
    recent_sum = sum((q for _, q in recent), ZERO)
    prev_sum = sum((q for _, q in previous), ZERO)
    if prev_sum <= ZERO:
        if recent_sum > ZERO:
            return "up", None, q2(recent_sum), q2(prev_sum)
        return "stable", ZERO_2, q2(recent_sum), q2(prev_sum)
    pct = q1(((recent_sum - prev_sum) / prev_sum) * HUNDRED)
    if pct >= Decimal("8.0"):
        direction = "up"
    elif pct <= Decimal("-8.0"):
        direction = "down"
    else:
        direction = "stable"
    return direction, pct, q2(recent_sum), q2(prev_sum)


def compute_purchase_recommendation(
    *,
    data_sufficient: bool,
    current_stock: Decimal,
    min_stock: Decimal | None,
    max_stock: Decimal | None,
    avg_daily_demand: Decimal | None,
    horizon_days: int,
    horizon_demand: Decimal | None,
    coverage_demand: Decimal | None,
    lead_time_days: int,
    lead_time_demand: Decimal | None,
    safety_stock_pct: Decimal,
    coverage_alert_days: int,
    reference_date: date,
    unit: str,
    allow_fractional: bool = False,
    pending_orders: Decimal = ZERO,
) -> dict:
    """
    Calcula recomendación de compra, días de cobertura, fecha estimada de agotamiento,
    clasificación y explicación determinista en español.
    Evita doble contabilización del plazo de entrega: coverage_demand ya cubre
    (horizon_days + lead_time_days) en una sola ventana continua y desglosa
    exactamente horizon_demand + lead_time_additional_demand == coverage_demand.
    """
    if not data_sufficient or avg_daily_demand is None or coverage_demand is None or horizon_demand is None:
        return {
            "safety_stock": None,
            "days_of_coverage": None,
            "estimated_stockout_date": None,
            "lead_time_additional_demand": None,
            "raw_recommended_qty": None,
            "rounding_adjustment": None,
            "recommended_purchase_qty": None,
            "pending_orders": q2(pending_orders),
            "coverage_days": horizon_days + lead_time_days,
            "status": "insufficient_data",
            "status_label": RECOMMENDATION_LABELS["insufficient_data"],
            "needs_restock": False,
            "stockout_risk": "insufficient_data",
            "reason": (
                "No existen suficientes días observados con información de ventas "
                "para emitir una recomendación confiable de compra."
            ),
        }

    lead_time_additional_demand = q2(max(ZERO, coverage_demand - horizon_demand))
    safety_stock = q2(max(ZERO, coverage_demand * (safety_stock_pct / HUNDRED)))
    available_stock = current_stock
    raw_recommended = q2(
        max(
            ZERO,
            coverage_demand + safety_stock - available_stock - pending_orders,
        )
    )
    recommended_qty = round_purchase_quantity(
        raw_recommended, unit, allow_fractional=allow_fractional
    )
    rounding_adjustment = q2(max(ZERO, recommended_qty - raw_recommended))

    if avg_daily_demand > ZERO:
        sellable_stock = max(ZERO, current_stock)
        days_of_coverage = q1(sellable_stock / avg_daily_demand)
        if days_of_coverage <= Decimal("365.0"):
            stockout_dt = reference_date + timedelta(
                days=int(math.floor(float(days_of_coverage)))
            )
            estimated_stockout_date = stockout_dt.isoformat()
        else:
            estimated_stockout_date = None
    else:
        days_of_coverage = None
        estimated_stockout_date = None

    urgent_threshold = Decimal(max(lead_time_days, min(3, coverage_alert_days)))
    excess_threshold = Decimal(max(60, horizon_days * 3))

    if (
        (current_stock <= ZERO and horizon_demand > ZERO)
        or (
            days_of_coverage is not None
            and days_of_coverage <= urgent_threshold
            and recommended_qty > ZERO
        )
        or (
            min_stock is not None
            and current_stock <= min_stock
            and days_of_coverage is not None
            and days_of_coverage <= Decimal(coverage_alert_days)
            and recommended_qty > ZERO
        )
    ):
        rec_status = "urgent_purchase"
        legacy_risk = "high"
    elif recommended_qty > ZERO or (
        days_of_coverage is not None
        and days_of_coverage <= Decimal(coverage_alert_days)
        and horizon_demand > ZERO
    ):
        rec_status = "recommended_restock"
        legacy_risk = "medium"
    elif (
        recommended_qty == ZERO
        and (
            (days_of_coverage is not None and days_of_coverage > excess_threshold)
            or (max_stock is not None and current_stock > max_stock)
            or (avg_daily_demand == ZERO and current_stock > ZERO)
        )
    ):
        rec_status = "excess_inventory"
        legacy_risk = "low"
    else:
        rec_status = "sufficient_stock"
        legacy_risk = "low"

    # Explicación determinista y trazable en español (todos los componentes reconciliados)
    if recommended_qty > ZERO:
        lead_part = (
            f" + {format_qty_es(lead_time_additional_demand, unit)} adicionales por plazo de entrega "
            f"({lead_time_days} {'día' if lead_time_days == 1 else 'días'}) = "
            f"{format_qty_es(q2(coverage_demand), unit)} de cobertura total"
            if lead_time_days > 0 and lead_time_additional_demand > ZERO
            else ""
        )
        round_part = (
            f" (cálculo exacto {format_num_es(raw_recommended)}, redondeado +{format_num_es(rounding_adjustment)} a unidad entera)"
            if rounding_adjustment > ZERO
            else ""
        )
        reason = (
            f"Se recomienda adquirir {format_qty_es(recommended_qty, unit)}{round_part}: "
            f"demanda del horizonte de {format_qty_es(q2(horizon_demand), unit)}{lead_part}, "
            f"más {format_qty_es(safety_stock, unit)} de stock de seguridad ({format_num_es(safety_stock_pct)}%), "
            f"menos {format_qty_es(q2(current_stock), unit)} en inventario disponible."
        )
    elif rec_status == "excess_inventory":
        cov_txt = (
            f"equivalente a {format_num_es(days_of_coverage)} días de cobertura"
            if days_of_coverage is not None
            else "sin rotación reciente"
        )
        reason = (
            f"Inventario elevado ({format_qty_es(q2(current_stock), unit)}, {cov_txt}) "
            f"frente a una cobertura requerida de {format_qty_es(q2(coverage_demand), unit)}. "
            "No se recomienda comprar por ahora."
        )
    else:
        cov_txt = (
            f" (~{format_num_es(days_of_coverage)} días de cobertura)"
            if days_of_coverage is not None
            else ""
        )
        reason = (
            f"El inventario disponible ({format_qty_es(q2(current_stock), unit)}{cov_txt}) "
            f"cubre la demanda requerida de {format_qty_es(q2(coverage_demand), unit)} "
            f"y el stock de seguridad de {format_qty_es(safety_stock, unit)}."
        )

    return {
        "safety_stock": safety_stock,
        "days_of_coverage": days_of_coverage,
        "estimated_stockout_date": estimated_stockout_date,
        "lead_time_additional_demand": lead_time_additional_demand,
        "raw_recommended_qty": raw_recommended,
        "rounding_adjustment": rounding_adjustment,
        "recommended_purchase_qty": recommended_qty,
        "pending_orders": q2(pending_orders),
        "coverage_days": horizon_days + lead_time_days,
        "status": rec_status,
        "status_label": RECOMMENDATION_LABELS[rec_status],
        "needs_restock": rec_status in ("urgent_purchase", "recommended_restock"),
        "stockout_risk": legacy_risk,
        "reason": reason,
    }


def compute_financial_projection(
    *,
    predicted_units: Decimal | None,
    current_stock: Decimal,
    recommended_purchase_qty: Decimal | None,
    unit_sale_price: Decimal | None,
    unit_cost: Decimal | None,
    cost_basis_note: str,
) -> dict:
    """
    Calcula proyección financiera en Decimal sin confundir inversión de reposición
    con costo de ventas ni asumir costos desconocidos iguales a cero.
    """
    price_known = unit_sale_price is not None and unit_sale_price > ZERO
    cost_known = unit_cost is not None and unit_cost > ZERO

    if predicted_units is None:
        return {
            "unit_sale_price": q4(unit_sale_price) if price_known else None,
            "unit_cost": q4(unit_cost) if cost_known else None,
            "cost_known": cost_known,
            "cost_basis_note": cost_basis_note,
            "predicted_units": None,
            "projected_revenue": None,
            "projected_cogs": None,
            "projected_gross_profit": None,
            "projected_gross_margin_pct": None,
            "replenishment_investment": None,
            "sellable_units_without_restock": None,
            "sellable_units_with_restock": None,
            "revenue_without_restock": None,
            "gross_profit_without_restock": None,
            "gross_profit_with_restock": None,
            "unrealized_revenue": None,
        }

    pred_u = max(ZERO, predicted_units)
    rec_u = max(ZERO, recommended_purchase_qty or ZERO)
    avail = max(ZERO, current_stock)

    sellable_without = min(pred_u, avail)
    sellable_with = min(pred_u, avail + rec_u)

    projected_revenue = q2(pred_u * unit_sale_price) if price_known else None
    projected_cogs = q2(pred_u * unit_cost) if cost_known else None
    projected_gross_profit = (
        q2(projected_revenue - projected_cogs)
        if (projected_revenue is not None and projected_cogs is not None)
        else None
    )
    projected_margin_pct = (
        q2((projected_gross_profit / projected_revenue) * HUNDRED)
        if (
            projected_gross_profit is not None
            and projected_revenue is not None
            and projected_revenue > ZERO
        )
        else None
    )
    replenishment_investment = q2(rec_u * unit_cost) if cost_known else None

    revenue_without = q2(sellable_without * unit_sale_price) if price_known else None
    unrealized_revenue = (
        q2(max(ZERO, projected_revenue - revenue_without))
        if (projected_revenue is not None and revenue_without is not None)
        else None
    )

    gp_without = (
        q2(sellable_without * (unit_sale_price - unit_cost))
        if (price_known and cost_known)
        else None
    )
    gp_with = (
        q2(sellable_with * (unit_sale_price - unit_cost))
        if (price_known and cost_known)
        else None
    )

    return {
        "unit_sale_price": q4(unit_sale_price) if price_known else None,
        "unit_cost": q4(unit_cost) if cost_known else None,
        "cost_known": cost_known,
        "cost_basis_note": cost_basis_note,
        "predicted_units": q2(pred_u),
        "projected_revenue": projected_revenue,
        "projected_cogs": projected_cogs,
        "projected_gross_profit": projected_gross_profit,
        "projected_gross_margin_pct": projected_margin_pct,
        "replenishment_investment": replenishment_investment,
        "sellable_units_without_restock": q2(sellable_without),
        "sellable_units_with_restock": q2(sellable_with),
        "revenue_without_restock": revenue_without,
        "gross_profit_without_restock": gp_without,
        "gross_profit_with_restock": gp_with,
        "unrealized_revenue": unrealized_revenue,
    }


def build_executive_report(
    *,
    product_name: str,
    store_name: str,
    unit: str,
    horizon: str,
    trend_direction: str,
    data_sufficient: bool,
    horizon_demand: Decimal | None,
    lead_time_days: int = 0,
    lead_time_additional_demand: Decimal | None = None,
    coverage_demand: Decimal | None = None,
    current_stock: Decimal,
    safety_stock: Decimal | None,
    raw_recommended_qty: Decimal | None = None,
    rounding_adjustment: Decimal | None = None,
    recommended_qty: Decimal | None,
    replenishment_investment: Decimal | None,
    gross_profit_with_restock: Decimal | None,
    cost_known: bool,
    quality_level: str,
    is_stale: bool,
    forecast_start: date | None = None,
    forecast_end: date | None = None,
    is_forecast_in_past: bool = False,
) -> str:
    """Genera un mini informe ejecutivo determinista en español con desglose completo."""
    if not data_sufficient or horizon_demand is None:
        return (
            f"En {store_name}, {product_name} aún no acumula suficientes días con registros "
            "de venta para estimar una demanda confiable. Se sugiere continuar registrando ventas "
            "en el POS o ajustar la fecha de referencia para revisar períodos históricos."
        )

    trend_phrases = {
        "up": "mostró una tendencia creciente",
        "down": "mostró una tendencia decreciente",
        "stable": "mantuvo una demanda estable",
        "insufficient_data": "presenta una muestra histórica acotada sin tendencia definida",
    }
    if forecast_start and forecast_end:
        period_desc = (
            f"el período proyectado del {forecast_start.isoformat()} al {forecast_end.isoformat()}"
            + (" (proyección histórica ya transcurrida)" if is_forecast_in_past else "")
        )
    else:
        horizon_phrases = {
            "daily": "el período diario (1 día)",
            "weekly": "el período semanal (7 días)",
            "monthly": "el período mensual (30 días)",
        }
        period_desc = horizon_phrases.get(horizon, "el período seleccionado")

    parts = [
        f"En {store_name}, {product_name} {trend_phrases.get(trend_direction, 'mantuvo una rotación regular')}.",
        f"Para {period_desc} se estima una demanda de {format_qty_es(q2(horizon_demand), unit)}.",
    ]

    if recommended_qty is not None and recommended_qty > ZERO:
        lead_clause = (
            f", más {format_qty_es(lead_time_additional_demand, unit)} por el plazo de entrega del proveedor "
            f"({lead_time_days} {'día' if lead_time_days == 1 else 'días'}, total cobertura {format_qty_es(q2(coverage_demand or horizon_demand), unit)})"
            if lead_time_days > 0 and lead_time_additional_demand and lead_time_additional_demand > ZERO
            else ""
        )
        round_clause = (
            f" (redondeado desde {format_num_es(raw_recommended_qty)} para pedir unidades enteras)"
            if raw_recommended_qty is not None and rounding_adjustment and rounding_adjustment > ZERO
            else ""
        )
        parts.append(
            f"Sumando la demanda del horizonte{lead_clause} y el stock de seguridad ({format_qty_es(safety_stock or ZERO, unit)}), "
            f"y descontando el stock actual registrado ({format_qty_es(q2(current_stock), unit)}), "
            f"se sugiere comprar {format_qty_es(recommended_qty, unit)}{round_clause}."
        )
        if cost_known and replenishment_investment is not None:
            gp_txt = (
                f" y la ganancia bruta potencial con reposición de {format_usd_es(gross_profit_with_restock)}"
                if gross_profit_with_restock is not None
                else ""
            )
            parts.append(
                f"La inversión estimada sería de {format_usd_es(replenishment_investment)}{gp_txt}, "
                "sujeta a que se cumpla la demanda estimada."
            )
        else:
            parts.append(
                "No se calcula inversión ni ganancia bruta porque el costo unitario vigente no está registrado."
            )
    else:
        parts.append(
            f"Con {format_qty_es(q2(current_stock), unit)} en inventario actual, se cubre la demanda estimada "
            "y el stock de seguridad, por lo que no se requiere compra inmediata."
        )

    if is_forecast_in_past or is_stale:
        parts.append(
            "Nota importante: esta proyección parte de una fecha de referencia histórica y utiliza el inventario actual registrado (no reconstruido a esa fecha). Valida la demanda reciente antes de comprar hoy."
        )
    elif quality_level == "low":
        parts.append(
            "La calidad de estimación es baja debido a la muestra disponible; valide el pedido antes de ejecutarlo."
        )

    return " ".join(parts)


# ---------------------------------------------------------------------------
# Servicio integrado con ORM (batch queries sin N+1)
# ---------------------------------------------------------------------------


class DemandIntelligenceService:
    """Servicio reutilizable de predicción, reposición y proyección financiera."""

    def __init__(
        self,
        *,
        store_ids: list[int],
        horizon: str | None = None,
        reference_date: date | None = None,
        history_days: int | None = None,
        method_override: str | None = None,
        category_id: int | None = None,
        product_id: int | None = None,
    ):
        self.store_ids = store_ids
        self.current_date = timezone.localdate()

        # Cargar configuración sin escribir en BD (solo lectura): si se filtra 1 tienda usa su config (o global)
        primary_store_id = store_ids[0] if len(store_ids) == 1 else None
        self.config = DemandPlanningSettings.get_for_store(
            primary_store_id, create=False
        )
        self.store_configs: dict[int, DemandPlanningSettings] = {
            cfg.store_id: cfg
            for cfg in DemandPlanningSettings.objects.filter(store_id__in=store_ids)
            if cfg.store_id is not None
        }

        self.horizon = (
            horizon
            if horizon in HORIZON_DAYS_MAP
            else self.config.default_horizon
        )
        self.horizon_days = HORIZON_DAYS_MAP[self.horizon]
        self.history_days = (
            max(7, min(365, history_days))
            if history_days is not None
            else self.config.history_days
        )
        self.method_override = (
            method_override
            if method_override
            in ("auto", "moving_average", "weighted_moving_average", "linear_trend")
            else None
        )
        self.category_id = category_id
        self.product_id = product_id
        self.explicit_reference_date = reference_date

    def _config_for_store(self, store_id: int) -> DemandPlanningSettings:
        return self.store_configs.get(store_id, self.config)

    def _load_sales_and_activity(self, max_date: date | None = None):
        """
        Extrae ventas diarias por (store_id, product_id, date) SIN doble contabilización:
        1. SaleItem de Sale con status=COMPLETED (cubre POS y excel_import).
        2. InventoryMovement(type=SALE, sale__isnull=True) únicamente si no corresponde
           a una venta ya importada de Excel.
        También identifica días con actividad registrada en cada tienda para diferenciar
        días sin ventas confirmadas de días sin información.
        """
        sale_items_qs = SaleItem.objects.select_related("sale").filter(
            sale__store_id__in=self.store_ids,
            sale__status=Sale.Status.COMPLETED,
        )
        if self.product_id is not None:
            sale_items_qs = sale_items_qs.filter(product_id=self.product_id)

        # Claves externas de ventas importadas para deduplicación defensiva
        imported_sale_rows: set[str] = set()
        excel_sale_keys: set[tuple[int, int, date]] = set()

        # (store_id, product_id) -> { date -> {qty, revenue, cogs, unknown_cost, unit_prices} }
        daily_sales: dict[tuple[int, int], dict[date, dict]] = defaultdict(dict)
        store_observed_days: dict[int, set[date]] = defaultdict(set)
        latest_data_date: date | None = None

        for it in sale_items_qs.iterator():
            sale = it.sale
            d = timezone.localtime(sale.sold_at).date()
            if latest_data_date is None or d > latest_data_date:
                latest_data_date = d
            if max_date is not None and d > max_date:
                continue

            store_observed_days[sale.store_id].add(d)
            if sale.external_key and sale.external_key.startswith("EXCEL:SALE:"):
                imported_sale_rows.add(sale.external_key.split("EXCEL:SALE:", 1)[1])
            if sale.source == Sale.Source.EXCEL_IMPORT:
                excel_sale_keys.add((sale.store_id, it.product_id, d))

            pair = (sale.store_id, it.product_id)
            bucket = daily_sales[pair].get(d)
            if bucket is None:
                bucket = {
                    "qty": ZERO,
                    "revenue": ZERO_2,
                    "cogs": ZERO_2,
                    "has_unknown_cost": False,
                    "unit_prices": [],
                }
                daily_sales[pair][d] = bucket
            bucket["qty"] += it.quantity
            bucket["revenue"] += it.line_total
            if it.unit_cost > ZERO:
                bucket["cogs"] += q2(it.quantity * it.unit_cost)
            else:
                bucket["has_unknown_cost"] = True
            if it.unit_price > ZERO:
                bucket["unit_prices"].append(it.unit_price)

        # Movimientos de venta huérfanos (sin FK sale) — nunca duplica POS ni Excel con Sale
        orphan_movs = InventoryMovement.objects.filter(
            store_id__in=self.store_ids,
            movement_type=InventoryMovement.MovementType.SALE,
            sale__isnull=True,
        )
        if self.product_id is not None:
            orphan_movs = orphan_movs.filter(product_id=self.product_id)

        for mov in orphan_movs.iterator():
            d = mov.movement_date
            if mov.external_key and mov.external_key.startswith("EXCEL:MOV:"):
                row_id = mov.external_key.split("EXCEL:MOV:", 1)[1]
                if row_id in imported_sale_rows:
                    continue
            if (
                mov.source == InventoryMovement.Source.EXCEL_IMPORT
                and (mov.store_id, mov.product_id, d) in excel_sale_keys
            ):
                continue

            if latest_data_date is None or d > latest_data_date:
                latest_data_date = d
            if max_date is not None and d > max_date:
                continue

            store_observed_days[mov.store_id].add(d)
            pair = (mov.store_id, mov.product_id)
            bucket = daily_sales[pair].get(d)
            if bucket is None:
                bucket = {
                    "qty": ZERO,
                    "revenue": ZERO_2,
                    "cogs": ZERO_2,
                    "has_unknown_cost": True,
                    "unit_prices": [],
                }
                daily_sales[pair][d] = bucket
            bucket["qty"] += mov.quantity
            bucket["revenue"] += mov.total_amount
            bucket["has_unknown_cost"] = True
            if mov.unit_amount > ZERO:
                bucket["unit_prices"].append(mov.unit_amount)

        # También consideramos días con cualquier movimiento de tienda como días observados
        # (cuando se filtra por 1 producto, cargamos fechas observadas de toda la tienda)
        if self.product_id is not None:
            all_sale_dates = (
                Sale.objects.filter(
                    store_id__in=self.store_ids,
                    status=Sale.Status.COMPLETED,
                )
                .values_list("store_id", "sold_at")
            )
            for sid, sold_at in all_sale_dates:
                d = timezone.localtime(sold_at).date()
                if latest_data_date is None or d > latest_data_date:
                    latest_data_date = d
                if max_date is None or d <= max_date:
                    store_observed_days[sid].add(d)

        return daily_sales, store_observed_days, latest_data_date

    def _load_stockouts(self, max_date: date) -> dict[tuple[int, int], list[StockoutRecord]]:
        qs = StockoutRecord.objects.filter(
            store_id__in=self.store_ids,
            date__lte=max_date,
        ).order_by("date")
        if self.product_id is not None:
            qs = qs.filter(product_id=self.product_id)
        by_pair: dict[tuple[int, int], list[StockoutRecord]] = defaultdict(list)
        for rec in qs.iterator():
            by_pair[(rec.store_id, rec.product_id)].append(rec)
        return by_pair

    def _resolve_effective_unit_economics(
        self,
        product: Product,
        store_id: int,
        pair_daily_sales: dict[date, dict],
    ) -> tuple[Decimal | None, Decimal | None, str]:
        """
        Resuelve precio de venta y costo unitario vigentes.
        Nunca asume costo desconocido igual a 0.
        Si el producto se cataloga por caja (units_per_box > 1) pero las ventas históricas
        se registran por unidad individual (ej. Huevos x24), calcula la equivalencia por unidad
        y lo indica explícitamente.
        """
        catalog_price = product.get_effective_sale_price(store_id)
        catalog_cost = product.cost_price if product.cost_price > ZERO else None

        if product.units_per_box > 1 and catalog_cost is not None and pair_daily_sales:
            recent_prices: list[Decimal] = []
            for d in sorted(pair_daily_sales.keys())[-7:]:
                recent_prices.extend(pair_daily_sales[d]["unit_prices"])
            if recent_prices:
                avg_hist_price = sum(recent_prices, ZERO) / Decimal(len(recent_prices))
                if avg_hist_price > ZERO and avg_hist_price < catalog_cost:
                    unit_cost = q4(catalog_cost / Decimal(product.units_per_box))
                    unit_price = q4(avg_hist_price)
                    note = (
                        f"Precio y costo expresados por unidad individual a partir del catálogo "
                        f"por caja ({product.units_per_box} u./caja). Se usan valores vigentes."
                    )
                    return unit_price, unit_cost, note

        if catalog_cost is None:
            note = (
                "El costo unitario vigente no está registrado (o es $0,00); "
                "no se asume costo cero y se omiten inversión y ganancia bruta."
            )
        else:
            note = (
                "Proyección financiera calculada con el precio de venta y costo unitario "
                "vigentes del catálogo actual."
            )
        return (
            catalog_price if catalog_price > ZERO else None,
            catalog_cost,
            note,
        )

    def _build_window_series(
        self,
        *,
        pair_daily_sales: dict[date, dict],
        store_days: set[date],
        stockout_records: list[StockoutRecord],
        reference_date: date,
        history_days: int,
        initial_count_date: date | None,
    ) -> dict:
        window_start = reference_date - timedelta(days=history_days - 1)

        stockout_by_date: dict[date, StockoutRecord] = {}
        for rec in stockout_records:
            if window_start <= rec.date <= reference_date:
                stockout_by_date[rec.date] = rec

        # Detectar si la hoja Agotados del Excel está prellenada en días con ventas reales
        excel_so_with_sales = 0
        excel_so_total = 0
        for d, rec in stockout_by_date.items():
            if rec.source == StockoutRecord.Source.EXCEL_IMPORT:
                excel_so_total += 1
                if d in pair_daily_sales and pair_daily_sales[d]["qty"] > ZERO:
                    excel_so_with_sales += 1
        prefilled_stockout_warning = (
            excel_so_total >= 5 and (excel_so_with_sales / excel_so_total) >= 0.80
        )

        # Primera fecha conocida del producto para no asumir ceros antes de que existiera
        earliest_product_date: date | None = None
        if pair_daily_sales:
            earliest_product_date = min(pair_daily_sales.keys())
        if initial_count_date is not None:
            if earliest_product_date is None or initial_count_date < earliest_product_date:
                earliest_product_date = initial_count_date

        observations: list[tuple[date, Decimal]] = []
        daily_timeline: list[dict] = []
        confirmed_zero_days = 0
        missing_info_days = 0
        effective_stockout_days = 0
        active_sale_days = 0

        cursor = window_start
        while cursor <= reference_date:
            sale_entry = pair_daily_sales.get(cursor)
            so_rec = stockout_by_date.get(cursor)

            if sale_entry is not None and sale_entry["qty"] > ZERO:
                qty = sale_entry["qty"]
                observations.append((cursor, qty))
                active_sale_days += 1
                daily_timeline.append(
                    {
                        "date": cursor.isoformat(),
                        "units": float(q2(qty)),
                        "revenue": float(q2(sale_entry["revenue"])),
                        "cogs": (
                            None
                            if sale_entry["has_unknown_cost"]
                            else float(q2(sale_entry["cogs"]))
                        ),
                        "gross_profit": (
                            None
                            if sale_entry["has_unknown_cost"]
                            else float(q2(sale_entry["revenue"] - sale_entry["cogs"]))
                        ),
                        "status": "sold",
                        "had_stockout_record": so_rec is not None,
                    }
                )
            elif so_rec is not None:
                # Agotamiento real (sin ventas registradas ese día): día censurado
                effective_stockout_days += 1
                daily_timeline.append(
                    {
                        "date": cursor.isoformat(),
                        "units": 0.0,
                        "revenue": 0.0,
                        "cogs": 0.0,
                        "gross_profit": 0.0,
                        "status": "stockout",
                        "had_stockout_record": True,
                    }
                )
            elif (
                cursor in store_days
                and earliest_product_date is not None
                and cursor >= earliest_product_date
            ):
                # La tienda tuvo actividad comercial ese día y el producto no se agotó -> cero confirmado
                confirmed_zero_days += 1
                observations.append((cursor, ZERO))
                daily_timeline.append(
                    {
                        "date": cursor.isoformat(),
                        "units": 0.0,
                        "revenue": 0.0,
                        "cogs": 0.0,
                        "gross_profit": 0.0,
                        "status": "zero_confirmed",
                        "had_stockout_record": False,
                    }
                )
            else:
                # Sin información registrada en la tienda ese día -> NO se trata como cero
                missing_info_days += 1
                daily_timeline.append(
                    {
                        "date": cursor.isoformat(),
                        "units": None,
                        "revenue": None,
                        "cogs": None,
                        "gross_profit": None,
                        "status": "no_data",
                        "had_stockout_record": False,
                    }
                )
            cursor += timedelta(days=1)

        return {
            "window_start": window_start,
            "observations": observations,
            "daily_timeline": daily_timeline,
            "active_sale_days": active_sale_days,
            "confirmed_zero_days": confirmed_zero_days,
            "missing_info_days": missing_info_days,
            "effective_stockout_days": effective_stockout_days,
            "raw_stockout_days": len(stockout_by_date),
            "prefilled_stockout_warning": prefilled_stockout_warning,
        }

    def _build_weekly_buckets(
        self,
        daily_timeline: list[dict],
        forecast_30d: list[tuple[date, Decimal]],
    ) -> tuple[list[dict], list[dict], list[dict]]:
        """
        Construye:
        - weekly_history: semanas calendario reales con datos observados.
        - next_4_weeks: proyección de las próximas 4 semanas.
        - combined_weekly_preview: serie combinada (real + proyección) para popovers y gráficos.
        """
        week_map: dict[date, dict] = {}
        for row in daily_timeline:
            if row["units"] is None:
                continue
            d = date.fromisoformat(row["date"])
            w_start = d - timedelta(days=d.weekday())
            entry = week_map.setdefault(
                w_start,
                {
                    "week_start": w_start,
                    "units": ZERO,
                    "revenue": ZERO,
                    "gross_profit": ZERO,
                    "has_unknown_profit": False,
                    "observed_days": 0,
                },
            )
            entry["units"] += to_dec(row["units"])
            entry["revenue"] += to_dec(row["revenue"] or 0)
            if row["gross_profit"] is None:
                entry["has_unknown_profit"] = True
            else:
                entry["gross_profit"] += to_dec(row["gross_profit"])
            entry["observed_days"] += 1

        weekly_history = []
        for idx, w_start in enumerate(sorted(week_map.keys()), start=1):
            e = week_map[w_start]
            label = f"Sem {w_start.strftime('%d/%m')}"
            weekly_history.append(
                {
                    "label": label,
                    "week_start": w_start.isoformat(),
                    "week_end": (w_start + timedelta(days=6)).isoformat(),
                    "units": float(q2(e["units"])),
                    "revenue": float(q2(e["revenue"])),
                    "gross_profit": (
                        None
                        if e["has_unknown_profit"]
                        else float(q2(e["gross_profit"]))
                    ),
                    "observed_days": e["observed_days"],
                    "week_index": idx,
                }
            )

        next_4_weeks = []
        if forecast_30d:
            for w_idx in range(4):
                chunk = forecast_30d[w_idx * 7 : (w_idx + 1) * 7]
                if not chunk:
                    break
                w_units = sum((q for _, q in chunk), ZERO)
                next_4_weeks.append(
                    {
                        "label": f"Proy. S+{w_idx + 1}",
                        "start_date": chunk[0][0].isoformat(),
                        "end_date": chunk[-1][0].isoformat(),
                        "predicted_units": float(q2(w_units)),
                    }
                )

        # Serie combinada para popover (últimas 5 semanas reales + 2 semanas proyectadas)
        combined = []
        recent_hist = weekly_history[-5:]
        for idx, h in enumerate(recent_hist):
            is_last_hist = idx == len(recent_hist) - 1
            combined.append(
                {
                    "label": h["label"],
                    "date_range": f"{h['week_start']} al {h['week_end']}",
                    "actual_units": h["units"],
                    # Punto puente para que la línea discontinua conecte suavemente con el último real
                    "forecast_units": h["units"] if (is_last_hist and next_4_weeks) else None,
                    "is_forecast": False,
                }
            )
        for p in next_4_weeks[:2]:
            combined.append(
                {
                    "label": p["label"],
                    "date_range": f"{p['start_date']} al {p['end_date']}",
                    "actual_units": None,
                    "forecast_units": p["predicted_units"],
                    "is_forecast": True,
                }
            )

        return weekly_history, next_4_weeks, combined

    def _build_monthly_history(
        self,
        pair_daily_sales: dict[date, dict],
        reference_date: date,
    ) -> list[dict]:
        """Agrupa historial mensual cuando hay observaciones de 2 o más meses."""
        month_map: dict[str, dict] = {}
        for d, e in pair_daily_sales.items():
            if d > reference_date:
                continue
            key = d.strftime("%Y-%m")
            entry = month_map.setdefault(
                key,
                {
                    "month": key,
                    "units": ZERO,
                    "revenue": ZERO,
                    "gross_profit": ZERO,
                    "has_unknown_cost": False,
                    "active_days": 0,
                },
            )
            entry["units"] += e["qty"]
            entry["revenue"] += e["revenue"]
            if e["has_unknown_cost"]:
                entry["has_unknown_cost"] = True
            else:
                entry["gross_profit"] += e["revenue"] - e["cogs"]
            entry["active_days"] += 1

        if len(month_map) < 2:
            return []

        return [
            {
                "month": k,
                "units": float(q2(v["units"])),
                "revenue": float(q2(v["revenue"])),
                "gross_profit": (
                    None if v["has_unknown_cost"] else float(q2(v["gross_profit"]))
                ),
                "active_days": v["active_days"],
            }
            for k, v in sorted(month_map.items())
        ]

    def _evaluate_stock_item(
        self,
        *,
        stock: StoreStock,
        pair_daily_sales: dict[date, dict],
        store_days: set[date],
        stockout_records: list[StockoutRecord],
        reference_date: date,
        pending_info: dict | None = None,
        min_order_qty: Decimal | None = None,
        include_detail: bool = False,
    ) -> dict:
        store = stock.store
        product = stock.product
        cfg = self._config_for_store(store.id)

        history_days = self.history_days
        configured_method = self.method_override or cfg.forecast_method
        safety_pct = cfg.safety_stock_pct
        coverage_alert_days = cfg.coverage_alert_days

        # Plazo de entrega: prioriza el del proveedor si está configurado (>0), si no el default (0)
        if product.supplier and product.supplier.delivery_days is not None and product.supplier.delivery_days > 0:
            lead_time_days = int(product.supplier.delivery_days)
            lead_time_source = f"Proveedor ({product.supplier.name})"
        else:
            lead_time_days = int(cfg.default_lead_time_days)
            lead_time_source = (
                "Configuración predeterminada"
                if lead_time_days > 0
                else "Sin plazo configurado (0 días)"
            )

        window_data = self._build_window_series(
            pair_daily_sales=pair_daily_sales,
            store_days=store_days,
            stockout_records=stockout_records,
            reference_date=reference_date,
            history_days=history_days,
            initial_count_date=stock.initial_count_date,
        )
        observations = window_data["observations"]
        observed_days = len(observations)
        data_sufficient = observed_days >= 3

        # Estadísticas descriptivas de demanda
        if observed_days > 0:
            total_window_units = sum((q for _, q in observations), ZERO)
            avg_daily_demand = q2(total_window_units / Decimal(observed_days))
        else:
            total_window_units = ZERO_2
            avg_daily_demand = None

        if observed_days >= 2:
            demand_std = q2(to_dec(stdev([float(q) for _, q in observations])))
            demand_cv = (
                q2(demand_std / avg_daily_demand)
                if (avg_daily_demand is not None and avg_daily_demand > ZERO)
                else None
            )
        else:
            demand_std = None
            demand_cv = None

        method_used, backtest_scores, method_note = select_best_method(
            observations, configured_method
        )
        selected_bt = next(
            (b for b in backtest_scores if b.method == method_used), None
        )

        # Antigüedad del último dato del producto
        product_dates_upto = [d for d in pair_daily_sales.keys() if d <= reference_date]
        latest_product_date = max(product_dates_upto) if product_dates_upto else None
        staleness_days = (
            max(0, (self.current_date - latest_product_date).days)
            if latest_product_date is not None
            else 999
        )

        quality_level, quality_reasons = compute_estimation_quality(
            observed_days=observed_days,
            history_days=history_days,
            staleness_days=staleness_days,
            effective_stockout_days=window_data["effective_stockout_days"],
            selected_wape=selected_bt.wape if selected_bt else None,
        )
        if window_data["prefilled_stockout_warning"]:
            quality_reasons.append(
                "Los registros importados de 'Agotados' coinciden con días que sí registraron ventas; no se excluyeron como días sin venta."
            )

        trend_dir, trend_pct, recent_period_units, prev_period_units = compute_trend(
            observations
        )

        # Pronósticos en múltiples horizontes
        forecast_start = reference_date + timedelta(days=1)
        forecast_end = reference_date + timedelta(days=self.horizon_days)
        is_forecast_in_past = forecast_end < self.current_date
        coverage_days = self.horizon_days + lead_time_days
        max_forecast_days = max(30, coverage_days)

        # Resolver unidad comercial de reposición sin alterar historial
        unit_info = resolve_commercial_unit(product, pair_daily_sales)
        commercial_unit = unit_info["commercial_unit"]
        allow_fractional = unit_info["allow_fractional"]

        # Explicación clara del motivo de selección del método
        if not data_sufficient:
            method_selection_reason = (
                f"Muestra insuficiente ({observed_days} día(s) observados; mínimo requerido: 3)."
            )
        elif configured_method != "auto":
            if method_note:
                method_selection_reason = method_note
            else:
                method_selection_reason = (
                    f"Configurado manualmente en Planificación de demanda ({METHOD_LABELS.get(method_used, method_used)})."
                )
        elif selected_bt is not None:
            wape_part = (
                f", WAPE {selected_bt.wape}%" if selected_bt.wape is not None else ""
            )
            method_selection_reason = (
                f"Seleccionado automáticamente mediante validación temporal walk-forward "
                f"por obtener el menor error histórico (MAE {selected_bt.mae}{wape_part} "
                f"en {selected_bt.evaluated_points} días evaluados)."
            )
        else:
            method_selection_reason = (
                f"Seleccionado automáticamente para muestra acotada ({observed_days} días observados)."
            )

        if data_sufficient:
            full_forecast = run_forecast_method(
                method_used, observations, forecast_start, max_forecast_days
            )
            next_day_demand = q2(sum((q for _, q in full_forecast[:1]), ZERO))
            next_week_demand = q2(sum((q for _, q in full_forecast[:7]), ZERO))
            next_month_demand = q2(sum((q for _, q in full_forecast[:30]), ZERO))
            horizon_demand = q2(
                sum((q for _, q in full_forecast[: self.horizon_days]), ZERO)
            )
            # Ventana única continua (horizonte + plazo de entrega) -> sin doble contabilización
            coverage_demand = q2(
                sum((q for _, q in full_forecast[:coverage_days]), ZERO)
            )
            # Demanda adicional exacta que agrega el plazo de entrega sobre horizon_demand
            lead_time_demand = (
                q2(max(ZERO, coverage_demand - horizon_demand))
                if lead_time_days > 0
                else ZERO_2
            )
            forecast_30d = full_forecast[:30]
        else:
            next_day_demand = None
            next_week_demand = None
            next_month_demand = None
            horizon_demand = None
            lead_time_demand = None
            coverage_demand = None
            forecast_30d = []

        pending_qty = (
            pending_info["pending_qty"] if pending_info is not None else ZERO
        )
        rec = compute_purchase_recommendation(
            data_sufficient=data_sufficient,
            current_stock=stock.quantity,
            min_stock=stock.min_stock,
            max_stock=stock.max_stock,
            avg_daily_demand=avg_daily_demand,
            horizon_days=self.horizon_days,
            horizon_demand=horizon_demand,
            coverage_demand=coverage_demand,
            lead_time_days=lead_time_days,
            lead_time_demand=lead_time_demand,
            safety_stock_pct=safety_pct,
            coverage_alert_days=coverage_alert_days,
            reference_date=reference_date,
            unit=commercial_unit,
            allow_fractional=allow_fractional,
            pending_orders=pending_qty,
        )
        # Diferenciar necesidad teórica vs compra ya solicitada vs compra adicional necesaria y mínimo de compra
        theoretical_need = (
            q2(max(ZERO, (coverage_demand or ZERO) + (rec["safety_stock"] or ZERO) - stock.quantity))
            if data_sufficient
            else None
        )
        additional_needed = rec["recommended_purchase_qty"]
        if (
            additional_needed is not None
            and additional_needed > ZERO
            and min_order_qty is not None
            and min_order_qty > additional_needed
        ):
            rec["recommended_purchase_qty"] = round_purchase_quantity(
                min_order_qty, commercial_unit, allow_fractional=allow_fractional
            )

        unit_price, unit_cost, cost_basis_note = self._resolve_effective_unit_economics(
            product, store.id, pair_daily_sales
        )
        fin = compute_financial_projection(
            predicted_units=horizon_demand,
            current_stock=stock.quantity,
            recommended_purchase_qty=rec["recommended_purchase_qty"],
            unit_sale_price=unit_price,
            unit_cost=unit_cost,
            cost_basis_note=cost_basis_note,
        )

        weekly_history, next_4_weeks, combined_preview = self._build_weekly_buckets(
            window_data["daily_timeline"], forecast_30d
        )

        is_stale = staleness_days > 7 and latest_product_date is not None
        if not data_sufficient:
            fit_vs_freshness_note = (
                "No hay suficientes registros para evaluar ajuste histórico ni emitir recomendación operativa."
            )
        elif is_stale or is_forecast_in_past:
            fit_part = (
                f"El modelo mostró un error histórico WAPE de {selected_bt.wape}%"
                if (selected_bt and selected_bt.wape is not None)
                else "El modelo se ajustó a la serie histórica disponible"
            )
            fit_vs_freshness_note = (
                f"{fit_part}, pero los datos más recientes tienen {staleness_days} días de antigüedad "
                f"(última venta: {latest_product_date.isoformat() if latest_product_date else 'N/D'}). "
                "Un buen ajuste histórico no garantiza que la rotación de hoy sea idéntica."
            )
        else:
            fit_vs_freshness_note = (
                f"Datos recientes ({staleness_days} día(s) desde la última venta registrada); "
                f"calidad de estimación {QUALITY_LABELS[quality_level].lower()}."
            )

        auto_report = build_executive_report(
            product_name=product.name,
            store_name=f"{store.code} ({store.name})",
            unit=commercial_unit,
            horizon=self.horizon,
            trend_direction=trend_dir,
            data_sufficient=data_sufficient,
            horizon_demand=horizon_demand,
            lead_time_days=lead_time_days,
            lead_time_additional_demand=rec["lead_time_additional_demand"],
            coverage_demand=coverage_demand,
            current_stock=stock.quantity,
            safety_stock=rec["safety_stock"],
            raw_recommended_qty=rec["raw_recommended_qty"],
            rounding_adjustment=rec["rounding_adjustment"],
            recommended_qty=rec["recommended_purchase_qty"],
            replenishment_investment=fin["replenishment_investment"],
            gross_profit_with_restock=fin["gross_profit_with_restock"],
            cost_known=fin["cost_known"],
            quality_level=quality_level,
            is_stale=is_stale,
            forecast_start=forecast_start,
            forecast_end=forecast_end,
            is_forecast_in_past=is_forecast_in_past,
        )

        item = {
            # Campos compatibles V1
            "store_id": store.id,
            "store_code": store.code,
            "store_name": store.name,
            "product_id": product.id,
            "sku": product.sku,
            "name": product.name,
            "category_id": product.category_id,
            "category_name": product.category.name,
            "supplier_id": product.supplier_id,
            "supplier_name": product.supplier.name if product.supplier else None,
            "supplier_code": product.supplier.code if product.supplier else None,
            "unit": commercial_unit,
            "catalog_unit": unit_info["catalog_unit"],
            "allow_fractional_purchase": allow_fractional,
            "unit_ambiguous": unit_info["unit_ambiguous"],
            "unit_warning": unit_info["unit_warning"],
            "units_per_box": product.units_per_box,
            "is_perishable": product.is_perishable,
            "current_stock": str(q2(stock.quantity)),
            "min_stock": str(q2(stock.min_stock)) if stock.min_stock is not None else None,
            "max_stock": str(q2(stock.max_stock)) if stock.max_stock is not None else None,
            "lead_time_days": lead_time_days,
            "lead_time_source": lead_time_source,
            "avg_daily_demand": str(avg_daily_demand) if avg_daily_demand is not None else None,
            "demand_std_dev": str(demand_std) if demand_std is not None else None,
            "demand_cv": str(demand_cv) if demand_cv is not None else None,
            "weekly_trend_pct": str(trend_pct) if trend_pct is not None else None,
            "trend_direction": trend_dir,
            "days_of_coverage": (
                str(rec["days_of_coverage"])
                if rec["days_of_coverage"] is not None
                else None
            ),
            "estimated_stockout_date": rec["estimated_stockout_date"],
            "lead_time_demand": str(lead_time_demand) if lead_time_demand is not None else None,
            "lead_time_additional_demand": (
                str(rec["lead_time_additional_demand"])
                if rec["lead_time_additional_demand"] is not None
                else None
            ),
            "horizon_demand": str(horizon_demand) if horizon_demand is not None else None,
            "coverage_demand": str(coverage_demand) if coverage_demand is not None else None,
            "coverage_days": rec["coverage_days"],
            "next_day_demand": str(next_day_demand) if next_day_demand is not None else None,
            "next_week_demand": str(next_week_demand) if next_week_demand is not None else None,
            "next_month_demand": str(next_month_demand) if next_month_demand is not None else None,
            "safety_stock": str(rec["safety_stock"]) if rec["safety_stock"] is not None else None,
            "safety_stock_pct": str(safety_pct),
            "pending_orders": str(rec["pending_orders"]),
            "pending_order_numbers": (
                pending_info["order_numbers"] if pending_info else []
            ),
            "expected_receipt_date": (
                pending_info["next_expected_date"].isoformat()
                if (pending_info and pending_info["next_expected_date"])
                else None
            ),
            "theoretical_need": (
                str(theoretical_need) if theoretical_need is not None else None
            ),
            "additional_purchase_needed": (
                str(additional_needed) if additional_needed is not None else None
            ),
            "min_order_qty": (
                str(q2(min_order_qty)) if min_order_qty is not None else None
            ),
            "raw_recommended_qty": (
                str(rec["raw_recommended_qty"])
                if rec["raw_recommended_qty"] is not None
                else None
            ),
            "rounding_adjustment": (
                str(rec["rounding_adjustment"])
                if rec["rounding_adjustment"] is not None
                else None
            ),
            "recommended_reorder_qty": (
                str(rec["recommended_purchase_qty"])
                if rec["recommended_purchase_qty"] is not None
                else None
            ),
            "recommended_purchase_qty": (
                str(rec["recommended_purchase_qty"])
                if rec["recommended_purchase_qty"] is not None
                else None
            ),
            "needs_restock": rec["needs_restock"],
            "recommendation_status": rec["status"],
            "recommendation_label": rec["status_label"],
            "recommendation_priority": RECOMMENDATION_PRIORITY[rec["status"]],
            "recommendation_reason": rec["reason"],
            "stockout_risk": rec["stockout_risk"],
            "data_sufficient": data_sufficient,
            "active_days": window_data["active_sale_days"],
            "observed_days": observed_days,
            "confirmed_zero_days": window_data["confirmed_zero_days"],
            "missing_info_days": window_data["missing_info_days"],
            "effective_stockout_days": window_data["effective_stockout_days"],
            "data_staleness_days": staleness_days if latest_product_date is not None else None,
            "latest_product_sale_date": (
                latest_product_date.isoformat() if latest_product_date else None
            ),
            "window_units_sold": str(q2(total_window_units)),
            "recent_period_units": str(recent_period_units) if recent_period_units is not None else None,
            "previous_period_units": str(prev_period_units) if prev_period_units is not None else None,
            "method_used": method_used,
            "method_label": METHOD_LABELS.get(method_used, method_used),
            "method_note": method_note,
            "method_selection_reason": method_selection_reason,
            "fit_vs_freshness_note": fit_vs_freshness_note,
            "backtest_mae": str(selected_bt.mae) if selected_bt else None,
            "backtest_wape": (
                str(selected_bt.wape)
                if (selected_bt and selected_bt.wape is not None)
                else None
            ),
            "estimation_quality": quality_level,
            "estimation_quality_label": QUALITY_LABELS[quality_level],
            "quality_reasons": quality_reasons,
            # Proyección financiera (Decimal -> string para precisión)
            "unit_sale_price": (
                str(fin["unit_sale_price"])
                if fin["unit_sale_price"] is not None
                else None
            ),
            "unit_cost": str(fin["unit_cost"]) if fin["unit_cost"] is not None else None,
            "price_known": fin["unit_sale_price"] is not None,
            "cost_known": fin["cost_known"],
            "cost_basis_note": fin["cost_basis_note"],
            "projected_revenue": (
                str(fin["projected_revenue"])
                if fin["projected_revenue"] is not None
                else None
            ),
            "projected_cogs": (
                str(fin["projected_cogs"])
                if fin["projected_cogs"] is not None
                else None
            ),
            "projected_gross_profit": (
                str(fin["projected_gross_profit"])
                if fin["projected_gross_profit"] is not None
                else None
            ),
            "projected_gross_margin_pct": (
                str(fin["projected_gross_margin_pct"])
                if fin["projected_gross_margin_pct"] is not None
                else None
            ),
            "replenishment_investment": (
                str(fin["replenishment_investment"])
                if fin["replenishment_investment"] is not None
                else None
            ),
            "gross_profit_without_restock": (
                str(fin["gross_profit_without_restock"])
                if fin["gross_profit_without_restock"] is not None
                else None
            ),
            "gross_profit_with_restock": (
                str(fin["gross_profit_with_restock"])
                if fin["gross_profit_with_restock"] is not None
                else None
            ),
            "unrealized_revenue": (
                str(fin["unrealized_revenue"])
                if fin["unrealized_revenue"] is not None
                else None
            ),
            # Vista previa compacta para hover popover sin peticiones N+1
            "weekly_preview": combined_preview,
        }

        if include_detail:
            # Proyección enriquecida de próximas 4 semanas con ingresos y ganancias
            enriched_4w = []
            for w in next_4_weeks:
                w_u = to_dec(w["predicted_units"])
                w_rev = (
                    float(q2(w_u * fin["unit_sale_price"]))
                    if fin["unit_sale_price"] is not None
                    else None
                )
                w_gp = (
                    float(q2(w_u * (fin["unit_sale_price"] - fin["unit_cost"])))
                    if (fin["unit_sale_price"] is not None and fin["unit_cost"] is not None)
                    else None
                )
                enriched_4w.append(
                    {
                        **w,
                        "projected_revenue": w_rev,
                        "projected_gross_profit": w_gp,
                    }
                )

            item["detail"] = {
                "auto_report": auto_report,
                "coverage_days": rec["coverage_days"],
                "pending_orders": str(rec["pending_orders"]),
                "sellable_units_without_restock": (
                    str(fin["sellable_units_without_restock"])
                    if fin["sellable_units_without_restock"] is not None
                    else None
                ),
                "sellable_units_with_restock": (
                    str(fin["sellable_units_with_restock"])
                    if fin["sellable_units_with_restock"] is not None
                    else None
                ),
                "revenue_without_restock": (
                    str(fin["revenue_without_restock"])
                    if fin["revenue_without_restock"] is not None
                    else None
                ),
                "daily_history": window_data["daily_timeline"],
                "weekly_history": weekly_history,
                "monthly_history": self._build_monthly_history(
                    pair_daily_sales, reference_date
                ),
                "next_4_weeks": enriched_4w,
                "next_30_days": [
                    {"date": d.isoformat(), "predicted_units": float(q2(q))}
                    for d, q in forecast_30d
                ],
                "stockout_history": [
                    {
                        "date": r.date.isoformat(),
                        "source": r.source,
                        "source_label": r.get_source_display(),
                        "note": r.note,
                        "had_sales_same_day": (
                            r.date in pair_daily_sales
                            and pair_daily_sales[r.date]["qty"] > ZERO
                        ),
                    }
                    for r in stockout_records[-30:]
                ],
                "prefilled_stockout_warning": window_data["prefilled_stockout_warning"],
                "method_comparison": [
                    {
                        "method": b.method,
                        "label": METHOD_LABELS.get(b.method, b.method),
                        "mae": str(b.mae),
                        "wape": str(b.wape) if b.wape is not None else None,
                        "evaluated_points": b.evaluated_points,
                        "selected": b.method == method_used,
                    }
                    for b in backtest_scores
                ],
            }

        return item

    def run(self, include_detail: bool = False) -> dict:
        # 1. Determinar fecha más reciente con datos antes de recortar la ventana
        daily_sales_all, store_days_all, latest_data_date = (
            self._load_sales_and_activity(max_date=self.explicit_reference_date)
        )

        if self.explicit_reference_date is not None:
            reference_date = self.explicit_reference_date
        elif latest_data_date is not None:
            reference_date = latest_data_date
        else:
            reference_date = self.current_date

        # Si explicit_reference_date no se pasó, daily_sales_all ya llega hasta latest_data_date
        stockouts_map = self._load_stockouts(max_date=reference_date)

        # Integración V3.0: pedidos pendientes relevantes para el horizonte + MOQ de proveedor preferido
        from purchasing.models import SupplierProduct
        from purchasing.services import get_relevant_pending_orders_by_pair

        max_cutoff = reference_date + timedelta(days=self.horizon_days + max(7, self.config.default_lead_time_days))
        pending_map = get_relevant_pending_orders_by_pair(self.store_ids, max_cutoff)
        moq_map: dict[int, Decimal] = {}
        for sp in SupplierProduct.objects.filter(is_available=True).order_by("-is_preferred", "unit_cost"):
            if sp.product_id not in moq_map and sp.min_order_qty > Decimal("1.00"):
                moq_map[sp.product_id] = sp.min_order_qty

        stocks_qs = StoreStock.objects.select_related(
            "store", "product", "product__category", "product__supplier"
        ).prefetch_related("product__store_prices").filter(
            store_id__in=self.store_ids, product__is_active=True
        )
        if self.category_id is not None:
            stocks_qs = stocks_qs.filter(product__category_id=self.category_id)
        if self.product_id is not None:
            stocks_qs = stocks_qs.filter(product_id=self.product_id)

        items: list[dict] = []
        categories_map: dict[int, str] = {}
        suppliers_map: dict[int, str] = {}

        # Acumuladores financieros en Decimal
        total_investment = ZERO_2
        total_projected_revenue = ZERO_2
        total_projected_revenue_matched = ZERO_2  # Ingresos de productos con costo conocido (base de margen consolidado)
        total_projected_cogs = ZERO_2
        total_projected_gp = ZERO_2
        total_unrealized_revenue = ZERO_2
        needing_restock = 0
        at_stockout_risk = 0
        excess_inventory = 0
        sufficient_stock = 0
        insufficient_data = 0
        unknown_cost_count = 0
        unknown_price_count = 0
        ambiguous_unit_count = 0
        recent_total_units = ZERO
        prev_total_units = ZERO

        for st in stocks_qs:
            categories_map[st.product.category_id] = st.product.category.name
            if st.product.supplier_id and st.product.supplier:
                suppliers_map[st.product.supplier_id] = st.product.supplier.name

            pair = (st.store_id, st.product_id)
            item = self._evaluate_stock_item(
                stock=st,
                pair_daily_sales=daily_sales_all.get(pair, {}),
                store_days=store_days_all.get(st.store_id, set()),
                stockout_records=stockouts_map.get(pair, []),
                reference_date=reference_date,
                pending_info=pending_map.get(pair),
                min_order_qty=moq_map.get(st.product_id),
                include_detail=include_detail,
            )
            items.append(item)

            status_key = item["recommendation_status"]
            if status_key == "urgent_purchase":
                at_stockout_risk += 1
                needing_restock += 1
            elif status_key == "recommended_restock":
                needing_restock += 1
            elif status_key == "excess_inventory":
                excess_inventory += 1
            elif status_key == "sufficient_stock":
                sufficient_stock += 1
            else:
                insufficient_data += 1

            if not item["cost_known"]:
                unknown_cost_count += 1
            if not item["price_known"]:
                unknown_price_count += 1
            if item["unit_ambiguous"]:
                ambiguous_unit_count += 1
            if item["replenishment_investment"] is not None:
                total_investment += Decimal(item["replenishment_investment"])
            if item["projected_revenue"] is not None:
                total_projected_revenue += Decimal(item["projected_revenue"])
            if item["projected_cogs"] is not None:
                total_projected_cogs += Decimal(item["projected_cogs"])
            if item["projected_gross_profit"] is not None:
                total_projected_gp += Decimal(item["projected_gross_profit"])
                if item["projected_revenue"] is not None:
                    total_projected_revenue_matched += Decimal(item["projected_revenue"])
            if item["unrealized_revenue"] is not None:
                total_unrealized_revenue += Decimal(item["unrealized_revenue"])
            if item["recent_period_units"] is not None and item["previous_period_units"] is not None:
                recent_total_units += Decimal(item["recent_period_units"])
                prev_total_units += Decimal(item["previous_period_units"])

        # Margen bruto consolidado: ganancia bruta total / ingresos correspondientes (NUNCA promedio simple)
        consolidated_gross_margin_pct = (
            q2((total_projected_gp / total_projected_revenue_matched) * HUNDRED)
            if total_projected_revenue_matched > ZERO
            else None
        )

        # Orden por defecto: urgencia primero, luego ganancia potencial descendente
        items.sort(
            key=lambda x: (
                x["recommendation_priority"],
                -(
                    Decimal(x["projected_gross_profit"])
                    if x["projected_gross_profit"] is not None
                    else Decimal("-1")
                ),
                x["store_code"],
                x["sku"],
            )
        )

        # Tendencia comercial agregada
        if prev_total_units > ZERO:
            comm_trend_pct = q1(
                ((recent_total_units - prev_total_units) / prev_total_units) * HUNDRED
            )
            if comm_trend_pct >= Decimal("5.0"):
                comm_trend_dir = "up"
            elif comm_trend_pct <= Decimal("-5.0"):
                comm_trend_dir = "down"
            else:
                comm_trend_dir = "stable"
        else:
            comm_trend_pct = None
            comm_trend_dir = "insufficient_data"

        # Frescura de datos
        if latest_data_date is None:
            staleness_days = None
            is_stale = False
            freshness_warning = (
                "No existen ventas registradas en las tiendas seleccionadas."
            )
        else:
            staleness_days = max(0, (self.current_date - latest_data_date).days)
            is_stale = staleness_days > 7
            if is_stale:
                freshness_warning = (
                    f"Los datos más recientes corresponden al {latest_data_date.isoformat()} "
                    f"(hace {staleness_days} días respecto a la fecha actual {self.current_date.isoformat()}). "
                    f"El análisis usa {reference_date.isoformat()} como fecha de referencia histórica."
                )
            elif reference_date != self.current_date:
                freshness_warning = (
                    f"Analizando fecha de referencia histórica {reference_date.isoformat()} "
                    f"(fecha actual del sistema: {self.current_date.isoformat()})."
                )
            else:
                freshness_warning = None

        methodology = {
            "avg_daily_demand": (
                f"Promedio diario sobre días observados en los últimos {self.history_days} días "
                "(diferenciando días sin ventas confirmadas de días sin información o con agotamiento)."
            ),
            "forecast_selection": (
                "Selección interpretable entre media móvil, media ponderada, tendencia lineal amortiguada "
                "y estacionalidad semanal mediante validación temporal walk-forward (MAE / WAPE) sin fuga futura."
            ),
            "days_of_coverage": "Inventario disponible / Demanda promedio diaria estimada.",
            "recommended_reorder_qty": (
                "max(0, Demanda prevista en cobertura + Stock de seguridad - Inventario disponible - Pedidos pendientes), "
                "sin duplicar el plazo de entrega del proveedor y redondeado según la unidad de medida."
            ),
            "financial_projection": (
                "Ingresos y ganancia bruta proyectados usando precios y costos vigentes en Decimal. "
                "La inversión de reposición se calcula por separado del costo de ventas proyectado."
            ),
        }

        forecast_start_date = reference_date + timedelta(days=1)
        forecast_end_date = reference_date + timedelta(days=self.horizon_days)
        is_forecast_in_past = forecast_end_date < self.current_date
        if is_forecast_in_past:
            projection_mode = "historical_backtest"
            projection_mode_label = "Proyección histórica (período ya transcurrido)"
        elif reference_date < self.current_date:
            projection_mode = "historical_reference"
            projection_mode_label = "Proyección desde referencia histórica"
        else:
            projection_mode = "current_forward"
            projection_mode_label = "Proyección vigente"

        stock_basis_warning = (
            "El stock mostrado corresponde al inventario actual registrado en PostgreSQL "
            "(el sistema no reconstruye existencias históricas retroactivas a la fecha de referencia)."
            if reference_date != self.current_date
            else None
        )

        stores_qs = Store.objects.filter(id__in=self.store_ids).order_by("code")
        store_labels = [f"{s.code} · {s.name}" for s in stores_qs]
        if len(store_labels) == 1:
            store_scope_label = store_labels[0]
        elif len(store_labels) > 1:
            store_scope_label = f"Todas las tiendas autorizadas ({len(store_labels)})"
        else:
            store_scope_label = "Sin tiendas"

        return {
            "meta": {
                "current_date": self.current_date.isoformat(),
                "latest_data_date": (
                    latest_data_date.isoformat() if latest_data_date else None
                ),
                "reference_date": reference_date.isoformat(),
                "forecast_start_date": forecast_start_date.isoformat(),
                "forecast_end_date": forecast_end_date.isoformat(),
                "is_historical_reference": reference_date != self.current_date,
                "is_forecast_in_past": is_forecast_in_past,
                "projection_mode": projection_mode,
                "projection_mode_label": projection_mode_label,
                "stock_basis_warning": stock_basis_warning,
                "store_scope_label": store_scope_label,
                "staleness_days": staleness_days,
                "is_stale": is_stale,
                "freshness_warning": freshness_warning,
                "horizon": self.horizon,
                "horizon_days": self.horizon_days,
                "horizon_label": HORIZON_LABELS[self.horizon],
                "history_days": self.history_days,
                "method_configured": self.method_override or self.config.forecast_method,
                "safety_stock_pct": str(self.config.safety_stock_pct),
                "default_lead_time_days": self.config.default_lead_time_days,
                "coverage_alert_days": self.config.coverage_alert_days,
                "show_financial_projection": self.config.show_financial_projection,
                "show_purchase_recommendations": self.config.show_purchase_recommendations,
                "pending_orders_tracked": True,
                "disclaimer": (
                    "Las predicciones son estimaciones estadísticas basadas en historial disponible "
                    "y no garantizan ventas futuras."
                ),
            },
            "summary": {
                "total_products_analyzed": len(items),
                "products_needing_restock": needing_restock,
                "products_at_stockout_risk": at_stockout_risk,
                "products_with_excess_inventory": excess_inventory,
                "products_sufficient_stock": sufficient_stock,
                "products_insufficient_data": insufficient_data,
                "products_with_unknown_cost": unknown_cost_count,
                "products_with_unknown_price": unknown_price_count,
                "products_with_ambiguous_unit": ambiguous_unit_count,
                "total_recommended_investment": str(q2(total_investment)),
                "total_projected_revenue": str(q2(total_projected_revenue)),
                "total_projected_revenue_matched": str(
                    q2(total_projected_revenue_matched)
                ),
                "total_projected_cogs": str(q2(total_projected_cogs)),
                "total_projected_gross_profit": str(q2(total_projected_gp)),
                "consolidated_gross_margin_pct": (
                    str(consolidated_gross_margin_pct)
                    if consolidated_gross_margin_pct is not None
                    else None
                ),
                "total_unrealized_revenue": str(q2(total_unrealized_revenue)),
                "commercial_trend_direction": comm_trend_dir,
                "commercial_trend_pct": (
                    str(comm_trend_pct) if comm_trend_pct is not None else None
                ),
            },
            "filters_meta": {
                "categories": [
                    {"id": cid, "name": cname}
                    for cid, cname in sorted(categories_map.items(), key=lambda x: x[1])
                ],
                "suppliers": [
                    {"id": sid, "name": sname}
                    for sid, sname in sorted(suppliers_map.items(), key=lambda x: x[1])
                ],
            },
            "methodology": methodology,
            "items": items,
        }
