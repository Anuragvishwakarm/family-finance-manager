from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import HealthView
from apps.households.urls import invitation_urlpatterns
from apps.households.views import HouseholdListCreateView, PermissionCatalogView
from apps.platform.urls import admin_urls
from apps.platform.urls import household_urls as support_access_urls
from apps.privacy import urls as privacy_urls
from apps.reports.views import DownloadView
from apps.subscriptions.views import (
    PublicPlansView,
    SubscriptionView,
    UpgradeRequestCancelView,
    UpgradeRequestListView,
)

# API paths have NO trailing slash (APPEND_SLASH is off), so they pass
# unchanged through the Next.js proxy, which drops trailing slashes.
api_v1 = [
    path("health", HealthView.as_view(), name="health"),
    path("auth/", include("apps.accounts.urls.auth")),
    path(
        "me/households",
        HouseholdListCreateView.as_view(http_method_names=["get"]),
        name="me-households",
    ),
    path("me", include("apps.accounts.urls.me")),
    path("households", include("apps.households.urls")),
    path("households/<uuid:household_id>/", include("apps.catalog.urls")),
    path("households/<uuid:household_id>/", include("apps.ledger.urls")),
    path("households/<uuid:household_id>/", include("apps.bills.urls")),
    path("households/<uuid:household_id>/", include("apps.budgets.urls")),
    path("households/<uuid:household_id>/", include("apps.loans.urls")),
    path("households/<uuid:household_id>/", include("apps.projects.urls")),
    path("households/<uuid:household_id>/", include("apps.support.urls")),
    path("households/<uuid:household_id>/", include("apps.moneyaccounts.urls")),
    path("households/<uuid:household_id>/", include("apps.assistant.urls")),
    path("households/<uuid:household_id>/", include("apps.reports.urls")),
    path("households/<uuid:household_id>/", include("apps.recurring.urls")),
    path("households/<uuid:household_id>/", include("apps.notifications.urls")),
    path("households/<uuid:household_id>/", include(support_access_urls)),
    path("households/<uuid:household_id>/", include(privacy_urls.household_urls)),
    *privacy_urls.me_urls,
    *privacy_urls.public_urls,
    path(
        "households/<uuid:household_id>/subscription",
        SubscriptionView.as_view(),
        name="household-subscription",
    ),
    path(
        "households/<uuid:household_id>/subscription/upgrade-requests",
        UpgradeRequestListView.as_view(),
        name="upgrade-requests",
    ),
    path(
        "households/<uuid:household_id>/subscription/upgrade-requests/<uuid:request_id>/cancel",
        UpgradeRequestCancelView.as_view(),
        name="upgrade-request-cancel",
    ),
    path("plans", PublicPlansView.as_view(), name="plans"),
    # Super Admin console (platform flag + two-factor). Not the Django admin.
    path("admin/", include(admin_urls)),
    path("downloads/<str:token>", DownloadView.as_view(), name="export-download"),
    path("invitations", include(invitation_urlpatterns)),
    path("permissions", PermissionCatalogView.as_view(), name="permissions"),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
