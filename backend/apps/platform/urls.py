from django.urls import path

from . import views

admin_urls = [
    path("2fa", views.TwoFactorView.as_view(), name="admin-2fa"),
    path("2fa/verify", views.TwoFactorVerifyView.as_view(), name="admin-2fa-verify"),
    path("metrics", views.MetricsView.as_view(), name="admin-metrics"),
    path("households", views.HouseholdListView.as_view(), name="admin-households"),
    path(
        "households/<uuid:household_id>/suspend",
        views.HouseholdStatusView.as_view(action="suspend"),
        name="admin-household-suspend",
    ),
    path(
        "households/<uuid:household_id>/reactivate",
        views.HouseholdStatusView.as_view(action="reactivate"),
        name="admin-household-reactivate",
    ),
    path(
        "households/<uuid:household_id>/subscription",
        views.HouseholdSubscriptionView.as_view(),
        name="admin-household-subscription",
    ),
    path(
        "households/<uuid:household_id>/support-access",
        views.HouseholdSupportView.as_view(),
        name="admin-household-support",
    ),
    path("upgrade-requests", views.UpgradeRequestAdminListView.as_view(), name="admin-upgrades"),
    *[
        path(
            f"households/<uuid:household_id>/upgrade-requests/<uuid:request_id>/{action}",
            views.UpgradeRequestDecideView.as_view(action=action),
            name=f"admin-upgrade-{action}",
        )
        for action in ("approve", "decline")
    ],
    path("users", views.UserListView.as_view(), name="admin-users"),
    path(
        "users/<uuid:user_id>/suspend",
        views.UserStatusView.as_view(action="suspend"),
        name="admin-user-suspend",
    ),
    path(
        "users/<uuid:user_id>/reactivate",
        views.UserStatusView.as_view(action="reactivate"),
        name="admin-user-reactivate",
    ),
    path("plans", views.PlanListView.as_view(), name="admin-plans"),
    path("plans/<uuid:plan_id>", views.PlanDetailView.as_view(), name="admin-plan"),
    path("audit-logs", views.AuditView.as_view(), name="admin-audit"),
]

household_urls = [
    path("support-access", views.SupportAccessListView.as_view(), name="support-access"),
    *[
        path(
            f"support-access/<uuid:grant_id>/{action}",
            views.SupportAccessActionView.as_view(action=action),
            name=f"support-access-{action}",
        )
        for action in ("approve", "reject", "revoke")
    ],
]
