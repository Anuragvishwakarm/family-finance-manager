from django.urls import path

from . import views

urlpatterns = [
    path("", views.HouseholdListCreateView.as_view(), name="household-list"),
    path("/<uuid:household_id>", views.HouseholdDetailView.as_view(), name="household-detail"),
    path("/<uuid:household_id>/members", views.MemberListView.as_view(), name="household-members"),
]
