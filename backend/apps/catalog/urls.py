from django.urls import path

from . import views

urlpatterns = [
    path("categories", views.CategoryListCreateView.as_view(), name="categories"),
    path(
        "categories/<uuid:category_id>", views.CategoryDetailView.as_view(), name="category-detail"
    ),
    path(
        "categories/<uuid:category_id>/archive",
        views.CategoryArchiveView.as_view(),
        name="category-archive",
    ),
    path(
        "categories/<uuid:category_id>/restore",
        views.CategoryRestoreView.as_view(),
        name="category-restore",
    ),
    path("payment-methods", views.PaymentMethodListCreateView.as_view(), name="payment-methods"),
    path(
        "payment-methods/<uuid:method_id>",
        views.PaymentMethodDetailView.as_view(),
        name="payment-method-detail",
    ),
]
