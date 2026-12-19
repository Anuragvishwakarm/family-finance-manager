"""Home projects API (design 2.10, W9)."""

from django.db import transaction as db_transaction
from django.db.models import ProtectedError
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.households.access import HouseholdScopedMixin
from apps.households.errors import BusinessRuleError
from apps.ledger.serializers import household_today
from apps.ledger.services import Conflict

from . import services
from .models import Contractor, Project, ProjectCostLine, ProjectMilestone
from .serializers import (
    ContractorSerializer,
    CostLineSerializer,
    MilestoneSerializer,
    PaymentInputSerializer,
    ProjectCreateSerializer,
    ProjectPaymentSerializer,
    ProjectSerializer,
)

PROJECTS = Project.objects.select_related("contractor", "category", "subcategory")
VIEW, MANAGE = "project.view", "project.manage"


def _project(request, project_id):
    return generics.get_object_or_404(PROJECTS.filter(household=request.household), pk=project_id)


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if value is None or isinstance(value, bool | int | str):
        return value
    return str(value)


def _detail(request, project):
    project = PROJECTS.get(pk=project.pk)
    data = ProjectSerializer(project, context={"request": request}).data
    data["summary"] = _plain(services.summary(project))
    data["payments"] = ProjectPaymentSerializer(
        services.payments(project)
        .select_related("payment_method", "paid_by_person", "created_by")
        .order_by("-txn_date", "-created_at"),
        many=True,
    ).data
    return data


ACTIVE_STATUSES = ("PLANNED", "IN_PROGRESS", "ON_HOLD")


@extend_schema(
    parameters=[OpenApiParameter("status", str, enum=["active", "completed", "all"])],
)
class ProjectListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = ProjectSerializer
    queryset = PROJECTS
    pagination_class = None
    required_permissions = {"GET": VIEW, "POST": MANAGE}

    def get_queryset(self):
        qs = super().get_queryset()
        wanted = self.request.query_params.get("status", "all")
        if wanted == "active":
            return qs.exclude(status__in=services.CLOSED)
        if wanted == "completed":
            return qs.filter(status__in=services.CLOSED)
        return qs

    @extend_schema(request=ProjectCreateSerializer, responses={201: ProjectSerializer})
    def post(self, request, *args, **kwargs):
        body = ProjectCreateSerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        lines = data.pop("cost_lines", [])
        milestones = data.pop("milestones", [])
        owner = {"household": request.household, "created_by": request.user}
        from apps.subscriptions import entitlements

        if data.get("status", Project.Status.PLANNED) in ACTIVE_STATUSES:
            entitlements.check(request.household, "projects.max_active")
        project = Project.objects.create(**owner, **data)
        for i, line in enumerate(lines):
            ProjectCostLine.objects.create(**owner, project=project, **{"sort_order": i, **line})
        for i, ms in enumerate(milestones):
            ProjectMilestone.objects.create(**owner, project=project, **{"sort_order": i, **ms})
        audit.record(
            "project.created",
            request=request,
            entity=project,
            changes={
                "name": project.name,
                "estimate": str(services.summary(project)["estimate"]),
            },
        )
        return Response(_detail(request, project), status=status.HTTP_201_CREATED)


class ProjectDetailView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": VIEW, "PATCH": MANAGE}

    @extend_schema(responses=ProjectSerializer)
    def get(self, request, household_id, project_id):
        return Response(_detail(request, _project(request, project_id)))

    @extend_schema(request=ProjectSerializer, responses=ProjectSerializer)
    def patch(self, request, household_id, project_id):
        project = _project(request, project_id)
        version = request.data.get("version")
        if version is not None and int(version) != project.version:
            raise Conflict()
        body = ProjectSerializer(
            project, data=request.data, partial=True, context={"request": request}
        )
        body.is_valid(raise_exception=True)
        data = body.validated_data
        if data.get("status") == Project.Status.COMPLETED and not (
            data.get("end_date") or project.end_date
        ):
            today = household_today(request.household)
            start = data.get("start_date") or project.start_date
            data["end_date"] = max(today, start) if start else today
        changes = audit.diff(project, data)
        body.save(version=project.version + 1)
        if changes:
            action = "project.status_changed" if set(changes) == {"status"} else "project.updated"
            audit.record(
                action,
                request=request,
                entity=project,
                changes={"project": project.name, **changes},
            )
        return Response(_detail(request, project))


class ProjectSummaryView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": VIEW}

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request, household_id, project_id):
        return Response(_plain(services.summary(_project(request, project_id))))


class _Child(HouseholdScopedMixin, APIView):
    """Cost lines and milestones share these views."""

    model = ProjectCostLine
    serializer = CostLineSerializer
    related = "cost_lines"
    noun = "project.line_added"


class _ChildListView(_Child):
    required_permissions = {"GET": VIEW, "POST": MANAGE}

    def get(self, request, household_id, project_id):
        project = _project(request, project_id)
        return Response(self.serializer(getattr(project, self.related).all(), many=True).data)

    def post(self, request, household_id, project_id):
        project = _project(request, project_id)
        body = self.serializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        order = getattr(project, self.related).count()
        item = body.save(
            household=request.household,
            created_by=request.user,
            project=project,
            sort_order=body.validated_data.get("sort_order", order),
        )
        audit.record(
            self.noun,
            request=request,
            entity=project,
            changes={"project": project.name, "item": str(item)},
        )
        return Response(_detail(request, project), status=status.HTTP_201_CREATED)


