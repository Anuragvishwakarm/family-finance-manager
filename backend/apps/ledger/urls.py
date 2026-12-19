from django.urls import path

from . import views

T = "<uuid:txn_id>"

urlpatterns = [
    path("income", views.IncomeListCreateView.as_view(), name="income"),
    path(f"income/{T}", views.IncomeDetailView.as_view(), name="income-detail"),
    path(f"income/{T}/void", views.IncomeVoidView.as_view(), name="income-void"),
    path("expenses", views.ExpenseListCreateView.as_view(), name="expenses"),
    path("expenses/check-duplicate", views.DuplicateCheckView.as_view(), name="expense-dupes"),
    path(f"expenses/{T}", views.ExpenseDetailView.as_view(), name="expense-detail"),
    path(f"expenses/{T}/void", views.ExpenseVoidView.as_view(), name="expense-void"),
    path("transactions", views.TransactionListView.as_view(), name="transactions"),
    path("dashboard/summary", views.DashboardSummaryView.as_view(), name="dashboard-summary"),
    path(
        "dashboard/category-breakdown",
        views.CategoryBreakdownView.as_view(),
        name="dashboard-categories",
    ),
    path("dashboard/trend", views.TrendView.as_view(), name="dashboard-trend"),
]
