from django.urls import path
from inventory.advanced_views import (
    InventoryLotListCreateView,
    InventoryShrinkageListCreateView,
    PhysicalCountListCreateView,
    PhysicalCountUpdateConfirmView,
    StockTransferActionView,
    StockTransferListCreateView,
    StockTransferSuggestionsView,
)
from inventory.views import (
    ExportInventoryExcelView,
    InventoryMovementListView,
    RegisterAdjustmentView,
    RegisterPurchaseView,
    StoreStockListView,
    StoreStockThresholdView,
)

urlpatterns = [
    path("stock/", StoreStockListView.as_view(), name="inventory-stock"),
    path("stock/<int:pk>/thresholds/", StoreStockThresholdView.as_view(), name="inventory-thresholds"),
    path("purchases/", RegisterPurchaseView.as_view(), name="inventory-purchase"),
    path("adjustments/", RegisterAdjustmentView.as_view(), name="inventory-adjustment"),
    path("movements/", InventoryMovementListView.as_view(), name="inventory-movements"),
    path("export/", ExportInventoryExcelView.as_view(), name="inventory-export"),
    # V3.0 Inventario avanzado
    path("lots/", InventoryLotListCreateView.as_view(), name="inventory-lots"),
    path("shrinkages/", InventoryShrinkageListCreateView.as_view(), name="inventory-shrinkages"),
    path("counts/", PhysicalCountListCreateView.as_view(), name="inventory-counts"),
    path("counts/<int:pk>/", PhysicalCountUpdateConfirmView.as_view(), name="inventory-count-detail"),
    path("transfers/", StockTransferListCreateView.as_view(), name="inventory-transfers"),
    path("transfers/suggestions/", StockTransferSuggestionsView.as_view(), name="inventory-transfer-suggestions"),
    path("transfers/<int:pk>/confirm/", StockTransferActionView.as_view(), {"action_name": "confirm"}, name="inventory-transfer-confirm"),
    path("transfers/<int:pk>/ship/", StockTransferActionView.as_view(), {"action_name": "ship"}, name="inventory-transfer-ship"),
    path("transfers/<int:pk>/receive/", StockTransferActionView.as_view(), {"action_name": "receive"}, name="inventory-transfer-receive"),
    path("transfers/<int:pk>/cancel/", StockTransferActionView.as_view(), {"action_name": "cancel"}, name="inventory-transfer-cancel"),
]
