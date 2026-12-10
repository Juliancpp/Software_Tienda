from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError

from analytics.forecasting import (
    DemandIntelligenceService,
    HORIZON_DAYS_MAP,
    format_usd_es,
)
from products.models import Product
from stores.models import Store


class Command(BaseCommand):
    help = (
        "Diagnóstico reproducible de solo lectura del motor de predicción de demanda, "
        "recomendaciones de compra y cálculos financieros. No modifica la base de datos."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--store",
            type=str,
            default="all",
            help="Código de tienda (ej. T01), ID numérico o 'all' para todas las tiendas activas.",
        )
        parser.add_argument(
            "--product",
            type=str,
            default=None,
            help="Opcional: SKU (ej. P001) o ID numérico de un producto específico.",
        )
        parser.add_argument(
            "--horizon",
            type=str,
            choices=list(HORIZON_DAYS_MAP.keys()),
            default=None,
            help="Horizonte de análisis: daily, weekly o monthly (por defecto usa configuración).",
        )
        parser.add_argument(
            "--reference-date",
            type=str,
            default=None,
            help="Fecha de referencia histórica en formato AAAA-MM-DD (ej. 2026-11-30).",
        )
        parser.add_argument(
            "--history-days",
            type=int,
            default=None,
            help="Opcional: días de historial a considerar (7-365).",
        )

    def _resolve_stores(self, raw_store: str) -> list[int]:
        raw = (raw_store or "all").strip()
        if raw.lower() == "all":
            ids = list(Store.objects.filter(is_active=True).values_list("id", flat=True))
            if not ids:
                raise CommandError("No existen tiendas activas registradas.")
            return ids

        store = None
        if raw.isdigit():
            store = Store.objects.filter(pk=int(raw)).first()
        if store is None:
            store = Store.objects.filter(code__iexact=raw).first()
        if store is None:
            raise CommandError(f"Tienda no encontrada: '{raw}'.")
        return [store.id]

    def _resolve_product_id(self, raw_product: str | None) -> int | None:
        if not raw_product:
            return None
        raw = raw_product.strip()
        prod = None
        if raw.isdigit():
            prod = Product.objects.filter(pk=int(raw)).first()
        if prod is None:
            prod = Product.objects.filter(sku__iexact=raw).first()
        if prod is None:
            raise CommandError(f"Producto no encontrado: '{raw}'.")
        return prod.id

    def handle(self, *args, **options):
        store_ids = self._resolve_stores(options["store"])
        product_id = self._resolve_product_id(options["product"])

        ref_date = None
        if options["reference_date"]:
            try:
                ref_date = date.fromisoformat(options["reference_date"].strip())
            except ValueError as exc:
                raise CommandError(
                    "Formato inválido en --reference-date. Usa AAAA-MM-DD."
                ) from exc

        service = DemandIntelligenceService(
            store_ids=store_ids,
            horizon=options["horizon"],
            reference_date=ref_date,
            history_days=options["history_days"],
            product_id=product_id,
        )
        result = service.run(include_detail=False)
        meta = result["meta"]
        summary = result["summary"]
        items = result["items"]

        sep = "=" * 96
        subsep = "-" * 96

        self.stdout.write(sep)
        self.stdout.write("DIAGNÓSTICO DE INTELIGENCIA DE DEMANDA Y VALIDACIÓN FINANCIERA (SOLO LECTURA)")
        self.stdout.write(sep)
        self.stdout.write(f"Ámbito de tiendas      : {meta['store_scope_label']}")
        self.stdout.write(f"Horizonte              : {meta['horizon_label']} ({meta['horizon_days']} días)")
        self.stdout.write(f"Historial analizado    : {meta['history_days']} días")
        self.stdout.write(f"Stock de seguridad cfg : {meta['safety_stock_pct']}%")
        self.stdout.write(f"Fecha actual sistema   : {meta['current_date']}")
        self.stdout.write(f"Último dato en BD      : {meta['latest_data_date'] or 'Sin ventas'}")
        self.stdout.write(f"Fecha de referencia    : {meta['reference_date']}")
        self.stdout.write(
            f"Ventana proyectada     : {meta['forecast_start_date']} al {meta['forecast_end_date']} "
            f"[{meta['projection_mode_label']}]"
        )
        if meta["freshness_warning"]:
            self.stdout.write(f"AVISO FRESCURA         : {meta['freshness_warning']}")
        if meta["stock_basis_warning"]:
            self.stdout.write(f"AVISO INVENTARIO       : {meta['stock_basis_warning']}")
        self.stdout.write(subsep)

        warnings_list: list[str] = []

        for idx, it in enumerate(items, start=1):
            unit_tag = it["unit"]
            if it["unit_ambiguous"]:
                unit_tag = f"{it['unit']} (catálogo: {it['catalog_unit']} -> envase indivisible)"
                warnings_list.append(f"[{it['store_code']} {it['sku']}] {it['unit_warning']}")
            if not it["data_sufficient"]:
                warnings_list.append(
                    f"[{it['store_code']} {it['sku']} {it['name']}] Datos insuficientes "
                    f"({it['observed_days']} días observados)."
                )
            if not it["cost_known"]:
                warnings_list.append(
                    f"[{it['store_code']} {it['sku']} {it['name']}] Costo unitario desconocido o $0,00 "
                    "(excluido de COGS, ganancia bruta e inversión)."
                )
            if not it["price_known"]:
                warnings_list.append(
                    f"[{it['store_code']} {it['sku']} {it['name']}] Precio de venta desconocido o $0,00."
                )

            self.stdout.write(
                f"{idx:02d}. [{it['store_code']}] {it['sku']} - {it['name']} | Unidad: {unit_tag}"
            )
            self.stdout.write(
                f"    Método           : {it['method_label']} | Calidad: {it['estimation_quality_label']} "
                f"| Obs: {it['observed_days']}d (ventas={it['active_days']}d, cero={it['confirmed_zero_days']}d, "
                f"sin_info={it['missing_info_days']}d, agotado={it['effective_stockout_days']}d)"
            )
            self.stdout.write(f"    Motivo selección : {it['method_selection_reason']}")
            if it["backtest_mae"] is not None:
                self.stdout.write(
                    f"    Error histórico  : MAE={it['backtest_mae']} | WAPE={it['backtest_wape'] or 'N/D'}%"
                )
            self.stdout.write(
                f"    Demanda          : prom_diario={it['avg_daily_demand'] or 'N/D'} | "
                f"horizonte({meta['horizon_days']}d)={it['horizon_demand'] or 'N/D'} | "
                f"+plazo_entrega({it['lead_time_days']}d)={it['lead_time_additional_demand'] or '0.00'} "
                f"=> cobertura({it['coverage_days']}d)={it['coverage_demand'] or 'N/D'}"
            )
            self.stdout.write(
                f"    Compra sugerida  : cobertura({it['coverage_demand'] or 'N/D'}) "
                f"+ seg({it['safety_stock'] or 'N/D'}) "
                f"- stock({it['current_stock']}) "
                f"- pend({it['pending_orders']}) "
                f"= bruto({it['raw_recommended_qty'] or 'N/D'}) "
                f"+ redond({it['rounding_adjustment'] or '0.00'}) "
                f"=> FINAL={it['recommended_purchase_qty'] or 'N/D'} [{it['recommendation_label']}]"
            )
            self.stdout.write(
                f"    Economía unit.   : precio={it['unit_sale_price'] or 'N/D'} | "
                f"costo={it['unit_cost'] or 'NO REGISTRADO'} | "
                f"cobertura_actual={it['days_of_coverage'] or 'N/D'} d"
            )
            self.stdout.write(
                f"    Financiero ({meta['horizon']}): "
                f"ingresos={it['projected_revenue'] or 'N/D'} | "
                f"cogs={it['projected_cogs'] or 'N/D'} | "
                f"ganancia_bruta={it['projected_gross_profit'] or 'N/D'} | "
                f"margen={it['projected_gross_margin_pct'] or 'N/D'}% | "
                f"inversión_reposición={it['replenishment_investment'] or 'N/D'}"
            )

        self.stdout.write(sep)
        self.stdout.write("TOTALES CONSOLIDADOS")
        self.stdout.write(subsep)
        rev_tot = Decimal(summary["total_projected_revenue"])
        rev_matched = Decimal(summary["total_projected_revenue_matched"])
        cogs_tot = Decimal(summary["total_projected_cogs"])
        gp_tot = Decimal(summary["total_projected_gross_profit"])
        inv_tot = Decimal(summary["total_recommended_investment"])
        reconcile_diff = (rev_matched - cogs_tot) - gp_tot

        self.stdout.write(f"Productos analizados          : {summary['total_products_analyzed']}")
        self.stdout.write(f"Necesitan reposición          : {summary['products_needing_restock']}")
        self.stdout.write(f"Riesgo de agotamiento (urg.)  : {summary['products_at_stockout_risk']}")
        self.stdout.write(f"Stock suficiente              : {summary['products_sufficient_stock']}")
        self.stdout.write(f"Exceso de inventario          : {summary['products_with_excess_inventory']}")
        self.stdout.write(f"Datos insuficientes           : {summary['products_insufficient_data']}")
        self.stdout.write(f"Ingresos proyectados totales  : {format_usd_es(rev_tot)} ({rev_tot})")
        self.stdout.write(f"Ingresos base margen (c/costo): {format_usd_es(rev_matched)} ({rev_matched})")
        self.stdout.write(f"Costo de ventas proyectado    : {format_usd_es(cogs_tot)} ({cogs_tot})")
        self.stdout.write(f"Ganancia bruta proyectada     : {format_usd_es(gp_tot)} ({gp_tot})")
        self.stdout.write(
            f"Margen bruto consolidado      : {summary['consolidated_gross_margin_pct'] or 'N/D'}% "
            "(ganancia bruta total / ingresos con costo conocido × 100)"
        )
        self.stdout.write(f"Inversión total recomendada   : {format_usd_es(inv_tot)} ({inv_tot})")
        self.stdout.write(
            f"Verificación aritmética       : (Ingresos_base - COGS) - Ganancia = {reconcile_diff} "
            f"[{'OK' if reconcile_diff == Decimal('0.00') else 'REVISAR'}]"
        )

        if warnings_list:
            self.stdout.write(sep)
            self.stdout.write(f"ADVERTENCIAS DETECTADAS ({len(warnings_list)})")
            self.stdout.write(subsep)
            for w in warnings_list:
                self.stdout.write(f"  * {w}")
        self.stdout.write(sep)