class _ChildDetailView(_Child):
    required_permissions = {"PATCH": MANAGE, "DELETE": MANAGE}

    def _item(self, request, project, item_id):
        return generics.get_object_or_404(getattr(project, self.related).all(), pk=item_id)

    def patch(self, request, household_id, project_id, item_id):
        project = _project(request, project_id)
        item = self._item(request, project, item_id)
        body = self.serializer(item, data=request.data, partial=True, context={"request": request})
        body.is_valid(raise_exception=True)
        changes = audit.diff(item, body.validated_data)
        body.save()
        if changes:
            audit.record(
                f"{self.noun.rsplit('_', 1)[0]}_updated",
                request=request,
                entity=project,
                changes={"item": str(item), **changes},
            )
        return Response(_detail(request, project))

    def delete(self, request, household_id, project_id, item_id):
        project = _project(request, project_id)
        item = self._item(request, project, item_id)
        try:
            with db_transaction.atomic():
                item.delete()
        except ProtectedError:
            raise BusinessRuleError(
                "Payments are linked to this. Void those payments first.", "has_payments"
            ) from None
        audit.record(
            f"{self.noun.rsplit('_', 1)[0]}_removed",
            request=request,
            entity=project,
            changes={"item": str(item)},
        )
        return Response(_detail(request, project))


class CostLineListView(_ChildListView):
    @extend_schema(responses=CostLineSerializer(many=True))
    def get(self, *args, **kwargs):
        return super().get(*args, **kwargs)

    @extend_schema(request=CostLineSerializer, responses={201: ProjectSerializer})
    def post(self, *args, **kwargs):
        return super().post(*args, **kwargs)


class MilestoneListView(_ChildListView):
    model = ProjectMilestone
    serializer = MilestoneSerializer
    related = "milestones"
    noun = "project.milestone_added"

    @extend_schema(responses=MilestoneSerializer(many=True))
    def get(self, *args, **kwargs):
        return super().get(*args, **kwargs)

    @extend_schema(request=MilestoneSerializer, responses={201: ProjectSerializer})
    def post(self, *args, **kwargs):
        return super().post(*args, **kwargs)


class CostLineDetailView(_ChildDetailView):
    @extend_schema(request=CostLineSerializer, responses=ProjectSerializer)
    def patch(self, *args, **kwargs):
        return super().patch(*args, **kwargs)

    @extend_schema(responses=ProjectSerializer)
    def delete(self, *args, **kwargs):
        return super().delete(*args, **kwargs)


class MilestoneDetailView(_ChildDetailView):
    model = ProjectMilestone
    serializer = MilestoneSerializer
    related = "milestones"
    noun = "project.milestone_added"

    @extend_schema(request=MilestoneSerializer, responses=ProjectSerializer)
    def patch(self, *args, **kwargs):
        return super().patch(*args, **kwargs)

    @extend_schema(responses=ProjectSerializer)
    def delete(self, *args, **kwargs):
        return super().delete(*args, **kwargs)


class PaymentListCreateView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": VIEW, "POST": MANAGE}

    @extend_schema(responses=ProjectPaymentSerializer(many=True))
    def get(self, request, household_id, project_id):
        project = _project(request, project_id)
        rows = services.payments(project).select_related(
            "payment_method", "paid_by_person", "created_by"
        )
        return Response(ProjectPaymentSerializer(rows, many=True).data)

    @extend_schema(request=PaymentInputSerializer, responses={201: ProjectSerializer})
    def post(self, request, household_id, project_id):
        project = _project(request, project_id)
        body = PaymentInputSerializer(
            data=request.data, project=project, context={"request": request}
        )
        body.is_valid(raise_exception=True)
        services.pay(request=request, project=project, data=body.validated_data)
        return Response(_detail(request, project), status=status.HTTP_201_CREATED)


class PaymentVoidView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": MANAGE}

    @extend_schema(request=None, responses=ProjectSerializer)
    def post(self, request, household_id, project_id, txn_id):
        project = _project(request, project_id)
        txn = generics.get_object_or_404(services.payments(project), pk=txn_id)
        services.void_payment(request=request, project=project, txn=txn)
        return Response(_detail(request, project))


class ContractorListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = ContractorSerializer
    queryset = Contractor.objects.all()
    pagination_class = None
    required_permissions = {"GET": VIEW, "POST": MANAGE}

    def perform_create(self, serializer):
        c = serializer.save(household=self.request.household, created_by=self.request.user)
        audit.record(
            "contractor.created",
            request=self.request,
            entity=c,
            changes={"name": c.name, "trade": c.trade},
        )


class ContractorDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = ContractorSerializer
    queryset = Contractor.objects.all()
    lookup_url_kwarg = "contractor_id"
    http_method_names = ["get", "patch", "head", "options"]
    required_permissions = {"GET": VIEW, "PATCH": MANAGE}

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        serializer.save()
        if changes:
            audit.record(
                "contractor.updated",
                request=self.request,
                entity=serializer.instance,
                changes=changes,
            )
