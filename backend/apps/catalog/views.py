"""Categories and payment methods API (design 2.6)."""

from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.households.access import HouseholdScopedMixin
from apps.households.errors import BusinessRuleError

from .models import Category, PaymentMethod
from .serializers import CategorySerializer, PaymentMethodSerializer


@extend_schema(
    parameters=[
        OpenApiParameter("kind", str, enum=["EXPENSE", "INCOME"]),
        OpenApiParameter("include_archived", bool),
    ]
)
class CategoryListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    """Flat list (parents and subcategories); the app builds the tree."""

    serializer_class = CategorySerializer
    queryset = Category.objects.all()
    pagination_class = None
    required_permissions = {"GET": "household.view", "POST": "category.manage"}

    def get_queryset(self):
        qs = super().get_queryset()
        kind = self.request.query_params.get("kind")
        if kind in ("EXPENSE", "INCOME"):
            qs = qs.filter(kind=kind)
        if self.request.query_params.get("include_archived") not in ("1", "true"):
            qs = qs.filter(is_archived=False).exclude(parent__is_archived=True)
        return qs

    def perform_create(self, serializer):
        category = serializer.save(household=self.request.household, created_by=self.request.user)
        audit.record(
            "category.created",
            request=self.request,
            entity=category,
            changes={"name": category.name, "kind": category.kind},
        )


class CategoryDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = CategorySerializer
    queryset = Category.objects.all()
    lookup_url_kwarg = "category_id"
    http_method_names = ["get", "patch", "head", "options"]
    required_permissions = {"GET": "household.view", "PATCH": "category.manage"}

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        serializer.save()
        if changes:
            audit.record(
                "category.updated",
                request=self.request,
                entity=serializer.instance,
                changes=changes,
            )


class _ArchiveBase(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "category.manage"}
    archived = True

    @extend_schema(request=None, responses=CategorySerializer)
    def post(self, request, household_id, category_id):
        category = generics.get_object_or_404(
            Category.objects.filter(household=request.household), pk=category_id
        )
        if self.archived and category.is_system:
            raise BusinessRuleError(
                "This category is used by the app itself and cannot be archived.",
                "system_category",
            )
        if not self.archived and category.parent and category.parent.is_archived:
            raise BusinessRuleError("Restore the main category first.", "parent_archived")
        # A category and its subcategories are archived / restored together.
        Category.objects.filter(household=request.household).filter(
            Q(pk=category.pk) | Q(parent=category)
        ).update(is_archived=self.archived)
        category.refresh_from_db()
        audit.record(
            "category.archived" if self.archived else "category.restored",
            request=request,
            entity=category,
            changes={"name": category.name},
        )
        return Response(CategorySerializer(category, context={"request": request}).data)


class CategoryArchiveView(_ArchiveBase):
    archived = True


class CategoryRestoreView(_ArchiveBase):
    archived = False


@extend_schema(parameters=[OpenApiParameter("include_inactive", bool)])
class PaymentMethodListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = PaymentMethodSerializer
    queryset = PaymentMethod.objects.all()
    pagination_class = None
    required_permissions = {"GET": "household.view", "POST": "payment_method.manage"}

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("include_inactive") not in ("1", "true"):
            qs = qs.filter(is_active=True)
        return qs

    def perform_create(self, serializer):
        method = serializer.save(household=self.request.household, created_by=self.request.user)
        audit.record(
            "payment_method.created",
            request=self.request,
            entity=method,
            changes={"label": method.label, "type": method.type},
        )


class PaymentMethodDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = PaymentMethodSerializer
    queryset = PaymentMethod.objects.all()
    lookup_url_kwarg = "method_id"
    http_method_names = ["get", "patch", "head", "options"]
    required_permissions = {"GET": "household.view", "PATCH": "payment_method.manage"}

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        serializer.save()
        if changes:
            audit.record(
                "payment_method.updated",
                request=self.request,
                entity=serializer.instance,
                changes=changes,
            )
