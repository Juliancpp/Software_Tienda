from django.urls import path
from sales.v3_views import (
    CustomerDetailView,
    CustomerListCreateView,
    CustomerPointsHistoryView,
    PromotionDetailView,
    PromotionListCreateView,
    SaleReceiptPdfView,
    SaleReturnListCreateView,
    SuspendedSaleDeleteView,
    SuspendedSaleListCreateView,
)
from sales.views import (
    CreatePosSaleView,
    ExportSalesExcelView,
    SaleDetailView,
    SaleListView,
    SaleVoidOrReturnView,
)

urlpatterns = [
    path("pos/", CreatePosSaleView.as_view(), name="sales-pos-create"),
    path("export/", ExportSalesExcelView.as_view(), name="sales-export"),
    path("customers/", CustomerListCreateView.as_view(), name="sales-customer-list"),
    path("customers/<int:pk>/", CustomerDetailView.as_view(), name="sales-customer-detail"),
    path("customers/<int:pk>/points/", CustomerPointsHistoryView.as_view(), name="sales-customer-points"),
    path("promotions/", PromotionListCreateView.as_view(), name="sales-promo-list"),
    path("promotions/<int:pk>/", PromotionDetailView.as_view(), name="sales-promo-detail"),
    path("suspended/", SuspendedSaleListCreateView.as_view(), name="sales-suspended-list"),
    path("suspended/<int:pk>/", SuspendedSaleDeleteView.as_view(), name="sales-suspended-delete"),
    path("returns/", SaleReturnListCreateView.as_view(), name="sales-return-list"),
    path("", SaleListView.as_view(), name="sales-list"),
    path("<int:pk>/", SaleDetailView.as_view(), name="sales-detail"),
    path("<int:pk>/receipt-pdf/", SaleReceiptPdfView.as_view(), name="sales-receipt-pdf"),
    path(
        "<int:pk>/void/",
        SaleVoidOrReturnView.as_view(),
        {"action_type": "void"},
        name="sales-void",
    ),
    path(
        "<int:pk>/return/",
        SaleVoidOrReturnView.as_view(),
        {"action_type": "return"},
        name="sales-return",
    ),
]
