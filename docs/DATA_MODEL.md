# Modelo de Datos (`DATA_MODEL.md`)

Todas las migraciones de V3.0 son **100% aditivas** y preservan tablas, usuarios, ventas e inventario existentes.

## Entidades base (V1 / V2 / V2.1)
- **`stores.Store`**: `code`, `name`, `neighborhood`, `address`, `schedule`, `closed_days`, `is_active`.
- **`stores.SystemSettings`**: marca (`app_name`, `tagline`, `primary_color`, `logo_url`, `business_phone`, `business_address`, `receipt_paper_width`, `receipt_footer_note`), reglas POS (`allow_negative_stock`, `max_cashier_discount_pct`), márgenes y ABC-XYZ (`default_target_margin_pct`, `abc_a_threshold_pct`, `abc_b_threshold_pct`, `xyz_x_cv_threshold`, `xyz_y_cv_threshold`, `stagnant_days_default`), caducidad (`expiry_alert_days`, `allow_expired_sale`), fidelización (`loyalty_enabled`, `loyalty_points_per_usd`, `loyalty_point_value_usd`), alertas (`enabled_alert_categories`) y respaldos (`backup_retention_days`).
- **`stores.DemandPlanningSettings`**: configuración global o por tienda (`default_horizon`, `history_days`, `safety_stock_pct`, `default_lead_time_days`, `forecast_method`, `coverage_alert_days`, `show_financial_projection`, `show_purchase_recommendations`).
- **`accounts.User`**: extiende `AbstractUser` con `role` (`superadmin`, `store_admin`, `cashier`), `phone`, `assigned_stores` y **`ui_preferences`** (`JSONField` para tema y personalización del dashboard).
- **`suppliers.Supplier`**: proveedor principal y parámetros logísticos.
- **`products.Category`**: `name`, `slug`, **`target_gross_margin_pct`** (opcional).
- **`products.Product`**: `sku`, `barcode`, `name`, `category`, `unit`, `replenishment_unit`, `allow_fractional_purchase`, `units_per_box`, `supplier`, `cost_price`, `sale_price`, **`target_gross_margin_pct`**, **`track_lots`**, `is_perishable`, `is_favorite`, `is_active`.
- **`products.StoreProductPrice` & `products.PriceHistory`**: precios por tienda e historial inmutable de cambios de precio/costo.
- **`inventory.StoreStock`, `InventoryMovement`, `StockoutRecord`**: existencias por tienda, movimientos trazables y agotamientos.
- **`cash_register.CashRegisterSession` & `CashMovement`**: sesiones de caja (actualizado `compute_summary()` para pagos mixtos y devoluciones en efectivo).
- **`audit.AuditLog`**: bitácora inmutable extendida en V3.0 (`expense_change`, `purchase_order`, `purchase_receipt`, `stock_transfer`, `shrinkage`, `physical_count`, `backup`).

## Nuevas entidades V3.0

### Finanzas, Metas, Alertas y Respaldos (`finance`)
- **`finance.Expense`**: gastos operativos por tienda (`category`, `description`, `amount`, `expense_date`, `payment_method`, `expense_type`: fijo/variable, `frequency`: único/recurrente, `recurrence_day`, `status`: pagado/pendiente/anulado, `receipt_reference`, `notes`, `void_reason`, `responsible_user`).
- **`finance.CommercialGoal`**: metas comerciales (`store`, `period_type`: daily/weekly/monthly, `metric`: revenue/gross_profit/units, `target_value`, `start_date`, `end_date`, `is_active`).
- **`finance.SmartAlert`**: notificaciones deduplicadas por **`dedup_key`** único (`alert_type`, `priority`, `store`, `title`, `description`, `entity_type`, `entity_id`, `action_url`, `recommended_action`, `is_read`, `is_resolved`, `snoozed_until`).
- **`finance.BackupRecord`**: historial auditable de respaldos PostgreSQL (`filename`, `storage_dir`, `size_bytes`, `status`, `notes`, `created_by`, `created_at`).

### Compras y Proveedores (`purchasing`)
- **`purchasing.SupplierProduct` & `SupplierCostHistory`**: relación multiproveedor por producto (`unit_cost`, `commercial_unit`, `min_order_qty`, `lead_time_days`, `is_available`, `is_preferred`, `payment_terms`, `price_updated_at`) e historial de costos.
- **`purchasing.PurchaseOrder` & `PurchaseOrderItem`**: órdenes de compra (`order_number`, `store`, `supplier`, `status`: draft/confirmed/sent/partial/received/cancelled, `order_date`, `expected_delivery_date`, `subtotal`, `discount_amount`, `total`, `quantity_ordered`, `quantity_received`).
- **`purchasing.PurchaseReceipt` & `PurchaseReceiptItem`**: recepciones parciales o totales con **`idempotency_key`** único, costo real recibido, `lot_number` y `expiration_date`.

### Inventario Avanzado (`inventory`)
- **`inventory.InventoryLot`**: lotes opcionales (`store`, `product`, `supplier`, `lot_number`, `received_date`, `expiration_date`, `initial_quantity`, `available_quantity`, `unit_cost`, `is_active`).
- **`inventory.InventoryShrinkage`**: mermas (`store`, `product`, `lot`, `cause`, `quantity`, `unit_cost`, `total_cost`, `occurred_date`, `user`, `notes`, `movement`).
- **`inventory.PhysicalCountSession` & `PhysicalCountLine`**: conteos físicos con `system_stock_at_start`, `counted_quantity`, `concurrent_delta`, `final_difference` y `applied_movement`.
- **`inventory.StockTransfer` & `StockTransferItem`**: transferencias entre tiendas (`from_store`, `to_store`, `status`: draft/confirmed/in_transit/received/cancelled, `shipped_at`, `received_at`).

### Punto de Venta V3.0 y Clientes (`sales`)
- **`sales.Customer` & `CustomerPointsLog`**: clientes frecuentes (datos mínimos LOPDP) y bitácora de puntos ganados/canjeados.
- **`sales.Promotion`**: promociones temporales, por porcentaje, importe fijo, cantidad o combo con advertencia de pérdida.
- **`sales.Sale` (campos aditivos) & `sales.SalePayment`**: soporte `payment_method="mixed"`, desglose por método (`SalePayment`), `customer`, `points_earned`, `points_redeemed`.
- **`sales.SuspendedSale`**: carritos suspendidos en JSON sin descontar stock.
- **`sales.SaleReturn` & `SaleReturnItem`**: devoluciones parciales o totales (`return_number`, `sale`, `cash_session`, `refund_method`, `total_refund`, `restock_action`: restock/shrinkage).
