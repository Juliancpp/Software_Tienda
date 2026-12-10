from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from analytics.forecasting import (
    DemandIntelligenceService,
    compute_financial_projection,
    compute_purchase_recommendation,
    evaluate_methods_walk_forward,
    predict_linear_trend,
    predict_moving_average,
    predict_weighted_moving_average,
    resolve_commercial_unit,
    round_purchase_quantity,
)
from inventory.models import InventoryMovement, StockoutRecord, StoreStock
from products.models import Category, Product
from sales.models import Sale, SaleItem
from stores.models import DemandPlanningSettings, Store
from suppliers.models import Supplier

TZ = ZoneInfo("America/Guayaquil")


class ForecastingMathUnitTests(TestCase):
    """Pruebas unitarias puras del motor estadístico y financiero."""

    def test_constant_demand_prediction(self):
        base = date(2026, 11, 1)
        obs = [(base + timedelta(days=i), Decimal("10")) for i in range(14)]
        start = date(2026, 11, 15)

        ma = predict_moving_average(obs, start, 7)
        wma = predict_weighted_moving_average(obs, start, 7)
        trend = predict_linear_trend(obs, start, 7)

        self.assertEqual(len(ma), 7)
        self.assertEqual(sum((q for _, q in ma), Decimal("0")), Decimal("70.0000"))
        self.assertEqual(sum((q for _, q in wma), Decimal("0")), Decimal("70.0000"))
        self.assertAlmostEqual(
            float(sum((q for _, q in trend), Decimal("0"))), 70.0, delta=0.5
        )

    def test_increasing_trend_prediction(self):
        base = date(2026, 11, 1)
        obs = [
            (base + timedelta(days=i), Decimal(str(5 + i * 2)))
            for i in range(14)
        ]
        start = date(2026, 11, 15)
        preds = predict_linear_trend(obs, start, 7)
        # Demanda creciente: el pronóstico diario debe ser superior al promedio simple
        avg_obs = sum((q for _, q in obs), Decimal("0")) / Decimal(len(obs))
        self.assertGreater(preds[0][1], avg_obs)
        self.assertGreaterEqual(preds[-1][1], preds[0][1])

    def test_decreasing_trend_prediction_non_negative(self):
        base = date(2026, 11, 1)
        obs = [
            (base + timedelta(days=i), Decimal(str(max(1, 30 - i * 2))))
            for i in range(14)
        ]
        start = date(2026, 11, 15)
        preds = predict_linear_trend(obs, start, 14)
        avg_obs = sum((q for _, q in obs), Decimal("0")) / Decimal(len(obs))
        self.assertLess(preds[-1][1], avg_obs)
        # Nunca debe producir cantidades negativas
        for _, q in preds:
            self.assertGreaterEqual(q, Decimal("0"))

    def test_walk_forward_validation_is_causal_and_computes_mae_wape(self):
        base = date(2026, 11, 1)
        obs = [(base + timedelta(days=i), Decimal("12")) for i in range(16)]
        scores = evaluate_methods_walk_forward(
            obs, ["moving_average", "weighted_moving_average", "linear_trend"]
        )
        self.assertTrue(len(scores) >= 2)
        self.assertEqual(scores[0].mae, Decimal("0.00"))
        self.assertEqual(scores[0].wape, Decimal("0.0"))

    def test_safety_stock_and_non_negative_recommendation(self):
        # Caso 1: requiere compra (45 + 9 - 12 = 42)
        rec = compute_purchase_recommendation(
            data_sufficient=True,
            current_stock=Decimal("12"),
            min_stock=Decimal("5"),
            max_stock=None,
            avg_daily_demand=Decimal("6.43"),
            horizon_days=7,
            horizon_demand=Decimal("45.00"),
            coverage_demand=Decimal("45.00"),
            lead_time_days=0,
            lead_time_demand=Decimal("0.00"),
            safety_stock_pct=Decimal("20.00"),
            coverage_alert_days=7,
            reference_date=date(2026, 11, 30),
            unit="unidad",
        )
        self.assertEqual(rec["safety_stock"], Decimal("9.00"))
        self.assertEqual(rec["recommended_purchase_qty"], Decimal("42"))
        self.assertIn("42", rec["reason"])

        # Caso 2: stock muy alto -> nunca negativo
        rec_excess = compute_purchase_recommendation(
            data_sufficient=True,
            current_stock=Decimal("500"),
            min_stock=None,
            max_stock=None,
            avg_daily_demand=Decimal("2.00"),
            horizon_days=7,
            horizon_demand=Decimal("14.00"),
            coverage_demand=Decimal("14.00"),
            lead_time_days=0,
            lead_time_demand=Decimal("0.00"),
            safety_stock_pct=Decimal("20.00"),
            coverage_alert_days=7,
            reference_date=date(2026, 11, 30),
            unit="unidad",
        )
        self.assertEqual(rec_excess["recommended_purchase_qty"], Decimal("0.00"))
        self.assertEqual(rec_excess["status"], "excess_inventory")

    def test_financial_projection_profit_and_unknown_cost(self):
        fin = compute_financial_projection(
            predicted_units=Decimal("45.00"),
            current_stock=Decimal("12.00"),
            recommended_purchase_qty=Decimal("42.00"),
            unit_sale_price=Decimal("1.2000"),
            unit_cost=Decimal("0.8000"),
            cost_basis_note="Costos vigentes",
        )
        # Ingresos: 45 * 1.20 = 54.00; COGS: 45 * 0.80 = 36.00; Ganancia bruta: 18.00
        self.assertEqual(fin["projected_revenue"], Decimal("54.00"))
        self.assertEqual(fin["projected_cogs"], Decimal("36.00"))
        self.assertEqual(fin["projected_gross_profit"], Decimal("18.00"))
        # Inversión de reposición: 42 * 0.80 = 33.60 (distinta del costo de ventas!)
        self.assertEqual(fin["replenishment_investment"], Decimal("33.60"))
        # Sin reposición vende solo 12 u -> ganancia 12 * 0.40 = 4.80; ingresos no realizados = 33 * 1.20 = 39.60
        self.assertEqual(fin["gross_profit_without_restock"], Decimal("4.80"))
        self.assertEqual(fin["gross_profit_with_restock"], Decimal("18.00"))
        self.assertEqual(fin["unrealized_revenue"], Decimal("39.60"))

        # Costo desconocido (0 o None) -> NO asumir cero
        fin_unknown = compute_financial_projection(
            predicted_units=Decimal("20.00"),
            current_stock=Decimal("5.00"),
            recommended_purchase_qty=Decimal("19.00"),
            unit_sale_price=Decimal("2.0000"),
            unit_cost=Decimal("0.0000"),
            cost_basis_note="Costo no registrado",
        )
        self.assertFalse(fin_unknown["cost_known"])
        self.assertIsNone(fin_unknown["projected_cogs"])
        self.assertIsNone(fin_unknown["projected_gross_profit"])
        self.assertIsNone(fin_unknown["replenishment_investment"])
        self.assertEqual(fin_unknown["projected_revenue"], Decimal("40.00"))

    def test_lead_time_breakdown_and_packaged_unit_rounding_reconciliation(self):
        """
        Reproduce matemáticamente el caso observado en Cola 1.35 L:
        horizonte 7d = 51,00 + plazo de entrega 1d = 6,79 => cobertura 8d = 57,79;
        stock de seguridad (20% de 57,79) = 11,56; stock actual = 18;
        cálculo bruto = 57,79 + 11,56 - 18 = 51,35 -> redondeado a 52 unidades enteras.
        """
        rec = compute_purchase_recommendation(
            data_sufficient=True,
            current_stock=Decimal("18.00"),
            min_stock=None,
            max_stock=None,
            avg_daily_demand=Decimal("7.29"),
            horizon_days=7,
            horizon_demand=Decimal("51.00"),
            coverage_demand=Decimal("57.79"),
            lead_time_days=1,
            lead_time_demand=Decimal("6.79"),
            safety_stock_pct=Decimal("20.00"),
            coverage_alert_days=7,
            reference_date=date(2026, 11, 30),
            unit="unidad",
            allow_fractional=False,
        )
        self.assertEqual(rec["lead_time_additional_demand"], Decimal("6.79"))
        self.assertEqual(rec["safety_stock"], Decimal("11.56"))
        self.assertEqual(rec["raw_recommended_qty"], Decimal("51.35"))
        self.assertEqual(rec["rounding_adjustment"], Decimal("0.65"))
        self.assertEqual(rec["recommended_purchase_qty"], Decimal("52"))
        self.assertTrue(rec["needs_restock"])
        # Verifica reconciliación exacta: 51.00 + 6.79 + 11.56 - 18.00 = 51.35
        self.assertEqual(
            Decimal("51.00") + rec["lead_time_additional_demand"] + rec["safety_stock"] - Decimal("18.00"),
            rec["raw_recommended_qty"],
        )

        # Producto realmente a granel conserva decimales cuando allow_fractional=True
        self.assertEqual(
            round_purchase_quantity(Decimal("12.34"), "kg", allow_fractional=True),
            Decimal("12.34"),
        )
        # Envase con unidad 'litro' pero allow_fractional=False redondea a entero
        self.assertEqual(
            round_purchase_quantity(Decimal("51.35"), "litro", allow_fractional=False),
            Decimal("52"),
        )


