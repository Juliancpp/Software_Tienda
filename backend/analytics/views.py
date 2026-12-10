import csv
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO, StringIO

import openpyxl
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStoreAdminOrSuperAdmin, resolve_authorized_store_ids
from analytics.forecasting import DemandIntelligenceService
from cash_register.models import CashRegisterSession
from inventory.models import InventoryMovement, StockoutRecord, StoreStock
from products.models import Product
from sales.models import Sale, SaleItem


def _resolve_date_range(
    preset: str,
    date_from_str: str | None,
    date_to_str: str | None,
    store_ids: list[int] | None = None,
):
    today = timezone.localdate()
    if preset == "auto":
        curr_start = today.replace(day=1)
        has_current = Sale.objects.filter(
            store_id__in=store_ids or [],
            status=Sale.Status.COMPLETED,
            sold_at__date__gte=curr_start,
            sold_at__date__lte=today,
        ).exists()
        if has_current:
            return curr_start, today
        latest = (
            Sale.objects.filter(
                store_id__in=store_ids or [],
                status=Sale.Status.COMPLETED,
            )
            .order_by("-sold_at")
            .first()
        )
        if latest:
            latest_d = timezone.localtime(latest.sold_at).date()
            month_start = latest_d.replace(day=1)
            if month_start.month == 12:
                month_end = month_start.replace(year=month_start.year + 1, month=1, day=1) - timedelta(days=1)
            else:
                month_end = month_start.replace(month=month_start.month + 1, day=1) - timedelta(days=1)
            return month_start, month_end
        return curr_start, today
    if preset == "today":
        return today, today
    if preset == "yesterday":
        y = today - timedelta(days=1)
        return y, y
    if preset == "last_7_days":
        return today - timedelta(days=6), today
    if preset == "last_30_days":
        return today - timedelta(days=29), today
    if preset == "current_month":
        return today.replace(day=1), today
    if preset == "previous_month":
        first_curr = today.replace(day=1)
        last_prev = first_curr - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if preset == "custom" and date_from_str and date_to_str:
        return date.fromisoformat(date_from_str), date.fromisoformat(date_to_str)
    return today - timedelta(days=29), today


