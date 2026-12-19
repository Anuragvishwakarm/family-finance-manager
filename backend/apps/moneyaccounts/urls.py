from django.urls import path

from . import views

A = "accounts/<uuid:account_id>"

urlpatterns = [
    path("accounts", views.AccountListCreateView.as_view(), name="money-accounts"),
    path("accounts/summary", views.AccountSummaryView.as_view(), name="money-accounts-summary"),
    path(A, views.AccountDetailView.as_view(), name="money-account-detail"),
    path(f"{A}/statement", views.AccountStatementView.as_view(), name="money-account-statement"),
    path("account-transfers", views.TransferListCreateView.as_view(), name="account-transfers"),
    path(
        "account-transfers/<uuid:transfer_id>/void",
        views.TransferVoidView.as_view(),
        name="account-transfer-void",
    ),
]
