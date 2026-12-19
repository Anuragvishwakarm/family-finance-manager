from django.urls import path

from . import views

L = "loans/<uuid:loan_id>"

urlpatterns = [
    path("loans", views.LoanListCreateView.as_view(), name="loans"),
    path("loans/summary", views.LoanSummaryView.as_view(), name="loan-summary"),
    path("loans/schedule-preview", views.SchedulePreviewView.as_view(), name="loan-preview"),
    path(L, views.LoanDetailView.as_view(), name="loan-detail"),
    path(f"{L}/schedule", views.ScheduleView.as_view(), name="loan-schedule"),
    path(f"{L}/payments", views.PayView.as_view(), name="loan-pay"),
    path(
        f"{L}/payments/<uuid:payment_id>/void",
        views.PaymentVoidView.as_view(),
        name="loan-payment-void",
    ),
    path(f"{L}/prepayments", views.PrepayView.as_view(), name="loan-prepay"),
    path(f"{L}/rate-changes", views.RateChangeView.as_view(), name="loan-rate-change"),
    path(f"{L}/close", views.CloseView.as_view(), name="loan-close"),
]
