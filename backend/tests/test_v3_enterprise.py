"""
Pruebas unitarias e integración para POS Manager V3.0.
Cubre: permisos, gastos y recurrencia, estado de resultados, punto de equilibrio,
simulador/aplicación de precios, ABC-XYZ, inventario estancado, mercado/heatmap POS-only,
alertas inteligentes con deduplicación, órdenes de compra, recepciones parciales e
idempotencia, integración de pedidos pendientes con demanda, lotes FEFO y bloqueo vencidos,
mermas atómicas, conteo físico con conciliación concurrente, transferencias en tránsito,
pagos mixtos y caja física, ventas suspendidas, devoluciones parciales (stock vs merma),
clientes frecuentes y puntos, aislamiento multitienda y exportaciones PDF/Excel/CSV.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from cash_register.models import CashRegisterSession
from finance.models import CommercialGoal, Expense, SmartAlert
from finance.services import (
    compute_break_even,
    compute_income_statement,
    project_recurring_expenses,
    sync_smart_alerts,
)
from inventory.models import (
    InventoryLot,
    InventoryMovement,
    InventoryShrinkage,
    PhysicalCountSession,
    StockTransfer,
    StoreStock,
)
from products.models import Category, PriceHistory, Product
from purchasing.models import PurchaseOrder, SupplierProduct
from sales.models import Customer, Sale, SaleItem, SaleReturn, SuspendedSale
from stores.models import Store, SystemSettings
from suppliers.models import Supplier


class V3EnterpriseBaseTestCase(TestCase):
    def setUp(self):
        self.settings_obj = SystemSettings.get_solo()
        self.settings_obj.loyalty_enabled = True
        self.settings_obj.loyalty_points_per_usd = Decimal("1.00")
        self.settings_obj.loyalty_point_value_usd = Decimal("0.10")
        self.settings_obj.save()

        self.store1 = Store.objects.create(code="T01", name="Tienda Uno")
        self.store2 = Store.objects.create(code="T02", name="Tienda Dos")

        self.superadmin = User.objects.create_user(
            username="superv3", password="Password123!", role=User.Role.SUPERADMIN
        )
        self.admin1 = User.objects.create_user(
            username="admin1v3", password="Password123!", role=User.Role.STORE_ADMIN
        )
        self.admin1.assigned_stores.add(self.store1)

        self.cashier1 = User.objects.create_user(
            username="cashier1v3", password="Password123!", role=User.Role.CASHIER
        )
        self.cashier1.assigned_stores.add(self.store1)

        self.cat = Category.objects.create(name="Bebidas")
        self.supplier1 = Supplier.objects.create(
            code="PROV01", name="Distribuidora Norte", lead_time_days=2
        )
        self.supplier2 = Supplier.objects.create(
            code="PROV02", name="Distribuidora Sur", lead_time_days=5
        )

        self.prod1 = Product.objects.create(
            sku="P001",
            barcode="786100000001",
            name="Cola 1.35L",
            category=self.cat,
            supplier=self.supplier1,
            unit="unidad",
            cost_price=Decimal("1.40"),
            sale_price=Decimal("2.00"),
            track_lots=True,
        )
        self.prod2 = Product.objects.create(
            sku="P002",
            barcode="786100000002",
            name="Agua 1L",
            category=self.cat,
            supplier=self.supplier1,
            unit="unidad",
            cost_price=Decimal("0.40"),
            sale_price=Decimal("0.80"),
        )

        self.stock1_p1 = StoreStock.objects.create(
            store=self.store1, product=self.prod1, quantity=Decimal("20.00"), min_stock=Decimal("5.00")
        )
        self.stock1_p2 = StoreStock.objects.create(
            store=self.store1, product=self.prod2, quantity=Decimal("30.00"), min_stock=Decimal("5.00")
        )
        self.stock2_p1 = StoreStock.objects.create(
            store=self.store2, product=self.prod1, quantity=Decimal("15.00"), min_stock=Decimal("5.00")
        )

        self.client = APIClient()

    def _open_cash(self, store=None, user=None, opening="50.00"):
        return CashRegisterSession.objects.create(
            store=store or self.store1,
            opened_by=user or self.cashier1,
            opening_amount=Decimal(opening),
            status=CashRegisterSession.Status.OPEN,
        )


class PermissionsAndIsolationTests(V3EnterpriseBaseTestCase):
    def test_cashier_blocked_from_financial_and_admin_endpoints(self):
        self.client.force_authenticate(self.cashier1)
        restricted_urls = [
            "/api/finance/expenses/",
            "/api/finance/income-statement/",
            "/api/finance/break-even/",
            "/api/finance/goals/",
            "/api/finance/alerts/",
            "/api/finance/backups/",
            "/api/purchasing/orders/",
            "/api/purchasing/evaluation/",
            "/api/analytics/product-intelligence/",
            "/api/products/margin-optimization/",
            "/api/analytics/reports/export/?report_type=income_statement&export_format=csv",
        ]
        for url in restricted_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 403, f"Cajero no debería acceder a {url}")

    def test_store_admin_isolated_from_unassigned_store(self):
        self.client.force_authenticate(self.admin1)
        resp = self.client.get(f"/api/finance/expenses/?store_id={self.store2.id}")
        self.assertEqual(resp.status_code, 403)
        resp2 = self.client.get("/api/finance/backups/")
        self.assertEqual(resp2.status_code, 403)


class FinanceModuleTests(V3EnterpriseBaseTestCase):
    def test_expenses_recurring_projection_no_duplicates_and_controlled_void(self):
        self.client.force_authenticate(self.admin1)
        today = timezone.localdate()
        resp = self.client.post(
            "/api/finance/expenses/",
            {
                "store": self.store1.id,
                "category": "rent",
                "description": "Arriendo local mensual",
                "amount": "300.00",
                "expense_date": today.isoformat(),
                "payment_method": "transfer",
                "expense_type": "fixed",
                "frequency": "recurring",
                "recurrence_day": 5,
                "status": "paid",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        exp_id = resp.data["id"]

        # Proyección para el mismo mes NO debe duplicar un gasto ya registrado
        same_month_proj = project_recurring_expenses([self.store1.id], today.year, today.month)
        self.assertEqual(len(same_month_proj), 0)

        # Proyección para el mes siguiente SÍ proyecta sin insertar en BD
        next_m = today.month + 1 if today.month < 12 else 1
        next_y = today.year if today.month < 12 else today.year + 1
        next_month_proj = project_recurring_expenses([self.store1.id], next_y, next_m)
        self.assertEqual(len(next_month_proj), 1)
        self.assertEqual(Expense.objects.count(), 1)

        # Anulación controlada conserva el registro
        void_resp = self.client.post(
            f"/api/finance/expenses/{exp_id}/void/",
            {"reason": "Registro duplicado"},
            format="json",
        )
        self.assertEqual(void_resp.status_code, 200)
        self.assertEqual(Expense.objects.get(pk=exp_id).status, Expense.Status.VOIDED)

    def test_income_statement_and_break_even_math(self):
        today = timezone.localdate()
        sale = Sale.objects.create(
            ticket_number="POS-TEST-001",
            store=self.store1,
            cashier=self.cashier1,
            source=Sale.Source.POS,
            status=Sale.Status.COMPLETED,
            payment_method=Sale.PaymentMethod.CASH,
            subtotal=Decimal("100.00"),
            discount_amount=Decimal("10.00"),
            total=Decimal("90.00"),
        )
        SaleItem.objects.create(
            sale=sale,
            product=self.prod1,
            quantity=Decimal("50.00"),
            unit_price=Decimal("2.00"),
            unit_cost=Decimal("1.00"),
            line_total=Decimal("100.00"),
        )
        Expense.objects.create(
            store=self.store1,
            category=Expense.Category.RENT,
            description="Arriendo",
            amount=Decimal("20.00"),
            expense_date=today,
            expense_type=Expense.ExpenseType.FIXED,
            status=Expense.Status.PAID,
        )
        # Merma de $5.00
        InventoryShrinkage.objects.create(
            store=self.store1,
            product=self.prod1,
            cause=InventoryShrinkage.Cause.DAMAGE,
            quantity=Decimal("5.00"),
            unit_cost=Decimal("1.00"),
            total_cost=Decimal("5.00"),
            occurred_date=today,
        )

        stmt = compute_income_statement([self.store1.id], today, today)
        s = stmt["summary"]
        self.assertEqual(Decimal(s["gross_revenue"]), Decimal("100.00"))
        self.assertEqual(Decimal(s["discounts"]), Decimal("10.00"))
        self.assertEqual(Decimal(s["net_revenue"]), Decimal("90.00"))
        self.assertEqual(Decimal(s["cogs"]), Decimal("50.00"))
        self.assertEqual(Decimal(s["gross_profit"]), Decimal("40.00"))
        # Operating expenses = $20 gasto + $5 merma = $25
        self.assertEqual(Decimal(s["operating_expenses"]), Decimal("25.00"))
        self.assertEqual(Decimal(s["operating_profit"]), Decimal("15.00"))

        be = compute_break_even([self.store1.id], today, today)
        self.assertTrue(be["achievable"])
        self.assertIsNotNone(be["metrics"]["break_even_revenue"])

    def test_break_even_not_achievable_when_contribution_non_positive(self):
        today = timezone.localdate()
        sale = Sale.objects.create(
            ticket_number="POS-LOSS-001",
            store=self.store1,
            cashier=self.cashier1,
            source=Sale.Source.POS,
            status=Sale.Status.COMPLETED,
            payment_method=Sale.PaymentMethod.CASH,
            subtotal=Decimal("10.00"),
            discount_amount=Decimal("0.00"),
            total=Decimal("10.00"),
        )
        SaleItem.objects.create(
            sale=sale,
            product=self.prod1,
            quantity=Decimal("5.00"),
            unit_price=Decimal("2.00"),
            unit_cost=Decimal("3.00"),  # costo mayor que precio -> margen negativo
            line_total=Decimal("10.00"),
        )
        be = compute_break_even([self.store1.id], today, today)
        self.assertFalse(be["achievable"])
        self.assertIsNone(be["metrics"]["break_even_revenue"])


class PricingAndProductIntelligenceTests(V3EnterpriseBaseTestCase):
    def test_apply_simulated_price_preserves_historical_sales_and_logs_history(self):
        sale = Sale.objects.create(
            ticket_number="POS-HIST-01",
            store=self.store1,
            source=Sale.Source.POS,
            status=Sale.Status.COMPLETED,
            payment_method=Sale.PaymentMethod.CASH,
            subtotal=Decimal("4.00"),
            total=Decimal("4.00"),
        )
        item = SaleItem.objects.create(
            sale=sale,
            product=self.prod1,
            quantity=Decimal("2.00"),
            unit_price=Decimal("2.00"),
            unit_cost=Decimal("1.40"),
            line_total=Decimal("4.00"),
        )
        self.client.force_authenticate(self.superadmin)
        resp = self.client.post(
            f"/api/products/{self.prod1.id}/apply-price/",
            {"sale_price": "2.50", "cost_price": "1.50", "reason": "Ajuste simulador"},
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.prod1.refresh_from_db()
        self.assertEqual(self.prod1.sale_price, Decimal("2.50"))
        self.assertEqual(self.prod1.cost_price, Decimal("1.50"))
        # Historial registrado
        self.assertTrue(PriceHistory.objects.filter(product=self.prod1).exists())
        # Venta pasada NO alterada retroactivamente
        item.refresh_from_db()
        self.assertEqual(item.unit_price, Decimal("2.00"))
        self.assertEqual(item.unit_cost, Decimal("1.40"))

    def test_abc_xyz_stagnant_basket_and_heatmap_exclude_excel_from_pos_only(self):
        # Crear 1 venta Excel y 2 ventas POS con cesta conjunta
        excel_sale = Sale.objects.create(
            ticket_number="EXC-001",
            store=self.store1,
            source=Sale.Source.EXCEL_IMPORT,
            status=Sale.Status.COMPLETED,
            payment_method=Sale.PaymentMethod.HISTORICAL,
            subtotal=Decimal("20.00"),
            total=Decimal("20.00"),
        )
        SaleItem.objects.create(
            sale=excel_sale, product=self.prod1, quantity=Decimal("10"), unit_price=Decimal("2.00"), unit_cost=Decimal("1.40"), line_total=Decimal("20.00")
        )
        for idx in range(2):
            ps = Sale.objects.create(
                ticket_number=f"POS-BASKET-{idx}",
                store=self.store1,
                source=Sale.Source.POS,
                status=Sale.Status.COMPLETED,
                payment_method=Sale.PaymentMethod.CASH,
                subtotal=Decimal("2.80"),
                total=Decimal("2.80"),
            )
            SaleItem.objects.create(
                sale=ps, product=self.prod1, quantity=Decimal("1"), unit_price=Decimal("2.00"), unit_cost=Decimal("1.40"), line_total=Decimal("2.00")
            )
            SaleItem.objects.create(
                sale=ps, product=self.prod2, quantity=Decimal("1"), unit_price=Decimal("0.80"), unit_cost=Decimal("0.40"), line_total=Decimal("0.80")
            )

        self.client.force_authenticate(self.admin1)
        resp = self.client.get(f"/api/analytics/product-intelligence/?store_id={self.store1.id}&min_support=0.05")
        self.assertEqual(resp.status_code, 200)
        # Market basket y heatmap deben contar solo los 2 tickets POS, nunca el registro Excel
        self.assertEqual(resp.data["market_basket"]["transactions_used"], 2)
        self.assertEqual(resp.data["heatmap"]["transactions_used"], 2)
        self.assertGreaterEqual(len(resp.data["abc_xyz"]["items"]), 2)


class SmartAlertsDeduplicationTests(V3EnterpriseBaseTestCase):
    def test_alerts_deduplicate_by_dedup_key(self):
        self.stock1_p1.quantity = Decimal("0.00")
        self.stock1_p1.save()
        sync_smart_alerts([self.store1.id])
        count_first = SmartAlert.objects.count()
        self.assertGreater(count_first, 0)
        # Ejecutar segunda vez NO debe duplicar alertas activas
        sync_smart_alerts([self.store1.id])
        self.assertEqual(SmartAlert.objects.count(), count_first)


class PurchasingAndDemandIntegrationTests(V3EnterpriseBaseTestCase):
    def test_purchase_order_partial_reception_idempotency_and_lots(self):
        self.client.force_authenticate(self.admin1)
        # Crear orden de compra
        create_resp = self.client.post(
            "/api/purchasing/orders/",
            {
                "store_id": self.store1.id,
                "supplier_id": self.supplier1.id,
                "expected_delivery_date": (timezone.localdate() + timedelta(days=2)).isoformat(),
                "items": [{"product_id": self.prod1.id, "quantity_ordered": "10.00", "unit_cost": "1.35"}],
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201)
        po_id = create_resp.data["id"]
        po_item_id = create_resp.data["items"][0]["id"]

        # Crear/confirmar NO debe aumentar stock todavía
        self.client.post(f"/api/purchasing/orders/{po_id}/confirm/")
        self.stock1_p1.refresh_from_db()
        self.assertEqual(self.stock1_p1.quantity, Decimal("20.00"))

        # Recepción parcial con clave de idempotencia + lote
        idem_key = "rec-idem-001"
        rec_payload = {
            "idempotency_key": idem_key,
            "items": [
                {
                    "order_item_id": po_item_id,
                    "quantity_received": "4.00",
                    "unit_cost": "1.35",
                    "lot_number": "LOTE-A1",
                    "expiration_date": (timezone.localdate() + timedelta(days=60)).isoformat(),
                }
            ],
        }
        r1 = self.client.post(f"/api/purchasing/orders/{po_id}/receive/", rec_payload, format="json")
        self.assertEqual(r1.status_code, 201)
        self.stock1_p1.refresh_from_db()
        self.assertEqual(self.stock1_p1.quantity, Decimal("24.00"))
        self.assertEqual(PurchaseOrder.objects.get(pk=po_id).status, PurchaseOrder.Status.PARTIAL)
        self.assertTrue(InventoryLot.objects.filter(lot_number="LOTE-A1", available_quantity=Decimal("4.00")).exists())

        # Reintento con misma idempotency_key NO debe volver a sumar stock
        r2 = self.client.post(f"/api/purchasing/orders/{po_id}/receive/", rec_payload, format="json")
        self.assertEqual(r2.status_code, 200)
        self.stock1_p1.refresh_from_db()
        self.assertEqual(self.stock1_p1.quantity, Decimal("24.00"))

        # PDF de orden de compra
        pdf_resp = self.client.get(f"/api/purchasing/orders/{po_id}/pdf/")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")


class AdvancedInventoryTests(V3EnterpriseBaseTestCase):
    def test_fefo_blocks_expired_lot_in_pos(self):
        self._open_cash()
        InventoryLot.objects.create(
            store=self.store1,
            product=self.prod1,
            lot_number="EXPIRED-01",
            received_date=timezone.localdate() - timedelta(days=30),
            expiration_date=timezone.localdate() - timedelta(days=1),
            initial_quantity=Decimal("20.00"),
            available_quantity=Decimal("20.00"),
            unit_cost=Decimal("1.40"),
        )
        self.client.force_authenticate(self.cashier1)
        resp = self.client.post(
            "/api/sales/pos/",
            {
                "store_id": self.store1.id,
                "payment_method": "cash",
                "amount_received": "5.00",
                "items": [{"product_id": self.prod1.id, "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("vencid", resp.data["detail"].lower())

    def test_shrinkage_atomic_stock_deduction(self):
        self.client.force_authenticate(self.admin1)
        resp = self.client.post(
            "/api/inventory/shrinkages/",
            {
                "store_id": self.store1.id,
                "product_id": self.prod2.id,
                "cause": "breakage",
                "quantity": "3.00",
                "notes": "Botellas rotas",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.stock1_p2.refresh_from_db()
        self.assertEqual(self.stock1_p2.quantity, Decimal("27.00"))

    def test_physical_count_reconciles_concurrent_movements(self):
        self.client.force_authenticate(self.admin1)
        start = self.client.post(
            "/api/inventory/counts/", {"store_id": self.store1.id}, format="json"
        )
        self.assertEqual(start.status_code, 201)
        session_id = start.data["id"]
        line_p2 = next(l for l in start.data["lines"] if l["product"] == self.prod2.id)

        # Movimiento concurrente después de iniciar conteo: se venden 2 unidades
        self.stock1_p2.quantity = Decimal("28.00")
        self.stock1_p2.save()
        InventoryMovement.objects.create(
            store=self.store1,
            product=self.prod2,
            movement_type=InventoryMovement.MovementType.SALE,
            quantity=Decimal("2.00"),
            source=InventoryMovement.Source.POS,
            movement_date=timezone.localdate(),
        )

        # El conteo físico encuentra 27 unidades (esperado actual tras venta = 28 -> diferencia = -1)
        self.client.patch(
            f"/api/inventory/counts/{session_id}/",
            {"lines": [{"id": line_p2["id"], "counted_quantity": "27.00"}]},
            format="json",
        )
        conf = self.client.post(f"/api/inventory/counts/{session_id}/")
        self.assertEqual(conf.status_code, 200)
        self.stock1_p2.refresh_from_db()
        self.assertEqual(self.stock1_p2.quantity, Decimal("27.00"))

    def test_stock_transfer_in_transit_does_not_duplicate_inventory(self):
        self.client.force_authenticate(self.superadmin)
        tr = self.client.post(
            "/api/inventory/transfers/",
            {
                "from_store_id": self.store1.id,
                "to_store_id": self.store2.id,
                "items": [{"product_id": self.prod1.id, "quantity": "5.00"}],
            },
            format="json",
        )
        self.assertEqual(tr.status_code, 201)
        tr_id = tr.data["id"]

        # Despachar: descuenta origen, NO acredita destino aún (en tránsito)
        ship = self.client.post(f"/api/inventory/transfers/{tr_id}/ship/")
        self.assertEqual(ship.status_code, 200)
        self.stock1_p1.refresh_from_db()
        self.stock2_p1.refresh_from_db()
        self.assertEqual(self.stock1_p1.quantity, Decimal("15.00"))
        self.assertEqual(self.stock2_p1.quantity, Decimal("15.00"))

        # Recibir: acredita destino
        rec = self.client.post(f"/api/inventory/transfers/{tr_id}/receive/")
        self.assertEqual(rec.status_code, 200)
        self.stock2_p1.refresh_from_db()
        self.assertEqual(self.stock2_p1.quantity, Decimal("20.00"))


class PosV3EnhancementsTests(V3EnterpriseBaseTestCase):
    def test_mixed_payment_cash_register_only_counts_cash_portion_and_loyalty(self):
        cash_session = self._open_cash(opening="50.00")
        customer = Customer.objects.create(name="María López", points_balance=Decimal("10.00"))
        self.client.force_authenticate(self.cashier1)

        # Compra de 5 x Agua ($0.80 = $4.00) con 5 puntos canjeados (-$0.50 -> total $3.50)
        # Pago mixto: $1.50 efectivo + $2.00 tarjeta
        resp = self.client.post(
            "/api/sales/pos/",
            {
                "store_id": self.store1.id,
                "payment_method": "mixed",
                "customer_id": customer.id,
                "redeem_points": "5.00",
                "payments": [
                    {"method": "cash", "amount": "1.50"},
                    {"method": "card", "amount": "2.00"},
                ],
                "items": [{"product_id": self.prod2.id, "quantity": 5}],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(Decimal(resp.data["total"]), Decimal("3.50"))
        summary = cash_session.compute_summary()
        # Caja física esperada: $50.00 inicial + $1.50 efectivo (NO incluye $2.00 tarjeta)
        self.assertEqual(summary["expected_cash"], Decimal("51.50"))
        self.assertEqual(summary["card_sales_total"], Decimal("2.00"))

        # Cliente: 10 iniciales - 5 canjeados + 3.50 ganados = 8.50
        customer.refresh_from_db()
        self.assertEqual(customer.points_balance, Decimal("8.50"))

        # Comprobante PDF no fiscal
        pdf_resp = self.client.get(f"/api/sales/{resp.data['id']}/receipt-pdf/")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")

    def test_suspended_sale_does_not_deduct_stock(self):
        self.client.force_authenticate(self.cashier1)
        resp = self.client.post(
            "/api/sales/suspended/",
            {
                "store_id": self.store1.id,
                "label": "Cliente esperando",
                "items": [{"product_id": self.prod2.id, "quantity": 4}],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        self.stock1_p2.refresh_from_db()
        self.assertEqual(self.stock1_p2.quantity, Decimal("30.00"))
        self.assertEqual(SuspendedSale.objects.count(), 1)

    def test_partial_return_restock_vs_shrinkage_and_prevent_over_return(self):
        self._open_cash()
        self.client.force_authenticate(self.cashier1)
        sale_resp = self.client.post(
            "/api/sales/pos/",
            {
                "store_id": self.store1.id,
                "payment_method": "cash",
                "amount_received": "5.00",
                "items": [{"product_id": self.prod2.id, "quantity": 4}],
            },
            format="json",
        )
        self.assertEqual(sale_resp.status_code, 201)
        sale_id = sale_resp.data["id"]
        sale_item_id = sale_resp.data["items"][0]["id"]
        # Stock ahora es 26

        self.client.force_authenticate(self.admin1)
        # Devolver 1 con reingreso a stock -> stock sube a 27
        r1 = self.client.post(
            "/api/sales/returns/",
            {
                "sale_id": sale_id,
                "reason": "Error del cliente",
                "refund_method": "cash",
                "items": [{"sale_item_id": sale_item_id, "quantity": "1.00", "restock_action": "restock"}],
            },
            format="json",
        )
        self.assertEqual(r1.status_code, 201)
        self.stock1_p2.refresh_from_db()
        self.assertEqual(self.stock1_p2.quantity, Decimal("27.00"))

        # Devolver 1 como merma -> stock sigue en 27, crea InventoryShrinkage
        r2 = self.client.post(
            "/api/sales/returns/",
            {
                "sale_id": sale_id,
                "reason": "Botella abierta",
                "refund_method": "cash",
                "items": [{"sale_item_id": sale_item_id, "quantity": "1.00", "restock_action": "shrinkage"}],
            },
            format="json",
        )
        self.assertEqual(r2.status_code, 201)
        self.stock1_p2.refresh_from_db()
        self.assertEqual(self.stock1_p2.quantity, Decimal("27.00"))
        self.assertEqual(InventoryShrinkage.objects.count(), 1)

        # Intentar devolver 3 más (solo quedan 2 vendidas sin devolver) -> debe bloquearse
        r3 = self.client.post(
            "/api/sales/returns/",
            {
                "sale_id": sale_id,
                "reason": "Exceso",
                "refund_method": "cash",
                "items": [{"sale_item_id": sale_item_id, "quantity": "3.00", "restock_action": "restock"}],
            },
            format="json",
        )
        self.assertEqual(r3.status_code, 400)
        # Venta original nunca se elimina
        self.assertTrue(Sale.objects.filter(pk=sale_id).exists())
        self.assertEqual(SaleReturn.objects.count(), 2)


class ReportsCenterExportTests(V3EnterpriseBaseTestCase):
    def test_reports_export_pdf_xlsx_csv(self):
        self.client.force_authenticate(self.admin1)
        for fmt, expected_ct in [
            ("pdf", "application/pdf"),
            ("csv", "text/csv; charset=utf-8"),
            ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ]:
            resp = self.client.get(
                f"/api/analytics/reports/export/?report_type=income_statement&export_format={fmt}&store_id={self.store1.id}"
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp["Content-Type"], expected_ct)
