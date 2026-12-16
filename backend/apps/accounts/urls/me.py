from django.urls import path

from .. import views

urlpatterns = [
    path("", views.MeView.as_view(), name="me"),
    path("/change-password", views.ChangePasswordView.as_view(), name="me-change-password"),
]
