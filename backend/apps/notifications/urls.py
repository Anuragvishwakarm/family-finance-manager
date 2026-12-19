from django.urls import path

from . import views

urlpatterns = [
    path("notifications", views.NotificationListView.as_view(), name="notifications"),
    path("notifications/read-all", views.MarkReadView.as_view(), name="notifications-read-all"),
    path(
        "notifications/<uuid:notification_id>/read",
        views.MarkReadView.as_view(),
        name="notification-read",
    ),
    path(
        "notification-preferences",
        views.PreferencesView.as_view(),
        name="notification-preferences",
    ),
]
