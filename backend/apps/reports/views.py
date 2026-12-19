"""Reports and exports API (design 2.12, 2.13)."""

from datetime import date

from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import generics, serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import household_context
from apps.core.views import TenantAPIView
from apps.households.access import HouseholdScopedMixin, MissingPermission
from apps.ledger.calculations import month_end, month_start
from apps.ledger.serializers import household_today

from . import builders, services
from .models import ExportJob

OPTION_KEYS = ("flow", "opening", "by")


def _period(params, today):
    try:
        start = date.fromisoformat(params["from"]) if params.get("from") else month_start(today)
        end = date.fromisoformat(params["to"]) if params.get("to") else month_end(start)
    except ValueError:
        raise ValidationError({"from": ["Use the format YYYY-MM-DD."]}) from None
    return start, end


def _spec(request, key):
    spec = builders.REGISTRY.get(key)
    if spec is None:
        raise NotFound("No such report.")
    if services.missing_permission(request.membership, key):
        raise MissingPermission()
    return spec


class ReportCatalogView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "report.view"}

    @extend_schema(operation_id="reports_catalog", responses=OpenApiTypes.OBJECT)
    def get(self, request, household_id):
        m = request.membership
        return Response(
            [
                {
                    "key": s.key,
                    "title": s.title,
                    "group": s.group,
                    "description": s.description,
                    "options": list(s.options),
                    "available": all(m.has_perm(p) for p in s.permissions),
                }
                for s in builders.SPECS
            ]
        )


class ReportView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "report.view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("from", date),
            OpenApiParameter("to", date),
            OpenApiParameter("flow", str, enum=["expense", "income"]),
            OpenApiParameter("opening", str, description="Cash flow: opening balance"),
            OpenApiParameter("by", str, enum=["month", "date"], description="Support by month"),
        ],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request, household_id, key):
        _spec(request, key)
        start, end = _period(request.query_params, household_today(request.household))
        opts = {k: request.query_params[k] for k in OPTION_KEYS if k in request.query_params}
        ctx = services.context(request.household, request.user, request.membership)
        try:
            report = builders.build(ctx, key, start, end, opts)
        except builders.ReportError as exc:
            raise ValidationError({"from": [str(exc)]}) from None
        return Response(report.as_json())


class ExportInput(serializers.Serializer):
    report_type = serializers.ChoiceField(choices=list(builders.REGISTRY))
    format = serializers.ChoiceField(choices=ExportJob.Format.choices)
    to = serializers.DateField()
    options = serializers.DictField(child=serializers.CharField(), required=False)

    def get_fields(self):
        fields = super().get_fields()
        fields["from"] = serializers.DateField()  # "from" is a keyword in Python
        return fields


class ExportJobSerializer(serializers.ModelSerializer):
    format_label = serializers.CharField(source="get_format_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = ExportJob
        fields = [
            "id",
            "report_type",
            "title",
            "format",
            "format_label",
            "params",
            "status",
            "status_label",
            "file_name",
            "size",
            "row_count",
            "created_at",
            "finished_at",
            "expires_at",
            "error",
            "download_url",
        ]

    def get_download_url(self, obj) -> str | None:
        if obj.status != ExportJob.Status.DONE:
            return None
        return f"/api/v1/downloads/{services.download_token(obj)}"


class ExportListCreateView(HouseholdScopedMixin, generics.ListAPIView):
    serializer_class = ExportJobSerializer
    queryset = ExportJob.objects.defer("content")
    pagination_class = None
    required_permissions = {"GET": "report.export", "POST": "report.export"}

    def get_queryset(self):
        services.expire_old(self.request.household)
        return super().get_queryset().filter(created_by=self.request.user)[:20]

    @extend_schema(
        request=ExportInput, responses={201: ExportJobSerializer, 202: ExportJobSerializer}
    )
    def post(self, request, household_id):
        body = ExportInput(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        _spec(request, data["report_type"])
        params = {
            "from": data["from"].isoformat(),
            "to": data["to"].isoformat(),
            "options": {k: v for k, v in data.get("options", {}).items() if k in OPTION_KEYS},
        }
        try:
            job = services.create(
                request=request, key=data["report_type"], fmt=data["format"], params=params
            )
        except builders.ReportError as exc:
            raise ValidationError({"from": [str(exc)]}) from None
        done = job.status == ExportJob.Status.DONE
        return Response(
            ExportJobSerializer(job).data,
            status=status.HTTP_201_CREATED if done else status.HTTP_202_ACCEPTED,
        )


class ExportDetailView(HouseholdScopedMixin, generics.RetrieveAPIView):
    serializer_class = ExportJobSerializer
    queryset = ExportJob.objects.defer("content")
    lookup_url_kwarg = "export_id"
    required_permissions = {"GET": "report.export"}

    def get_queryset(self):
        services.expire_old(self.request.household)
        return super().get_queryset().filter(created_by=self.request.user)


class DownloadView(TenantAPIView):
    """The file itself. The signed link (15 minutes) is the permission, so a
    browser can open it directly; it only works for the person who made it."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, token):
        claims = services.read_token(token)
        with household_context(claims["h"], user_id=claims["u"]):
            job = ExportJob.objects.filter(
                pk=claims["j"],
                household_id=claims["h"],
                created_by_id=claims["u"],
                status=ExportJob.Status.DONE,
            ).first()
            if job is None or job.content is None:
                raise NotFound("This file is no longer available. Export the report again.")
            response = HttpResponse(bytes(job.content), content_type=job.content_type)
        response["Content-Disposition"] = f'attachment; filename="{job.file_name}"'
        response["Cache-Control"] = "private, no-store"
        return response
