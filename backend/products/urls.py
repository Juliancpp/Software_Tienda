from django.urls import path
from products.views import (
    ApplySimulatedPriceView,
    CategoryListCreateView,
    MarginOptimizationView,
    PosCatalogView,
    ProductDetailView,
    ProductListCreateView,
    ProductPriceHistoryView,
    ProductStorePriceView,
)

urlpatterns = [
    path("categories/", CategoryListCreateView.as_view(), name="category-list-create"),
    path("pos-catalog/", PosCatalogView.as_view(), name="pos-catalog"),
    path("margin-optimization/", MarginOptimizationView.as_view(), name="product-margin-optimization"),
    path("", ProductListCreateView.as_view(), name="product-list-create"),
    path("<int:pk>/", ProductDetailView.as_view(), name="product-detail"),
    path("<int:pk>/price-history/", ProductPriceHistoryView.as_view(), name="product-price-history"),
    path("<int:pk>/store-price/", ProductStorePriceView.as_view(), name="product-store-price"),
    path("<int:pk>/apply-price/", ApplySimulatedPriceView.as_view(), name="product-apply-price"),
]
