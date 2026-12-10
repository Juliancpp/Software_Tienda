from django.urls import path
from stores.views import (
    DemandPlanningSettingsView,
    StoreDetailView,
    StoreListCreateView,
    SystemSettingsView,
)

urlpatterns = [
    path("", StoreListCreateView.as_view(), name="store-list-create"),
    path("settings/", SystemSettingsView.as_view(), name="system-settings"),
    path(
        "demand-settings/",
        DemandPlanningSettingsView.as_view(),
        name="demand-planning-settings",
    ),
    path("<int:pk>/", StoreDetailView.as_view(), name="store-detail"),
]
