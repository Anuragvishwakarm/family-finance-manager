from django.urls import path

from . import views

P = "projects/<uuid:project_id>"

urlpatterns = [
    path("projects", views.ProjectListCreateView.as_view(), name="projects"),
    path(P, views.ProjectDetailView.as_view(), name="project-detail"),
    path(f"{P}/summary", views.ProjectSummaryView.as_view(), name="project-summary"),
    path(f"{P}/cost-lines", views.CostLineListView.as_view(), name="project-lines"),
    path(
        f"{P}/cost-lines/<uuid:item_id>",
        views.CostLineDetailView.as_view(),
        name="project-line-detail",
    ),
    path(f"{P}/milestones", views.MilestoneListView.as_view(), name="project-milestones"),
    path(
        f"{P}/milestones/<uuid:item_id>",
        views.MilestoneDetailView.as_view(),
        name="project-milestone-detail",
    ),
    path(f"{P}/payments", views.PaymentListCreateView.as_view(), name="project-payments"),
    path(
        f"{P}/payments/<uuid:txn_id>/void",
        views.PaymentVoidView.as_view(),
        name="project-payment-void",
    ),
    path("contractors", views.ContractorListCreateView.as_view(), name="contractors"),
    path(
        "contractors/<uuid:contractor_id>",
        views.ContractorDetailView.as_view(),
        name="contractor-detail",
    ),
]
