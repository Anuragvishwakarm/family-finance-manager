from django.urls import path

from . import views

B = "bills/<uuid:bill_id>"

urlpatterns = [
    path("bill-accounts", views.BillAccountListCreateView.as_view(), name="bill-accounts"),
    path(
        "bill-accounts/<uuid:account_id>",
        views.BillAccountDetailView.as_view(),
        name="bill-account-detail",
    ),
    path("bills", views.BillListCreateView.as_view(), name="bills"),
    path("bills/summary", views.BillSummaryView.as_view(), name="bill-summary"),
    path(B, views.BillDetailView.as_view(), name="bill-detail"),
    path(f"{B}/payments", views.BillPayView.as_view(), name="bill-pay"),
    path(
        f"{B}/payments/<uuid:payment_id>/void",
        views.BillPaymentVoidView.as_view(),
        name="bill-payment-void",
    ),
    path(f"{B}/cancel", views.BillCancelView.as_view(), name="bill-cancel"),
]