class DashboardAnalyticsView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        preset = request.query_params.get("preset", "auto")
        date_from, date_to = _resolve_date_range(
            preset,
            request.query_params.get("date_from"),
            request.query_params.get("date_to"),
            store_ids=store_ids,
        )

        sales_qs = Sale.objects.filter(
            store_id__in=store_ids,
            status=Sale.Status.COMPLETED,
            sold_at__date__gte=date_from,
            sold_at__date__lte=date_to,
        )
        items_qs = SaleItem.objects.filter(sale__in=sales_qs)

        revenue = Decimal("0.00")
        cogs = Decimal("0.00")
        units_sold = Decimal("0.00")
        pos_revenue = Decimal("0.00")
        pos_count = 0
        hist_count = 0

        for s in sales_qs:
            revenue += s.total
            if s.source == Sale.Source.POS:
                pos_revenue += s.total
                pos_count += 1
            else:
                hist_count += 1

        for it in items_qs.select_related("product", "product__category"):
            cogs += (it.quantity * it.unit_cost).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            units_sold += it.quantity

        gross_profit = revenue - cogs
        gross_margin_pct = (
            ((gross_profit / revenue) * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if revenue > 0
            else None
        )
        average_ticket = (
            (pos_revenue / Decimal(pos_count)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if pos_count > 0
            else None
        )

        stocks = StoreStock.objects.select_related("product").filter(store_id__in=store_ids)
        out_of_stock_count = stocks.filter(quantity__lte=0).count()
        low_stock_count = stocks.filter(
            quantity__gt=0, min_stock__isnull=False, quantity__lte=F("min_stock")
        ).count()
        available_products_count = stocks.filter(quantity__gt=0).values("product_id").distinct().count()
        inventory_value = sum(
            (
                (st.quantity * st.product.cost_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                for st in stocks
                if st.quantity > 0
            ),
            Decimal("0.00"),
        )
        active_products_count = Product.objects.filter(is_active=True).count()

        cash_diff = (
            CashRegisterSession.objects.filter(
                store_id__in=store_ids,
                status=CashRegisterSession.Status.CLOSED,
                closed_at__date__gte=date_from,
                closed_at__date__lte=date_to,
            ).aggregate(total=Sum("difference"))["total"]
            or Decimal("0.00")
        )

        # Series diarias (ingresos, costos, ganancia bruta, compras)
        daily_map: dict[str, dict] = {}
        for s in sales_qs:
            d_str = timezone.localtime(s.sold_at).date().isoformat()
            entry = daily_map.setdefault(
                d_str,
                {
                    "date": d_str,
                    "revenue": Decimal("0.00"),
                    "cogs": Decimal("0.00"),
                    "gross_profit": Decimal("0.00"),
                    "purchases": Decimal("0.00"),
                },
            )
            entry["revenue"] += s.total

        for it in items_qs.select_related("sale"):
            d_str = timezone.localtime(it.sale.sold_at).date().isoformat()
            entry = daily_map.get(d_str)
            if entry:
                entry["cogs"] += (it.quantity * it.unit_cost).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

        purchases_qs = InventoryMovement.objects.filter(
            store_id__in=store_ids,
            movement_type=InventoryMovement.MovementType.PURCHASE,
            movement_date__gte=date_from,
            movement_date__lte=date_to,
        )
        for p_mov in purchases_qs:
            d_str = p_mov.movement_date.isoformat()
            entry = daily_map.setdefault(
                d_str,
                {
                    "date": d_str,
                    "revenue": Decimal("0.00"),
                    "cogs": Decimal("0.00"),
                    "gross_profit": Decimal("0.00"),
                    "purchases": Decimal("0.00"),
                },
            )
            entry["purchases"] += p_mov.total_amount

        daily_series = []
        weekly_map: dict[str, Decimal] = {}
        for d_str in sorted(daily_map.keys()):
            e = daily_map[d_str]
            gp = e["revenue"] - e["cogs"]
            d_obj = date.fromisoformat(d_str)
            week_start = (d_obj - timedelta(days=d_obj.weekday())).isoformat()
            weekly_map[week_start] = weekly_map.get(week_start, Decimal("0.00")) + e["revenue"]
            daily_series.append(
                {
                    "date": d_str,
                    "revenue": float(e["revenue"]),
                    "cogs": float(e["cogs"]),
                    "gross_profit": float(gp),
                    "purchases": float(e["purchases"]),
                }
            )
        weekly_series = [
            {"week": f"Sem {w}", "revenue": float(val)}
            for w, val in sorted(weekly_map.items())
        ]

        # Ventas por categoría y por producto
        cat_map: dict[str, dict] = {}
        prod_map: dict[int, dict] = {}
        for it in items_qs.select_related("product", "product__category"):
            cname = it.product.category.name
            c_entry = cat_map.setdefault(
                cname, {"category": cname, "revenue": Decimal("0.00"), "units": Decimal("0.00")}
            )
            c_entry["revenue"] += it.line_total
            c_entry["units"] += it.quantity

            p_entry = prod_map.setdefault(
                it.product_id,
                {
                    "product_id": it.product_id,
                    "sku": it.product.sku,
                    "name": it.product.name,
                    "units": Decimal("0.00"),
                    "revenue": Decimal("0.00"),
                    "cogs": Decimal("0.00"),
                },
            )
            p_entry["units"] += it.quantity
            p_entry["revenue"] += it.line_total
            p_entry["cogs"] += (it.quantity * it.unit_cost).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

        sales_by_category = [
            {
                "category": v["category"],
                "revenue": float(v["revenue"]),
                "units": float(v["units"]),
            }
            for v in sorted(cat_map.values(), key=lambda x: x["revenue"], reverse=True)
        ]

        prod_list = []
        for v in prod_map.values():
            gp = v["revenue"] - v["cogs"]
            prod_list.append(
                {
                    "product_id": v["product_id"],
                    "sku": v["sku"],
                    "name": v["name"],
                    "units": float(v["units"]),
                    "revenue": float(v["revenue"]),
                    "gross_profit": float(gp),
                }
            )

        top_products = sorted(prod_list, key=lambda x: x["units"], reverse=True)[:5]
        bottom_products = sorted(prod_list, key=lambda x: x["units"])[:5]
        most_profitable_products = sorted(
            prod_list, key=lambda x: x["gross_profit"], reverse=True
        )[:5]

        # Comparación entre tiendas
        store_map: dict[int, dict] = {}
        for s in sales_qs.select_related("store"):
            st_e = store_map.setdefault(
                s.store_id,
                {
                    "store_id": s.store_id,
                    "store_code": s.store.code,
                    "store_name": s.store.name,
                    "revenue": Decimal("0.00"),
                    "transactions": 0,
                },
            )
            st_e["revenue"] += s.total
            st_e["transactions"] += 1
        store_comparison = [
            {
                "store_code": v["store_code"],
                "store_name": v["store_name"],
                "revenue": float(v["revenue"]),
                "transactions": v["transactions"],
            }
            for v in sorted(store_map.values(), key=lambda x: x["revenue"], reverse=True)
        ]

        # Métodos de pago
        pm_map: dict[str, dict] = {}
        for s in sales_qs:
            pm = s.payment_method
            e = pm_map.setdefault(
                pm,
                {
                    "method": pm,
                    "label": s.get_payment_method_display(),
                    "total": Decimal("0.00"),
                    "count": 0,
                },
            )
            e["total"] += s.total
            e["count"] += 1
        payment_methods = [
            {
                "method": v["method"],
                "label": v["label"],
                "total": float(v["total"]),
                "count": v["count"],
            }
            for v in pm_map.values()
        ]

        # Frecuencia de agotamientos
        stockout_counts = (
            StockoutRecord.objects.filter(
                store_id__in=store_ids,
                date__gte=date_from,
                date__lte=date_to,
            )
            .values("product__sku", "product__name")
            .annotate(days=Count("id"))
            .order_by("-days")[:10]
        )

        # Resumen compacto de inteligencia comercial (proyecciones separadas de datos reales)
        demand_data = DemandIntelligenceService(store_ids=store_ids).run(
            include_detail=False
        )
        upcoming_stockouts = [
            {
                "store_id": it["store_id"],
                "store_code": it["store_code"],
                "product_id": it["product_id"],
                "sku": it["sku"],
                "name": it["name"],
                "current_stock": it["current_stock"],
                "days_of_coverage": it["days_of_coverage"],
                "estimated_stockout_date": it["estimated_stockout_date"],
                "recommended_purchase_qty": it["recommended_purchase_qty"],
                "recommendation_status": it["recommendation_status"],
                "recommendation_label": it["recommendation_label"],
            }
            for it in demand_data["items"]
            if it["recommendation_status"] in ("urgent_purchase", "recommended_restock")
        ][:5]

        intelligence = {
            "reference_date": demand_data["meta"]["reference_date"],
            "latest_data_date": demand_data["meta"]["latest_data_date"],
            "is_stale": demand_data["meta"]["is_stale"],
            "freshness_warning": demand_data["meta"]["freshness_warning"],
            "horizon": demand_data["meta"]["horizon"],
            "horizon_label": demand_data["meta"]["horizon_label"],
            "products_needing_attention": demand_data["summary"]["products_needing_restock"],
            "products_at_stockout_risk": demand_data["summary"]["products_at_stockout_risk"],
            "products_with_excess_inventory": demand_data["summary"]["products_with_excess_inventory"],
            "recommended_investment": demand_data["summary"]["total_recommended_investment"],
            "projected_revenue": demand_data["summary"]["total_projected_revenue"],
            "projected_gross_profit": demand_data["summary"]["total_projected_gross_profit"],
            "unrealized_revenue": demand_data["summary"]["total_unrealized_revenue"],
            "commercial_trend_direction": demand_data["summary"]["commercial_trend_direction"],
            "commercial_trend_pct": demand_data["summary"]["commercial_trend_pct"],
            "upcoming_stockouts": upcoming_stockouts,
        }

        # Resumen ejecutivo determinista (reglas) + metas comerciales activas
        from analytics.product_intelligence import compute_executive_summary
        from finance.services import compute_commercial_goals_progress

        executive_summary = compute_executive_summary(
            store_ids=store_ids,
            revenue=revenue,
            gross_profit=gross_profit,
            gross_margin_pct=gross_margin_pct,
            intelligence=intelligence,
            out_of_stock_count=out_of_stock_count,
        )
        goals = compute_commercial_goals_progress(store_ids)

        return Response(
            {
                "date_from": date_from.isoformat(),
                "date_to": date_to.isoformat(),
                "kpis": {
                    "revenue": str(revenue),
                    "cogs": str(cogs),
                    "gross_profit": str(gross_profit),
                    "gross_margin_pct": str(gross_margin_pct)
                    if gross_margin_pct is not None
                    else None,
                    "units_sold": str(units_sold),
                    "real_transactions_count": pos_count,
                    "historical_records_count": hist_count,
                    "average_ticket": str(average_ticket)
                    if average_ticket is not None
                    else None,
                    "active_products_count": active_products_count,
                    "available_products_count": available_products_count,
                    "out_of_stock_count": out_of_stock_count,
                    "low_stock_count": low_stock_count,
                    "inventory_value": str(inventory_value),
                    "cash_differences_total": str(cash_diff),
                },
                "charts": {
                    "daily_series": daily_series,
                    "weekly_series": weekly_series,
                    "sales_by_category": sales_by_category,
                    "top_products": top_products,
                    "bottom_products": bottom_products,
                    "most_profitable_products": most_profitable_products,
                    "store_comparison": store_comparison,
                    "payment_methods": payment_methods,
                    "stockouts": list(stockout_counts),
                },
                "intelligence": intelligence,
                "executive_summary": executive_summary,
                "goals": goals,
            }
        )


def _parse_int_param(raw: str | None) -> int | None:
    if raw is None or raw == "" or raw == "all":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _parse_date_param(raw: str | None) -> tuple[date | None, str | None]:
    if not raw:
        return None, None
    try:
        return date.fromisoformat(raw.strip()), None
    except ValueError:
        return None, "Formato de fecha de referencia inválido. Usa AAAA-MM-DD."


class DemandForecastView(APIView):
    """Motor estadístico de inteligencia de demanda, reposición y proyección financiera."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        ref_date, date_err = _parse_date_param(
            request.query_params.get("reference_date")
        )
        if date_err:
            return Response({"detail": date_err}, status=status.HTTP_400_BAD_REQUEST)

        horizon = request.query_params.get("horizon") or None
        history_days = _parse_int_param(request.query_params.get("history_days"))
        method_override = request.query_params.get("method") or None
        category_id = _parse_int_param(request.query_params.get("category_id"))
        product_id = _parse_int_param(request.query_params.get("product_id"))

        service = DemandIntelligenceService(
            store_ids=store_ids,
            horizon=horizon,
            reference_date=ref_date,
            history_days=history_days,
            method_override=method_override,
            category_id=category_id,
            product_id=product_id,
        )
        result = service.run(include_detail=False)

        # Filtros secundarios sobre los ítems calculados (sin afectar summary global salvo filtrado)
        urgency = request.query_params.get("urgency", "").strip()
        quality = request.query_params.get("quality", "").strip()
        search = request.query_params.get("search", "").strip().lower()

        items = result["items"]
        if urgency and urgency != "all":
            if urgency == "needs_restock":
                items = [it for it in items if it["needs_restock"]]
            else:
                items = [it for it in items if it["recommendation_status"] == urgency]
        if quality and quality != "all":
            items = [it for it in items if it["estimation_quality"] == quality]
        if search:
            items = [
                it
                for it in items
                if search in it["name"].lower()
                or search in it["sku"].lower()
                or search in it["category_name"].lower()
                or (it["supplier_name"] and search in it["supplier_name"].lower())
            ]

        result["items"] = items
        return Response(result)


class DemandProductDetailView(APIView):
    """Informe individual completo de demanda, historial, proyección y rentabilidad."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request, product_id: int):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        ref_date, date_err = _parse_date_param(
            request.query_params.get("reference_date")
        )
        if date_err:
            return Response({"detail": date_err}, status=status.HTTP_400_BAD_REQUEST)

        horizon = request.query_params.get("horizon") or None
        history_days = _parse_int_param(request.query_params.get("history_days"))
        method_override = request.query_params.get("method") or None

        service = DemandIntelligenceService(
            store_ids=store_ids,
            horizon=horizon,
            reference_date=ref_date,
            history_days=history_days,
            method_override=method_override,
            product_id=product_id,
        )
        result = service.run(include_detail=True)
        if not result["items"]:
            return Response(
                {
                    "detail": "No se encontró inventario registrado para este producto en la tienda seleccionada."
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "meta": result["meta"],
                "item": result["items"][0],
                "all_store_items": result["items"],
            }
        )


class PurchasePlanExportView(APIView):
    """Exporta el plan de compras recomendado a Excel (.xlsx) o CSV sin registrar compras."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        ref_date, date_err = _parse_date_param(
            request.query_params.get("reference_date")
        )
        if date_err:
            return Response({"detail": date_err}, status=status.HTTP_400_BAD_REQUEST)

        horizon = request.query_params.get("horizon") or None
        history_days = _parse_int_param(request.query_params.get("history_days"))
        fmt = (request.query_params.get("export_format") or request.query_params.get("format") or "xlsx").lower()
        selected_raw = request.query_params.get("selected", "").strip()
        selected_pairs: set[tuple[int, int]] | None = None
        if selected_raw:
            selected_pairs = set()
            for token in selected_raw.split(","):
                parts = token.strip().split(":")
                if len(parts) == 2:
                    try:
                        selected_pairs.add((int(parts[0]), int(parts[1])))
                    except ValueError:
                        continue

        service = DemandIntelligenceService(
            store_ids=store_ids,
            horizon=horizon,
            reference_date=ref_date,
            history_days=history_days,
        )
        result = service.run(include_detail=False)

        plan_items = []
        for it in result["items"]:
            rec_qty = (
                Decimal(it["recommended_purchase_qty"])
                if it["recommended_purchase_qty"] is not None
                else Decimal("0")
            )
            if selected_pairs is not None:
                if (it["store_id"], it["product_id"]) not in selected_pairs:
                    continue
            elif rec_qty <= 0:
                continue
            plan_items.append(it)

        plan_items.sort(
            key=lambda x: (
                x["supplier_name"] or "Sin proveedor",
                x["recommendation_priority"],
                x["store_code"],
                x["sku"],
            )
        )

        headers = [
            "Tienda",
            "Proveedor",
            "SKU",
            "Producto",
            "Unidad",
            "Stock actual",
            "Demanda prevista",
            "Compra recomendada",
            "Costo unitario (USD)",
            "Inversión estimada (USD)",
            "Ganancia bruta potencial (USD)",
            "Prioridad",
            "Calidad estimación",
            "Motivo",
        ]

        rows = []
        for it in plan_items:
            rows.append(
                [
                    f"{it['store_code']} - {it['store_name']}",
                    it["supplier_name"] or "Sin proveedor asignado",
                    it["sku"],
                    it["name"],
                    it["unit"],
                    it["current_stock"],
                    it["horizon_demand"] or "N/D",
                    it["recommended_purchase_qty"] or "0",
                    it["unit_cost"] or "No disponible",
                    it["replenishment_investment"] or "No disponible",
                    it["gross_profit_with_restock"] or "No disponible",
                    it["recommendation_label"],
                    it["estimation_quality_label"],
                    it["recommendation_reason"],
                ]
            )

        ref_tag = result["meta"]["reference_date"]
        if fmt == "csv":
            buf = StringIO()
            writer = csv.writer(buf)
            writer.writerow(headers)
            writer.writerows(rows)
            resp = HttpResponse(
                "\ufeff" + buf.getvalue(),
                content_type="text/csv; charset=utf-8",
            )
            resp["Content-Disposition"] = (
                f'attachment; filename="plan_compras_{ref_tag}.csv"'
            )
            return resp

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Plan de compras"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        resp = HttpResponse(
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = (
            f'attachment; filename="plan_compras_{ref_tag}.xlsx"'
        )
        return resp


class ProductIntelligenceView(APIView):
    """Hub de Inteligencia de Productos: ABC-XYZ, inventario estancado, comprados juntos y mapa de calor."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        from analytics.product_intelligence import (
            compute_abc_xyz,
            compute_market_basket,
            compute_sales_heatmap,
            compute_stagnant_inventory,
        )

        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        section = request.query_params.get("section", "abc_xyz")
        preset = request.query_params.get("preset", "auto")
        date_from, date_to = _resolve_date_range(
            preset,
            request.query_params.get("date_from"),
            request.query_params.get("date_to"),
            store_ids=store_ids,
        )

        if section == "abc_xyz":
            metric = request.query_params.get("metric", "revenue")
            a_raw = request.query_params.get("a_threshold")
            b_raw = request.query_params.get("b_threshold")
            x_raw = request.query_params.get("x_cv")
            y_raw = request.query_params.get("y_cv")
            return Response(
                compute_abc_xyz(
                    store_ids=store_ids,
                    date_from=date_from,
                    date_to=date_to,
                    metric=metric,
                    a_threshold=Decimal(a_raw) if a_raw else None,
                    b_threshold=Decimal(b_raw) if b_raw else None,
                    x_cv=Decimal(x_raw) if x_raw else None,
                    y_cv=Decimal(y_raw) if y_raw else None,
                )
            )
        if section == "stagnant":
            days = _parse_int_param(request.query_params.get("days")) or 30
            return Response(compute_stagnant_inventory(store_ids=store_ids, days=days))
        if section == "basket":
            min_sup = Decimal(request.query_params.get("min_support", "2.0"))
            min_conf = Decimal(request.query_params.get("min_confidence", "15.0"))
            return Response(
                compute_market_basket(
                    store_ids=store_ids,
                    date_from=date_from if preset != "auto" else None,
                    date_to=date_to if preset != "auto" else None,
                    min_support_pct=min_sup,
                    min_confidence_pct=min_conf,
                )
            )
        if section == "heatmap":
            return Response(
                compute_sales_heatmap(
                    store_ids=store_ids,
                    date_from=date_from if preset != "auto" else None,
                    date_to=date_to if preset != "auto" else None,
                )
            )
        return Response({"detail": "Sección no válida."}, status=status.HTTP_400_BAD_REQUEST)


class GlobalSearchView(APIView):
    """Buscador global (Ctrl+K) respetando estrictamente roles y aislamiento por tienda."""

    def get(self, request):
        from django.db.models import Q
        from purchasing.models import PurchaseOrder
        from sales.models import Customer
        from stores.models import Store
        from suppliers.models import Supplier

        q = request.query_params.get("q", "").strip()
        if len(q) < 2:
            return Response({"results": []})

        store_ids = resolve_authorized_store_ids(request.user)
        is_cashier = request.user.is_cashier
        results: list[dict] = []

        # Productos (para todos; sin costos)
        for p in Product.objects.filter(
            Q(name__icontains=q) | Q(sku__icontains=q) | Q(barcode__icontains=q),
            is_active=True,
        )[:6]:
            results.append(
                {
                    "type": "product",
                    "label": f"{p.sku} · {p.name}",
                    "sublabel": f"Precio: ${p.sale_price}",
                    "url": "/pos" if is_cashier else "/products",
                }
            )

        # Ventas (cajero solo sus ventas)
        sales_qs = Sale.objects.select_related("store").filter(
            store_id__in=store_ids, ticket_number__icontains=q
        )
        if is_cashier:
            sales_qs = sales_qs.filter(cashier=request.user)
        for s in sales_qs[:5]:
            results.append(
                {
                    "type": "sale",
                    "label": f"{s.ticket_number} (${s.total})",
                    "sublabel": f"{s.store.code} · {s.get_status_display()}",
                    "url": "/sales",
                }
            )

        # Clientes
        for c in Customer.objects.filter(
            Q(name__icontains=q) | Q(phone__icontains=q), is_active=True
        )[:5]:
            results.append(
                {
                    "type": "customer",
                    "label": c.name,
                    "sublabel": c.phone or f"{c.points_balance} pts",
                    "url": "/pos" if is_cashier else "/customers",
                }
            )

        if not is_cashier:
            for sup in Supplier.objects.filter(
                Q(name__icontains=q) | Q(code__icontains=q), is_active=True
            )[:5]:
                results.append(
                    {
                        "type": "supplier",
                        "label": f"{sup.code} · {sup.name}",
                        "sublabel": f"Entrega: {sup.delivery_days}d",
                        "url": "/suppliers",
                    }
                )
            for st in Store.objects.filter(
                id__in=store_ids
            ).filter(Q(name__icontains=q) | Q(code__icontains=q))[:4]:
                results.append(
                    {
                        "type": "store",
                        "label": f"{st.code} · {st.name}",
                        "sublabel": st.neighborhood or "Tienda activa",
                        "url": "/stores",
                    }
                )
            for po in PurchaseOrder.objects.select_related("supplier").filter(
                store_id__in=store_ids, order_number__icontains=q
            )[:5]:
                results.append(
                    {
                        "type": "purchase_order",
                        "label": f"{po.order_number} (${po.total})",
                        "sublabel": f"{po.supplier.name} · {po.get_status_display()}",
                        "url": "/purchases",
                    }
                )

        return Response({"results": results})


class ReportsCenterExportView(APIView):
    """Centro unificado de exportación profesional (PDF, Excel, CSV) para administradores."""

    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        from analytics.product_intelligence import compute_abc_xyz, compute_stagnant_inventory
        from finance.models import Expense
        from finance.pdf_utils import build_simple_pdf
        from finance.services import compute_break_even, compute_income_statement
        from inventory.models import InventoryLot, InventoryShrinkage, StockTransfer
        from purchasing.models import PurchaseOrder
        from purchasing.services import evaluate_suppliers
        from sales.models import Customer
        from stores.models import SystemSettings

        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        report_type = request.query_params.get("report_type", "income_statement")
        fmt = (request.query_params.get("export_format") or "pdf").lower()
        preset = request.query_params.get("preset", "auto")
        date_from, date_to = _resolve_date_range(
            preset,
            request.query_params.get("date_from"),
            request.query_params.get("date_to"),
            store_ids=store_ids,
        )
        settings_obj = SystemSettings.get_solo()
        today_str = timezone.localtime().strftime("%Y-%m-%d %H:%M")

        title = "Reporte Comercial"
        headers: list[str] = []
        rows: list[list[str]] = []
        kpis: list[tuple[str, str]] = []
        summary_lines: list[str] = []

        if report_type == "income_statement":
            data = compute_income_statement(store_ids, date_from, date_to)
            s = data["summary"]
            title = "Estado de Resultados Simplificado"
            kpis = [
                ("Ingresos netos", f"${s['net_revenue']}"),
                ("Ganancia bruta", f"${s['gross_profit']} ({s['gross_margin_pct'] or 'N/D'}%)"),
                ("Ganancia operativa", f"${s['operating_profit']} ({s['operating_margin_pct'] or 'N/D'}%)"),
            ]
            headers = ["Tienda", "Ingresos netos", "COGS", "Ganancia bruta", "Gastos op.", "Ganancia op."]
            rows = [
                [
                    f"{r['store_code']} {r['store_name']}",
                    f"${r['net_revenue']}",
                    f"${r['cogs']}",
                    f"${r['gross_profit']}",
                    f"${r['operating_expenses']}",
                    f"${r['operating_profit']}",
                ]
                for r in data["charts"]["store_profitability"]
            ]
            summary_lines = data["notes"]
        elif report_type == "break_even":
            data = compute_break_even(store_ids, date_from, date_to)
            m = data["metrics"]
            title = "Análisis de Punto de Equilibrio"
            kpis = [
                ("Costos fijos", f"${m['fixed_costs']}"),
                ("Margen contribución", f"{m['contribution_margin_pct'] or 'N/D'}%"),
                ("Punto equilibrio", f"${m['break_even_revenue']}" if m["break_even_revenue"] else "No alcanzable"),
            ]
            headers = ["Escenario", "Ingresos", "Ganancia operativa", "Cubre equilibrio"]
            rows = [
                [sc["label"], f"${sc['revenue']:.2f}", f"${sc['operating_profit']:.2f}", "Sí" if sc["covers_break_even"] else "No"]
                for sc in data["scenarios"]
            ]
            summary_lines = [data["explanation"]]
        elif report_type in ("abc", "xyz"):
            data = compute_abc_xyz(store_ids=store_ids, date_from=date_from, date_to=date_to)
            title = "Clasificación ABC-XYZ de Productos"
            headers = ["SKU", "Producto", "Categoría", "Ingresos", "Ganancia", "Part.%", "ABC", "XYZ", "CV"]
            rows = [
                [it["sku"], it["name"], it["category_name"], f"${it['revenue']}", f"${it['gross_profit']}", f"{it['share_pct']}%", it["abc_class"], it["xyz_class"], it["cv"] or "N/D"]
                for it in data["items"][:200]
            ]
            summary_lines = [f"{g['group']}: {g['count']} prod. - {g['recommendation']}" for g in data["abc_summary"]]
        elif report_type == "demand":
            data = DemandIntelligenceService(store_ids=store_ids).run(include_detail=False)
            s = data["summary"]
            title = f"Inteligencia de Demanda ({data['meta']['horizon_label']})"
            kpis = [
                ("Necesitan reposición", str(s["products_needing_restock"])),
                ("Inversión recomendada", f"${s['total_recommended_investment']}"),
                ("Ganancia bruta proy.", f"${s['total_projected_gross_profit']}"),
            ]
            headers = ["Tienda", "SKU", "Producto", "Stock", "Demanda", "Compra", "Inversión", "Estado"]
            rows = [
                [it["store_code"], it["sku"], it["name"], it["current_stock"], it["horizon_demand"] or "N/D", it["recommended_purchase_qty"] or "0", f"${it['replenishment_investment']}" if it["replenishment_investment"] else "N/D", it["recommendation_label"]]
                for it in data["items"]
            ]
            summary_lines = [data["meta"]["disclaimer"]]
        elif report_type == "expenses":
            exps = Expense.objects.select_related("store").filter(
                store_id__in=store_ids, expense_date__gte=date_from, expense_date__lte=date_to
            ).exclude(status=Expense.Status.VOIDED)
            title = "Reporte de Gastos Operativos"
            headers = ["Fecha", "Tienda", "Categoría", "Descripción", "Tipo", "Estado", "Importe"]
            rows = [
                [e.expense_date.isoformat(), e.store.code, e.get_category_display(), e.description, e.get_expense_type_display(), e.get_status_display(), f"${e.amount}"]
                for e in exps[:300]
            ]
        elif report_type == "shrinkage":
            shs = InventoryShrinkage.objects.select_related("store", "product").filter(
                store_id__in=store_ids, occurred_date__gte=date_from, occurred_date__lte=date_to
            )
            title = "Reporte de Mermas y Pérdidas"
            headers = ["Fecha", "Tienda", "SKU", "Producto", "Motivo", "Cantidad", "Costo total"]
            rows = [
                [s.occurred_date.isoformat(), s.store.code, s.product.sku, s.product.name, s.get_cause_display(), str(s.quantity), f"${s.total_cost}"]
                for s in shs[:300]
            ]
        elif report_type == "expiry":
            lots = InventoryLot.objects.select_related("store", "product").filter(
                store_id__in=store_ids, is_active=True, available_quantity__gt=0, expiration_date__isnull=False
            ).order_by("expiration_date")
            title = "Reporte de Lotes y Caducidad"
            headers = ["Tienda", "SKU", "Producto", "Lote", "Vencimiento", "Disponible", "Valor costo"]
            rows = [
                [l.store.code, l.product.sku, l.product.name, l.lot_number, l.expiration_date.isoformat(), str(l.available_quantity), f"${(l.available_quantity * l.unit_cost).quantize(Decimal('0.01'))}"]
                for l in lots[:300]
            ]
        elif report_type == "purchases":
            pos = PurchaseOrder.objects.select_related("store", "supplier").filter(store_id__in=store_ids)[:200]
            title = "Reporte de Órdenes de Compra"
            headers = ["Orden", "Fecha", "Tienda", "Proveedor", "Estado", "Entrega est.", "Total"]
            rows = [
                [po.order_number, po.order_date.isoformat(), po.store.code, po.supplier.name, po.get_status_display(), po.expected_delivery_date.isoformat() if po.expected_delivery_date else "-", f"${po.total}"]
                for po in pos
            ]
        elif report_type == "suppliers":
            evals = evaluate_suppliers(store_ids)
            title = "Evaluación de Proveedores"
            headers = ["Código", "Proveedor", "Órdenes", "Recibidas", "Puntuales", "Cumpl.%", "Retraso prom."]
            rows = [
                [e["supplier_code"], e["supplier_name"], str(e["total_orders"]), str(e["received_orders"]), str(e["on_time_deliveries"]), f"{e['fulfillment_pct']}%" if e["fulfillment_pct"] is not None else "Sin hist.", f"{e['avg_delay_days']}d" if e["avg_delay_days"] is not None else "N/D"]
                for e in evals
            ]
        elif report_type == "transfers":
            trs = StockTransfer.objects.select_related("from_store", "to_store").filter(
                Q(from_store_id__in=store_ids) | Q(to_store_id__in=store_ids)
            )[:200]
            title = "Reporte de Transferencias entre Tiendas"
            headers = ["Número", "Origen", "Destino", "Estado", "Creada"]
            rows = [
                [t.transfer_number, t.from_store.code, t.to_store.code, t.get_status_display(), timezone.localtime(t.created_at).strftime("%Y-%m-%d")]
                for t in trs
            ]
        elif report_type == "customers":
            custs = Customer.objects.filter(is_active=True)[:300]
            title = "Reporte de Clientes Frecuentes"
            headers = ["Nombre", "Teléfono", "Puntos", "Registro"]
            rows = [
                [c.name, c.phone or "-", str(c.points_balance), timezone.localtime(c.created_at).strftime("%Y-%m-%d")]
                for c in custs
            ]
        elif report_type == "cash_sessions":
            css = CashRegisterSession.objects.select_related("store", "opened_by").filter(store_id__in=store_ids)[:150]
            title = "Reporte de Cierres de Caja"
            headers = ["ID", "Tienda", "Apertura", "Estado", "Inicial", "Esperado", "Contado", "Diferencia"]
            rows = [
                [f"#{c.id}", c.store.code, timezone.localtime(c.opened_at).strftime("%Y-%m-%d %H:%M"), c.get_status_display(), f"${c.opening_amount}", f"${c.expected_cash}" if c.expected_cash is not None else "-", f"${c.counted_cash}" if c.counted_cash is not None else "-", f"${c.difference}" if c.difference is not None else "-"]
                for c in css
            ]
        elif report_type == "stagnant":
            data = compute_stagnant_inventory(store_ids=store_ids, days=30)
            title = "Reporte de Inventario Estancado (30 días)"
            kpis = [("Capital inmovilizado", f"${data['total_immobilized_capital']}")]
            headers = ["Tienda", "SKU", "Producto", "Stock", "Valor inv.", "Clasificación"]
            rows = [
                [it["store_code"], it["sku"], it["name"], it["current_stock"], f"${it['inventory_value']}" if it["inventory_value"] else "N/D", it["classification_label"]]
                for it in data["items"]
            ]
        else:
            # Default: sales & profitability summary
            sales_qs = Sale.objects.select_related("store").filter(
                store_id__in=store_ids, status=Sale.Status.COMPLETED, sold_at__date__gte=date_from, sold_at__date__lte=date_to
            )[:500]
            title = "Reporte de Ventas y Rentabilidad"
            headers = ["Ticket", "Fecha", "Tienda", "Origen", "Método", "Descuento", "Total"]
            rows = [
                [s.ticket_number, timezone.localtime(s.sold_at).strftime("%Y-%m-%d %H:%M"), s.store.code, s.get_source_display(), s.get_payment_method_display(), f"${s.discount_amount}", f"${s.total}"]
                for s in sales_qs
            ]

        filename_base = f"reporte_{report_type}_{date_from.isoformat()}"
        if fmt == "csv":
            buf = StringIO()
            w = csv.writer(buf)
            w.writerow(headers)
            w.writerows(rows)
            resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="{filename_base}.csv"'
            return resp

        if fmt == "xlsx":
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = title[:31]
            ws.append(headers)
            for r in rows:
                ws.append(r)
            buf = BytesIO()
            wb.save(buf)
            buf.seek(0)
            resp = HttpResponse(
                buf.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            resp["Content-Disposition"] = f'attachment; filename="{filename_base}.xlsx"'
            return resp

        pdf_bytes = build_simple_pdf(
            brand_name=settings_obj.app_name,
            title=title,
            subtitle=settings_obj.tagline,
            meta_lines=[
                f"Período: {date_from.isoformat()} al {date_to.isoformat()} | Generado: {today_str} (America/Guayaquil)",
            ],
            kpis=kpis,
            table_headers=headers,
            table_rows=rows,
            summary_lines=summary_lines,
            footer_note=settings_obj.receipt_footer_note,
        )
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{filename_base}.pdf"'
        return resp
