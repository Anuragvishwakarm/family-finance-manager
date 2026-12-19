from django.urls import path

from . import views

household_urls = [
    path("data-export", views.HouseholdExportView.as_view(), name="household-data-export"),
    path("delete-request", views.HouseholdDeleteRequestView.as_view(), name="household-delete"),
    path(
        "delete-cancel", views.HouseholdDeleteCancelView.as_view(), name="household-delete-cancel"
    ),
]

me_urls = [
    path("me/data-export", views.MyDataView.as_view(), name="me-data-export"),
    path("me/delete-account", views.DeleteAccountView.as_view(), name="me-delete-account"),
]

public_urls = [path("legal", views.LegalView.as_view(), name="legal")]
