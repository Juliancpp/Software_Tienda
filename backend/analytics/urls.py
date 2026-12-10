from django.urls import path
from analytics.views import (
    DashboardAnalyticsView,
    DemandForecastView,
    DemandProductDetailView,
    GlobalSearchView,
    ProductIntelligenceView,
    PurchasePlanExportView,
    ReportsCenterExportView,
)

urlpatterns = [
    path("dashboard/", DashboardAnalyticsView.as_view(), name="analytics-dashboard"),
    path("demand/", DemandForecastView.as_view(), name="analytics-demand"),
    path(
        "demand/product/<int:product_id>/",
        DemandProductDetailView.as_view(),
        name="analytics-demand-product-detail",
    ),
    path(
        "demand/purchase-plan/export/",
        PurchasePlanExportView.as_view(),
        name="analytics-purchase-plan-export",
    ),
    path(
        "product-intelligence/",
        ProductIntelligenceView.as_view(),
        name="analytics-product-intelligence",
    ),
    path("global-search/", GlobalSearchView.as_view(), name="analytics-global-search"),
    path(
        "reports/export/",
        ReportsCenterExportView.as_view(),
        name="analytics-reports-export",
    ),
]
