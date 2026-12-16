from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import HealthView
from apps.households.views import HouseholdListCreateView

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
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
