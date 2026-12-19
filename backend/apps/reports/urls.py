from django.urls import path

from . import views

urlpatterns = [
    path("reports", views.ReportCatalogView.as_view(), name="reports"),
    path("reports/<slug:key>", views.ReportView.as_view(), name="report"),
    path("exports", views.ExportListCreateView.as_view(), name="exports"),
    path("exports/<uuid:export_id>", views.ExportDetailView.as_view(), name="export-detail"),
]
