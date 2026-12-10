# Estado del Proyecto (`PROJECT_STATUS.md`)

## Versión actual: POS Manager V3.0 (Implementado — Pendiente de validación manual)

### Funcionalidades V1 / V2 / V2.1 conservadas
- **Autenticación y roles**: Login por sesión, CSRF, roles `superadmin`, `store_admin`, `cashier`, aislamiento estricto de tiendas en backend (`resolve_authorized_store_ids`).
- **Importación Excel**: Comando `import_excel_pilot` idempotente y transaccional.
- **Inteligencia de demanda (V2 + V2.1)**: Motor estadístico en `backend/analytics/forecasting.py` (media móvil, media móvil ponderada, tendencia lineal amortiguada, estacionalidad semanal y selección automática por validación temporal walk-forward MAE/WAPE), unidades comerciales de reposición, comando `audit_demand_forecast`, popovers con gráficos Recharts, KPIs interactivos, desglose financiero, panel lateral con React Portal y simulador de compra.

### Funcionalidades V3.0 implementadas
1. **Inteligencia Financiera (`backend/finance/`, `FinancePage.tsx`, `ExpensesPage.tsx`)**:
   - Gestión completa de gastos operativos (fijos/variables, únicos/recurrentes, pagados/pendientes/anulación controlada, proyección sin duplicados, exportación Excel/CSV).
   - Estado de resultados simplificado (ingresos brutos, descuentos, devoluciones, ingresos netos, COGS, ganancia bruta, gastos operativos + mermas sin doble contabilización, ganancia operativa, gráfico waterfall y comparación entre tiendas).
   - Calculadora de punto de equilibrio con simulador interactivo y manejo explícito de margen de contribución `<= 0`.
   - Metas comerciales diarias, semanales y mensuales por tienda/métrica.
2. **Rentabilidad y Estrategia de Precios (`ProductIntelligencePage.tsx`, `backend/products/views.py`)**:
   - Simulador interactivo de precios con escenarios (conservador, base, optimista, personalizado), aplicación explícita confirmada y registro inmutable en `PriceHistory` sin alterar ventas pasadas.
   - Optimización de márgenes (bajo costo, margen cero, debajo del objetivo global/categoría/producto, precio objetivo `costo / (1 - margen)`).
3. **Inteligencia de Productos (`backend/analytics/product_intelligence.py`, `ProductIntelligencePage.tsx`)**:
   - Clasificación ABC (Pareto acumulado configurable) y XYZ (CV configurable) + matriz interactiva ABC-XYZ.
   - Inventario estancado configurable (7/15/30/60/90 días) diferenciando sin demanda, agotado, nuevo y sin datos.
   - Productos comprados juntos (Market Basket: soporte, confianza, lift) y Mapa de calor día×hora (`America/Guayaquil`) estrictamente sobre tickets POS reales (excluye agregados Excel).
4. **Centro de Alertas Inteligentes (`SmartAlert`, `NotificationsBell.tsx`)**:
   - Campana global con deduplicación (`dedup_key`), marcar leída/todas, resolver, posponer y comando `sync_smart_alerts`.
5. **Compras y Proveedores (`backend/purchasing/`, `PurchasesPage.tsx`, `PurchasePlannerTab.tsx`)**:
   - Comparador multiproveedor ponderado, órdenes de compra (borrador → confirmada → enviada → parcial/recibida/cancelada) con PDF no fiscal, generación directa desde el planificador de demanda, recepciones parciales/totales atómicas e idempotentes con lotes, evaluación histórica real de proveedores e integración de pedidos pendientes relevantes + MOQ en el motor de demanda.
6. **Inventario Avanzado (`AdvancedInventoryPage.tsx`, `backend/inventory/advanced_views.py`)**:
   - Lotes y caducidad opcionales con política FEFO en POS y bloqueo configurable de venta de lotes vencidos.
   - Control de mermas atómico integrado al estado de resultados.
   - Conteos físicos con conciliación de movimientos concurrentes ocurridos tras `started_at`.
   - Transferencias entre tiendas con estado `in_transit` (sin duplicar stock) y sugerencias desde demanda.
7. **Mejoras POS (`PosPage.tsx`, `SalesHistoryPage.tsx`, `CustomersPage.tsx`, `backend/sales/v3_views.py`)**:
   - Escáner USB de código de barras (Enter en buscador), promociones con advertencia de venta bajo costo, pagos mixtos (`SalePayment`, solo la porción efectivo suma en arqueo físico), ventas suspendidas sin descontar stock, devoluciones parciales/totales con opción reingreso o merma, comprobantes térmicos 58mm/80mm + PDF no fiscal SRI, clientes frecuentes (LOPDP Ecuador) y programa de puntos opcional.
8. **Experiencia Visual Premium, Configuración Modular, Reportes y Continuidad**:
   - Menú lateral agrupado y colapsable, modo claro/oscuro/sistema persistido por usuario, buscador global `Ctrl+K`, dashboard personalizable + resumen ejecutivo por reglas, configuración modular por pestañas, Centro de Reportes (14 reportes en PDF/Excel/CSV), respaldos PostgreSQL (`backup_database`, `SecurityBackupsPage.tsx`) y scripts de actualización segura para Fedora y Windows.

## Estado real de las pruebas
- Suites creadas en `backend/tests/` (incluyendo la nueva `backend/tests/test_v3_enterprise.py`).
- **Validación pendiente de ejecución manual**: Por política del repositorio (`AGENTS.md`), NO se ejecutaron migraciones, pruebas, compilaciones (`npm run build`, `tsc`) ni comandos de terminal durante la implementación. El usuario debe ejecutar manualmente la validación local.

## Limitaciones conocidas
- Sin facturación electrónica SRI (comprobantes internos no fiscales y órdenes de compra internas).
- El análisis de cesta (Market Basket) y el mapa de calor requieren tickets reales del POS (no inferidos del Excel histórico).
- La generación de respaldos se realiza mediante CLI seguro (`python manage.py backup_database`) o tareas programadas del SO; no se expone ejecución de shell vía HTTP por seguridad.
