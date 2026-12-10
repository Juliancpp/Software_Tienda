# Documentación de API (`API.md`)

Base URL: `/api/` · Autenticación: Sesión Django + `X-CSRFToken` en métodos mutables.

## Autenticación, Preferencias y Usuarios (`accounts`)
- `GET /api/auth/csrf/`, `POST /api/auth/login/`, `POST /api/auth/logout/`, `GET /api/auth/me/`.
- `GET/PATCH /api/auth/preferences/` (Autenticado): lee/actualiza preferencias visuales del usuario (`theme`, `dashboard_hidden_kpis`, `dashboard_hidden_charts`, `dashboard_default_preset`).
- `GET/POST /api/auth/users/`, `PATCH /api/auth/users/<id>/`, `POST /api/auth/users/<id>/change-password/`.

## Tiendas y Configuración (`stores`)
- `GET/POST/PATCH /api/stores/`.
- `GET/PATCH /api/stores/settings/` (GET Autenticado, PATCH Superadmin): marca, comprobantes, POS, márgenes, ABC-XYZ, caducidad, fidelización, alertas y retención de respaldos.
- `GET/PATCH/POST /api/stores/demand-settings/?store_id=<id|global>` (Admin/Superadmin): planificación de demanda.

## Productos y Precios (`products`, `suppliers`)
- `GET /api/products/pos-catalog/?store_id=<id>` (Autenticado, sin costos ni márgenes).
- `GET/POST /api/products/`, `PATCH /api/products/<id>/`, `GET /api/products/<id>/price-history/`, `PUT /api/products/<id>/store-price/`.
- `GET /api/products/margin-optimization/?store_id=<id|all>` (Admin/Superadmin): detección de productos bajo costo, margen cero, debajo del objetivo y precio sugerido.
- `POST /api/products/<id>/apply-price/` (Admin/Superadmin): aplica precio/costo confirmado desde el simulador y registra `PriceHistory` sin alterar ventas históricas.
- `GET/POST/PATCH /api/suppliers/` (Admin/Superadmin).

## Finanzas, Metas, Alertas y Respaldos (`finance`)
- `GET/POST /api/finance/expenses/`, `PATCH /api/finance/expenses/<id>/`, `POST /api/finance/expenses/<id>/void/` (Admin/Superadmin).
- `GET /api/finance/expenses/projected/?year=YYYY&month=MM&store_id=` (Admin/Superadmin): proyección de gastos recurrentes sin duplicar registros reales.
- `GET /api/finance/expenses/export/?export_format=xlsx|csv` (Admin/Superadmin).
- `GET /api/finance/income-statement/?store_id=&preset=&date_from=&date_to=` (Admin/Superadmin): estado de resultados + waterfall + comparación entre tiendas.
- `GET /api/finance/break-even/?store_id=&preset=&date_from=&date_to=` (Admin/Superadmin): punto de equilibrio y escenarios.
- `GET/POST /api/finance/goals/`, `PATCH/DELETE /api/finance/goals/<id>/` (Admin/Superadmin).
- `GET /api/finance/alerts/?refresh=true&priority=&store_id=`, `POST /api/finance/alerts/mark-all-read/`, `PATCH /api/finance/alerts/<id>/` (Admin/Superadmin).
- `GET /api/finance/backups/` (Solo Superadmin): historial de respaldos y comandos CLI seguros.

## Compras y Proveedores (`purchasing`)
- `GET/POST /api/purchasing/supplier-products/`, `PATCH/DELETE /api/purchasing/supplier-products/<id>/` (Admin/Superadmin).
- `GET /api/purchasing/compare/<product_id>/?store_id=` (Admin/Superadmin): comparador multiproveedor con recomendación explicable.
- `GET /api/purchasing/evaluation/?store_id=` (Admin/Superadmin): métricas reales de cumplimiento y retraso.
- `GET/POST /api/purchasing/orders/`, `GET/PATCH /api/purchasing/orders/<id>/` (Admin/Superadmin).
- `POST /api/purchasing/orders/from-demand/` (Admin/Superadmin): crea órdenes en borrador agrupadas por proveedor desde el planificador.
- `POST /api/purchasing/orders/<id>/confirm|send|cancel/` y `POST /api/purchasing/orders/<id>/receive/` (atómica e idempotente con lotes opcionales).
- `GET /api/purchasing/orders/<id>/pdf/` (Admin/Superadmin): PDF interno no fiscal para proveedor.

## Inventario y Operación Avanzada (`inventory`)
- `GET /api/inventory/stock/`, `POST /api/inventory/purchases/`, `POST /api/inventory/adjustments/`, `GET /api/inventory/export/`.
- `GET/POST /api/inventory/lots/` (Admin/Superadmin): lotes y caducidad.
- `GET/POST /api/inventory/shrinkages/` (Admin/Superadmin): mermas con actualización atómica y analítica.
- `GET/POST /api/inventory/counts/` y `PATCH/POST /api/inventory/counts/<id>/` (Admin/Superadmin): conteos físicos con conciliación de movimientos concurrentes.
- `GET/POST /api/inventory/transfers/`, `GET /api/inventory/transfers/suggestions/`, `POST /api/inventory/transfers/<id>/confirm|ship|receive|cancel/` (Admin/Superadmin).

## Caja y Punto de Venta (`cash_register`, `sales`)
- `GET /api/cash-register/current/`, `POST /api/cash-register/open/`, `POST /api/cash-register/sessions/<id>/movements/`, `POST /api/cash-register/sessions/<id>/close/`.
- `POST /api/sales/pos/` (Autenticado): soporta `payment_method`: `cash|card|transfer|mixed` (`payments: [{method, amount}]`), `customer_id`, `redeem_points`, `discount_amount`, `idempotency_key`, FEFO automático.
- `GET /api/sales/`, `GET /api/sales/<id>/receipt-pdf/` (PDF no fiscal), `POST /api/sales/<id>/void/`, `GET /api/sales/export/`.
- `GET/POST /api/sales/returns/` (Admin/Superadmin): devoluciones parciales o totales (`restock` vs `shrinkage`).
- `GET/POST /api/sales/suspended/`, `DELETE /api/sales/suspended/<id>/` (Autenticado).
- `GET/POST /api/sales/customers/`, `PATCH /api/sales/customers/<id>/`, `GET /api/sales/customers/<id>/points/`.
- `GET/POST /api/sales/promotions/`, `PATCH/DELETE /api/sales/promotions/<id>/`.

## Inteligencia Comercial, Búsqueda Global, Reportes y Auditoría (`analytics`, `audit`)
- `GET /api/analytics/dashboard/` (Admin/Superadmin): KPIs reales, gráficos, `intelligence`, `executive_summary` y `goals`.
- `GET /api/analytics/demand/`, `GET /api/analytics/demand/product/<product_id>/`, `GET /api/analytics/demand/purchase-plan/export/`.
- `GET /api/analytics/product-intelligence/?store_id=&preset=&abc_metric=revenue|gross_profit|units&stagnant_days=30&min_support=0.05` (Admin/Superadmin): ABC-XYZ, inventario estancado, comprados juntos (POS-only) y mapa de calor (POS-only).
- `GET /api/analytics/global-search/?q=...` (Autenticado, respeta rol y tiendas).
- `GET /api/analytics/reports/export/?report_type=<tipo>&export_format=pdf|xlsx|csv&store_id=&preset=` (Admin/Superadmin): 14 tipos de reportes.
- `GET /api/audit/logs/?store_id=<id|all>` (Admin/Superadmin).
