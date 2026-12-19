from django.urls import path

from . import views

B = "budgets/<uuid:budget_id>"

urlpatterns = [
    path("budgets", views.BudgetListCreateView.as_view(), name="budgets"),
    path("budgets/current", views.CurrentBudgetView.as_view(), name="budget-current"),
    path("budgets/compare", views.BudgetCompareView.as_view(), name="budget-compare"),
    path(B, views.BudgetDetailView.as_view(), name="budget-detail"),
    path(f"{B}/copy", views.BudgetCopyView.as_view(), name="budget-copy"),
    path(f"{B}/progress", views.BudgetProgressView.as_view(), name="budget-progress"),
]
