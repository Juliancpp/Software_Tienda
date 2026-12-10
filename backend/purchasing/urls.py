from django.urls import path
from purchasing.views import (
    PurchaseOrderActionView,
    PurchaseOrderDetailView,
    PurchaseOrderFromDemandView,
    PurchaseOrderListCreateView,
    PurchaseOrderPdfView,
    PurchaseOrderReceiveView,
    SupplierComparisonView,
    SupplierEvaluationView,
    SupplierProductDetailView,
    SupplierProductListCreateView,
)

urlpatterns = [
    path("supplier-products/", SupplierProductListCreateView.as_view(), name="purchasing-sp-list"),
    path("supplier-products/<int:pk>/", SupplierProductDetailView.as_view(), name="purchasing-sp-detail"),
    path("compare/<int:product_id>/", SupplierComparisonView.as_view(), name="purchasing-compare"),
    path("suppliers-evaluation/", SupplierEvaluationView.as_view(), name="purchasing-eval"),
    path("orders/", PurchaseOrderListCreateView.as_view(), name="purchasing-order-list"),
    path("orders/from-demand/", PurchaseOrderFromDemandView.as_view(), name="purchasing-order-from-demand"),
    path("orders/<int:pk>/", PurchaseOrderDetailView.as_view(), name="purchasing-order-detail"),
    path("orders/<int:pk>/confirm/", PurchaseOrderActionView.as_view(), {"action_name": "confirm"}, name="purchasing-order-confirm"),
    path("orders/<int:pk>/send/", PurchaseOrderActionView.as_view(), {"action_name": "send"}, name="purchasing-order-send"),
    path("orders/<int:pk>/cancel/", PurchaseOrderActionView.as_view(), {"action_name": "cancel"}, name="purchasing-order-cancel"),
    path("orders/<int:pk>/receive/", PurchaseOrderReceiveView.as_view(), name="purchasing-order-receive"),
    path("orders/<int:pk>/pdf/", PurchaseOrderPdfView.as_view(), name="purchasing-order-pdf"),
]
