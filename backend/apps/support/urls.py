from django.urls import path

from . import views

T = "support/transfers/<uuid:transfer_id>"

urlpatterns = [
    path("support/summary", views.SupportSummaryView.as_view(), name="support-summary"),
    path("support/contributors", views.ContributorListCreateView.as_view(), name="contributors"),
    path(
        "support/contributors/<uuid:contributor_id>",
        views.ContributorDetailView.as_view(),
        name="contributor-detail",
    ),
    path("support/transfers", views.TransferListCreateView.as_view(), name="transfers"),
    path(T, views.TransferDetailView.as_view(), name="transfer-detail"),
    path(f"{T}/receipts", views.ReceiptCreateView.as_view(), name="transfer-receipts"),
    path(
        f"{T}/receipts/<uuid:receipt_id>/void",
        views.ReceiptVoidView.as_view(),
        name="transfer-receipt-void",
    ),
    path(f"{T}/mark-sent", views.MarkSentView.as_view(), name="transfer-mark-sent"),
    path(f"{T}/cancel", views.CancelView.as_view(), name="transfer-cancel"),
]
