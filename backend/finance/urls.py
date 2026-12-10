from django.urls import path
from finance.views import (
    BackupRecordListView,
    BreakEvenView,
    CommercialGoalDetailView,
    CommercialGoalListCreateView,
    ExpenseDetailView,
    ExpenseExportView,
    ExpenseListCreateView,
    ExpenseRecurringProjectionView,
    ExpenseVoidView,
    IncomeStatementView,
    SmartAlertActionView,
    SmartAlertListView,
    SmartAlertMarkAllReadView,
    SmartAlertSyncView,
)

urlpatterns = [
    path("expenses/", ExpenseListCreateView.as_view(), name="finance-expense-list"),
    path("expenses/projected/", ExpenseRecurringProjectionView.as_view(), name="finance-expense-projected"),
    path("expenses/export/", ExpenseExportView.as_view(), name="finance-expense-export"),
    path("expenses/<int:pk>/", ExpenseDetailView.as_view(), name="finance-expense-detail"),
    path("expenses/<int:pk>/void/", ExpenseVoidView.as_view(), name="finance-expense-void"),
    path("income-statement/", IncomeStatementView.as_view(), name="finance-income-statement"),
    path("break-even/", BreakEvenView.as_view(), name="finance-break-even"),
    path("goals/", CommercialGoalListCreateView.as_view(), name="finance-goal-list"),
    path("goals/<int:pk>/", CommercialGoalDetailView.as_view(), name="finance-goal-detail"),
    path("alerts/", SmartAlertListView.as_view(), name="finance-alert-list"),
    path("alerts/sync/", SmartAlertSyncView.as_view(), name="finance-alert-sync"),
    path("alerts/mark-all-read/", SmartAlertMarkAllReadView.as_view(), name="finance-alert-read-all"),
    path("alerts/<int:pk>/", SmartAlertActionView.as_view(), name="finance-alert-action"),
    path("backups/", BackupRecordListView.as_view(), name="finance-backup-list"),
]
