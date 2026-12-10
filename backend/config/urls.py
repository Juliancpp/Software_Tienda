from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls")),
    path("api/stores/", include("stores.urls")),
    path("api/suppliers/", include("suppliers.urls")),
    path("api/products/", include("products.urls")),
    path("api/inventory/", include("inventory.urls")),
    path("api/cash-register/", include("cash_register.urls")),
    path("api/sales/", include("sales.urls")),
    path("api/analytics/", include("analytics.urls")),
    path("api/audit/", include("audit.urls")),
    path("api/finance/", include("finance.urls")),
    path("api/purchasing/", include("purchasing.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
