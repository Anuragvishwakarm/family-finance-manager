from django.urls import path

from apps.audit.views import AuditLogListView

from . import views

H = "/<uuid:household_id>"

urlpatterns = [
    path("", views.HouseholdListCreateView.as_view(), name="household-list"),
    path(H, views.HouseholdDetailView.as_view(), name="household-detail"),
    path(f"{H}/settings", views.HouseholdSettingsView.as_view(), name="household-settings"),
    path(f"{H}/leave", views.LeaveHouseholdView.as_view(), name="household-leave"),
    path(f"{H}/members", views.MemberListView.as_view(), name="household-members"),
    path(f"{H}/members/<uuid:member_id>", views.MemberDetailView.as_view(), name="member-detail"),
    path(
        f"{H}/members/<uuid:member_id>/permissions",
        views.MemberPermissionsView.as_view(),
        name="member-permissions",
    ),
    path(f"{H}/roles", views.RoleListCreateView.as_view(), name="household-roles"),
    path(f"{H}/roles/<uuid:role_id>", views.RoleDetailView.as_view(), name="role-detail"),
    path(f"{H}/invitations", views.InvitationListCreateView.as_view(), name="invitations"),
    path(
        f"{H}/invitations/<uuid:invitation_id>",
        views.InvitationDetailView.as_view(),
        name="invitation-detail",
    ),
    path(
        f"{H}/invitations/<uuid:invitation_id>/resend",
        views.InvitationResendView.as_view(),
        name="invitation-resend",
    ),
    path(f"{H}/people", views.FamilyPersonListCreateView.as_view(), name="people"),
    path(
        f"{H}/people/<uuid:person_id>", views.FamilyPersonDetailView.as_view(), name="person-detail"
    ),
    path(f"{H}/audit-logs", AuditLogListView.as_view(), name="audit-logs"),
]

invitation_urlpatterns = [
    path("/<str:token>", views.InvitationPreviewView.as_view(), name="invitation-preview"),
    path("/<str:token>/accept", views.InvitationAcceptView.as_view(), name="invitation-accept"),
]