class DemandIntelligenceIntegrationTests(TestCase):
    """Pruebas de integración ORM, permisos, aislamiento y anti-doble-conteo."""

    def setUp(self):
        self.store1 = Store.objects.create(code="T01", name="Tienda Norte")
        self.store2 = Store.objects.create(code="T02", name="Tienda Sur")
        self.cat = Category.objects.create(name="Bebidas")
        self.supplier = Supplier.objects.create(
            code="PV01", name="Distribuidora Uno", delivery_days=2
        )
        self.prod_regular = Product.objects.create(
            sku="P001",
            name="Cola 1L",
            category=self.cat,
            supplier=self.supplier,
            unit="unidad",
            cost_price=Decimal("0.8000"),
            sale_price=Decimal("1.2000"),
        )
        self.prod_no_cost = Product.objects.create(
            sku="P002",
            name="Producto Sin Costo",
            category=self.cat,
            unit="unidad",
            cost_price=Decimal("0.0000"),
            sale_price=Decimal("1.5000"),
        )
        self.prod_sparse = Product.objects.create(
            sku="P003",
            name="Producto Nuevo",
            category=self.cat,
            unit="unidad",
            cost_price=Decimal("0.5000"),
            sale_price=Decimal("1.0000"),
        )

        self.superadmin = User.objects.create_user(
            username="super", password="Password123!", role=User.Role.SUPERADMIN
        )
        self.admin1 = User.objects.create_user(
            username="admin1", password="Password123!", role=User.Role.STORE_ADMIN
        )
        self.admin1.assigned_stores.add(self.store1)
        self.cashier1 = User.objects.create_user(
            username="cajero1", password="Password123!", role=User.Role.CASHIER
        )
        self.cashier1.assigned_stores.add(self.store1)

        StoreStock.objects.create(
            store=self.store1,
            product=self.prod_regular,
            quantity=Decimal("10.00"),
            min_stock=Decimal("5.00"),
            initial_count_date=date(2026, 11, 1),
        )
        StoreStock.objects.create(
            store=self.store1,
            product=self.prod_no_cost,
            quantity=Decimal("5.00"),
            initial_count_date=date(2026, 11, 1),
        )
        StoreStock.objects.create(
            store=self.store1,
            product=self.prod_sparse,
            quantity=Decimal("8.00"),
            initial_count_date=date(2026, 11, 20),
        )
        StoreStock.objects.create(
            store=self.store2,
            product=self.prod_regular,
            quantity=Decimal("20.00"),
            initial_count_date=date(2026, 11, 1),
        )

    def _create_sale(
        self,
        *,
        store: Store,
        product: Product,
        sale_date: date,
        qty: Decimal,
        source: str = Sale.Source.POS,
        status: str = Sale.Status.COMPLETED,
        ticket: str,
        with_movement: bool = True,
        ext_row: int | None = None,
    ):
        unit_price = product.sale_price
        line_total = (qty * unit_price).quantize(Decimal("0.01"))
        sale = Sale.objects.create(
            ticket_number=ticket,
            store=store,
            source=source,
            status=status,
            payment_method=(
                Sale.PaymentMethod.HISTORICAL
                if source == Sale.Source.EXCEL_IMPORT
                else Sale.PaymentMethod.CASH
            ),
            subtotal=line_total,
            total=line_total,
            sold_at=datetime.combine(sale_date, time(12, 0), tzinfo=TZ),
            external_key=f"EXCEL:SALE:{ext_row}" if ext_row is not None else None,
        )
        SaleItem.objects.create(
            sale=sale,
            product=product,
            quantity=qty,
            unit_price=unit_price,
            unit_cost=product.cost_price,
            line_total=line_total,
        )
        if with_movement:
            InventoryMovement.objects.create(
                store=store,
                product=product,
                movement_type=InventoryMovement.MovementType.SALE,
                quantity=qty,
                unit_amount=unit_price,
                total_amount=line_total,
                source=(
                    InventoryMovement.Source.EXCEL_IMPORT
                    if source == Sale.Source.EXCEL_IMPORT
                    else InventoryMovement.Source.POS
                ),
                external_key=f"EXCEL:MOV:{ext_row}" if ext_row is not None else None,
                movement_date=sale_date,
                sale=sale,
            )
        return sale

    def test_insufficient_data_and_missing_days_not_zero(self):
        # Solo 2 días de venta para prod_sparse -> datos insuficientes
        for i in range(2):
            d = date(2026, 11, 20) + timedelta(days=i)
            self._create_sale(
                store=self.store1,
                product=self.prod_sparse,
                sale_date=d,
                qty=Decimal("4"),
                ticket=f"T-SP-{i}",
            )

        # 5 días alternados con venta para prod_regular (otros días sin registros en tienda)
        sale_days = [
            date(2026, 11, 1),
            date(2026, 11, 5),
            date(2026, 11, 10),
            date(2026, 11, 15),
            date(2026, 11, 20),
        ]
        for idx, d in enumerate(sale_days):
            self._create_sale(
                store=self.store1,
                product=self.prod_regular,
                sale_date=d,
                qty=Decimal("10"),
                ticket=f"T-REG-{idx}",
            )

        result = DemandIntelligenceService(
            store_ids=[self.store1.id],
            reference_date=date(2026, 11, 21),
            history_days=28,
        ).run(include_detail=True)

        by_sku = {it["sku"]: it for it in result["items"]}
        sparse = by_sku["P003"]
        self.assertFalse(sparse["data_sufficient"])
        self.assertEqual(sparse["estimation_quality"], "insufficient_data")
        self.assertEqual(sparse["recommendation_status"], "insufficient_data")

        regular = by_sku["P001"]
        # Solo los días donde la tienda operó (6 días: 5 de P001 + nov 21 de P003) cuentan;
        # los demás días sin actividad NO se convierten en cero ventas!
        self.assertGreater(regular["missing_info_days"], 15)
        # Promedio diario: 50u / 6 días observados (5 de 10u + nov 21 cero confirmado) = 8.33, NO 50/28=1.79!
        self.assertGreater(Decimal(regular["avg_daily_demand"]), Decimal("7.00"))

    def test_stockout_days_do_not_drag_demand_to_zero(self):
        base = date(2026, 11, 1)
        for i in range(6):
            self._create_sale(
                store=self.store1,
                product=self.prod_regular,
                sale_date=base + timedelta(days=i),
                qty=Decimal("10"),
                ticket=f"T-SO-{i}",
            )
        # Día 7: la tienda opera (vende P002), pero P001 está agotado (StockoutRecord sin ventas)
        day7 = base + timedelta(days=6)
        self._create_sale(
            store=self.store1,
            product=self.prod_no_cost,
            sale_date=day7,
            qty=Decimal("3"),
            ticket="T-SO-OTHER",
        )
        StockoutRecord.objects.create(
            store=self.store1,
            product=self.prod_regular,
            date=day7,
            source=StockoutRecord.Source.MANUAL,
            note="Sin stock en bodega",
        )

        res = DemandIntelligenceService(
            store_ids=[self.store1.id],
            reference_date=day7,
            history_days=14,
        ).run()
        p1 = next(it for it in res["items"] if it["sku"] == "P001")
        self.assertEqual(p1["effective_stockout_days"], 1)
        # El día agotado se excluye como censurado -> promedio sigue siendo 10.00/día
        self.assertEqual(Decimal(p1["avg_daily_demand"]), Decimal("10.00"))

    def test_no_double_counting_between_pos_excel_and_movements(self):
        base = date(2026, 11, 1)
        # 4 días importados (crean Sale + SaleItem + InventoryMovement con FK sale)
        for i in range(4):
            d = base + timedelta(days=i)
            self._create_sale(
                store=self.store1,
                product=self.prod_regular,
                sale_date=d,
                qty=Decimal("10"),
                source=Sale.Source.EXCEL_IMPORT,
                ticket=f"HIST-T01-{i}",
                with_movement=True,
                ext_row=100 + i,
            )
        # 1 día con venta POS + su InventoryMovement vinculado + 1 venta POS ANULADA
        day5 = base + timedelta(days=4)
        self._create_sale(
            store=self.store1,
            product=self.prod_regular,
            sale_date=day5,
            qty=Decimal("10"),
            source=Sale.Source.POS,
            ticket="POS-T01-OK",
            with_movement=True,
        )
        self._create_sale(
            store=self.store1,
            product=self.prod_regular,
            sale_date=day5,
            qty=Decimal("50"),
            source=Sale.Source.POS,
            status=Sale.Status.VOIDED,
            ticket="POS-T01-VOID",
            with_movement=True,
        )

        res = DemandIntelligenceService(
            store_ids=[self.store1.id],
            reference_date=day5,
            history_days=14,
        ).run()
        p1 = next(it for it in res["items"] if it["sku"] == "P001")
        # Exactamente 50 unidades (5 días * 10u), sin duplicar InventoryMovement y sin contar los 50u anulados
        self.assertEqual(Decimal(p1["window_units_sold"]), Decimal("50.00"))
        self.assertEqual(Decimal(p1["avg_daily_demand"]), Decimal("10.00"))

    def test_unknown_cost_not_assumed_zero_in_service(self):
        base = date(2026, 11, 1)
        for i in range(5):
            self._create_sale(
                store=self.store1,
                product=self.prod_no_cost,
                sale_date=base + timedelta(days=i),
                qty=Decimal("6"),
                ticket=f"T-NC-{i}",
            )
        res = DemandIntelligenceService(
            store_ids=[self.store1.id],
            reference_date=base + timedelta(days=4),
        ).run()
        p2 = next(it for it in res["items"] if it["sku"] == "P002")
        self.assertFalse(p2["cost_known"])
        self.assertIsNone(p2["unit_cost"])
        self.assertIsNone(p2["projected_gross_profit"])
        self.assertIsNone(p2["replenishment_investment"])
        self.assertIsNotNone(p2["projected_revenue"])

    def test_store_isolation_and_admin_permissions(self):
        # Cajero bloqueado en demanda, detalle, exportación y configuración
        cashier_client = APIClient()
        cashier_client.force_authenticate(user=self.cashier1)
        self.assertEqual(cashier_client.get("/api/analytics/demand/").status_code, 403)
        self.assertEqual(
            cashier_client.get(
                f"/api/analytics/demand/product/{self.prod_regular.id}/?store_id={self.store1.id}"
            ).status_code,
            403,
        )
        self.assertEqual(
            cashier_client.get("/api/stores/demand-settings/").status_code, 403
        )

        # Admin de tienda 1 puede consultar tienda 1, bloqueado en tienda 2 y en config global write
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin1)
        ok = admin_client.get(f"/api/analytics/demand/?store_id={self.store1.id}")
        self.assertEqual(ok.status_code, 200)
        denied = admin_client.get(f"/api/analytics/demand/?store_id={self.store2.id}")
        self.assertEqual(denied.status_code, 403)
        denied_global_patch = admin_client.patch(
            "/api/stores/demand-settings/",
            {"history_days": 45},
            format="json",
        )
        self.assertEqual(denied_global_patch.status_code, 403)

    def test_demand_settings_persistence_and_reset(self):
        super_client = APIClient()
        super_client.force_authenticate(user=self.superadmin)

        # Guardar configuración específica para tienda 1
        patch_res = super_client.patch(
            f"/api/stores/demand-settings/?store_id={self.store1.id}",
            {
                "default_horizon": "monthly",
                "history_days": 45,
                "safety_stock_pct": "30.00",
                "default_lead_time_days": 3,
                "forecast_method": "moving_average",
                "coverage_alert_days": 10,
                "show_financial_projection": False,
            },
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)

        # Verificar persistencia en PostgreSQL / ORM
        cfg = DemandPlanningSettings.objects.get(store=self.store1)
        self.assertEqual(cfg.default_horizon, "monthly")
        self.assertEqual(cfg.history_days, 45)
        self.assertEqual(cfg.safety_stock_pct, Decimal("30.00"))
        self.assertFalse(cfg.show_financial_projection)

        # Verificar que el endpoint de demanda refleja cambios sin reiniciar
        demand_res = super_client.get(
            f"/api/analytics/demand/?store_id={self.store1.id}"
        )
        self.assertEqual(demand_res.status_code, 200)
        self.assertEqual(demand_res.data["meta"]["horizon"], "monthly")
        self.assertEqual(demand_res.data["meta"]["history_days"], 45)
        self.assertFalse(demand_res.data["meta"]["show_financial_projection"])

        # Restaurar valores predeterminados
        reset_res = super_client.post(
            f"/api/stores/demand-settings/?store_id={self.store1.id}",
            {"action": "reset"},
            format="json",
        )
        self.assertEqual(reset_res.status_code, 200)
        cfg.refresh_from_db()
        self.assertEqual(cfg.default_horizon, "weekly")
        self.assertEqual(cfg.history_days, 28)
        self.assertEqual(cfg.safety_stock_pct, Decimal("20.00"))
        self.assertEqual(cfg.default_lead_time_days, 0)
        self.assertTrue(cfg.show_financial_projection)

    def test_commercial_unit_detection_for_packaged_vs_bulk_products(self):
        packaged = Product.objects.create(
            sku="P010",
            name="Cola 1.35 L",
            category=self.cat,
            unit="litro",
            cost_price=Decimal("1.4000"),
            sale_price=Decimal("1.6000"),
        )
        info_pkg = resolve_commercial_unit(packaged)
        self.assertTrue(info_pkg["unit_ambiguous"])
        self.assertFalse(info_pkg["allow_fractional"])
        self.assertEqual(info_pkg["commercial_unit"], "unidad")

        # Si el admin configura unidad comercial explícita, deja de ser ambigua
        packaged.replenishment_unit = "botella"
        info_cfg = resolve_commercial_unit(packaged)
        self.assertFalse(info_cfg["unit_ambiguous"])
        self.assertEqual(info_cfg["commercial_unit"], "botella")
        self.assertFalse(info_cfg["allow_fractional"])

        # Producto a granel explícito permite compra fraccionada
        bulk = Product.objects.create(
            sku="P011",
            name="Arroz a granel",
            category=self.cat,
            unit="kg",
            allow_fractional_purchase=True,
            cost_price=Decimal("0.9000"),
            sale_price=Decimal("1.2000"),
        )
        info_bulk = resolve_commercial_unit(bulk)
        self.assertFalse(info_bulk["unit_ambiguous"])
        self.assertTrue(info_bulk["allow_fractional"])
        self.assertEqual(info_bulk["commercial_unit"], "kg")

    def test_consolidated_financial_margin_aggregation_and_kpi_filter_consistency(self):
        # Producto 1: margen 12.5% (precio 1.60, costo 1.40) -> 10u/día -> 70u/semana -> rev 112, cogs 98, gp 14
        # Producto 2 (sin costo): 6u/día -> 42u/semana -> rev 63, cogs None, gp None
        # Producto 3: margen 50% (precio 1.00, costo 0.50) -> 2u/día -> 14u/semana -> rev 14, cogs 7, gp 7
        self.prod_regular.cost_price = Decimal("1.4000")
        self.prod_regular.sale_price = Decimal("1.6000")
        self.prod_regular.save()

        base = date(2026, 11, 1)
        for i in range(10):
            d = base + timedelta(days=i)
            self._create_sale(
                store=self.store1,
                product=self.prod_regular,
                sale_date=d,
                qty=Decimal("10"),
                ticket=f"AGG-P1-{i}",
            )
            self._create_sale(
                store=self.store1,
                product=self.prod_no_cost,
                sale_date=d,
                qty=Decimal("6"),
                ticket=f"AGG-P2-{i}",
            )
            self._create_sale(
                store=self.store1,
                product=self.prod_sparse,
                sale_date=d,
                qty=Decimal("2"),
                ticket=f"AGG-P3-{i}",
            )

        res = DemandIntelligenceService(
            store_ids=[self.store1.id],
            horizon="weekly",
            reference_date=date(2026, 11, 10),
        ).run()
        summary = res["summary"]
        rev_matched = Decimal(summary["total_projected_revenue_matched"])
        cogs_tot = Decimal(summary["total_projected_cogs"])
        gp_tot = Decimal(summary["total_projected_gross_profit"])

        # Reconciliación exacta: Ingresos con costo conocido - COGS == Ganancia bruta total
        self.assertEqual(rev_matched - cogs_tot, gp_tot)
        # Margen consolidado ponderado: (14 + 7) / (112 + 14) = 21 / 126 = 16.67%, NO el promedio simple (12.5+50)/2=31.25%!
        expected_margin = ((gp_tot / rev_matched) * Decimal("100")).quantize(
            Decimal("0.01")
        )
        self.assertEqual(Decimal(summary["consolidated_gross_margin_pct"]), expected_margin)
        self.assertLess(expected_margin, Decimal("25.00"))
        self.assertEqual(summary["products_with_unknown_cost"], 1)

        # Consistencia entre conteo KPI 'products_needing_restock' y filtro API urgency=needs_restock
        client = APIClient()
        client.force_authenticate(user=self.superadmin)
        api_res = client.get(
            f"/api/analytics/demand/?store_id={self.store1.id}&horizon=weekly&reference_date=2026-11-10&urgency=needs_restock"
        )
        self.assertEqual(api_res.status_code, 200)
        self.assertEqual(
            len(api_res.data["items"]),
            api_res.data["summary"]["products_needing_restock"],
        )

    def test_audit_demand_forecast_command_is_read_only_and_prints_totals(self):
        base = date(2026, 11, 1)
        for i in range(6):
            self._create_sale(
                store=self.store1,
                product=self.prod_regular,
                sale_date=base + timedelta(days=i),
                qty=Decimal("8"),
                ticket=f"AUD-{i}",
            )

        # Verifica que el comando NO inserta registros en DemandPlanningSettings
        self.assertEqual(DemandPlanningSettings.objects.count(), 0)
        out = StringIO()
        call_command(
            "audit_demand_forecast",
            store="T01",
            horizon="weekly",
            reference_date="2026-11-06",
            stdout=out,
        )
        text = out.getvalue()
        self.assertEqual(DemandPlanningSettings.objects.count(), 0)
        self.assertIn("TOTALES CONSOLIDADOS", text)
        self.assertIn("Verificación aritmética", text)
        self.assertIn("[OK]", text)
        self.assertIn("P001", text)
