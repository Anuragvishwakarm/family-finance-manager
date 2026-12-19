"""Super Admin console API (design 2.17) and the household side of support access."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema, inline_serializer
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.modules import hidden_plan_features
from apps.core.tenancy import household_context
from apps.core.views import TenantAPIView
from apps.households.access import HouseholdScopedMixin
from apps.subscriptions.features import BY_CODE
from apps.subscriptions.models import Plan, PlanFeature

from . import services
from .models import MAX_HOURS, SupportAccessGrant
from .permissions import HasAdminSession, IsPlatformAdmin

IST = ZoneInfo("Asia/Kolkata")

ADMIN = [IsAuthenticated, IsPlatformAdmin, HasAdminSession]


# ---- two-factor ----------------------------------------------------------------


class TwoFactorView(TenantAPIView):
    """GET: is 2FA set up? POST: make a new secret and QR code (first time only)."""

    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    @extend_schema(
        operation_id="admin_2fa_status",
        responses=inline_serializer("TwoFactorStatus", {"enabled": serializers.BooleanField()}),
    )
    def get(self, request):
        return Response({"enabled": request.user.totp_enabled})

    @extend_schema(operation_id="admin_2fa_setup", request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        return Response(services.totp_setup(request.user))


class TwoFactorVerifyView(TenantAPIView):
    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    @extend_schema(
        request=inline_serializer("TwoFactorCode", {"code": serializers.CharField()}),
        responses=inline_serializer("AdminSession", {"access": serializers.CharField()}),
    )
    def post(self, request):
        code = str(request.data.get("code", ""))[:10]
        return Response({"access": services.totp_verify(request, code)})


# ---- overview ---------------------------------------------------------------------


def _month_starts(today: date, months: int) -> list[date]:
    first = today.replace(day=1)
    out = []
    for i in range(months - 1, -1, -1):
        y, m = divmod(first.year * 12 + first.month - 1 - i, 12)
        out.append(date(y, m + 1, 1))
    return out


class MetricsView(TenantAPIView):
    """Platform numbers for the console overview. Counts only, never a family's money."""

    permission_classes = ADMIN

    @extend_schema(operation_id="admin_metrics", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        now = timezone.now()
        month_ago = now - timedelta(days=30)
        hh = services.households()
        users = User.objects.all()
        by_plan: dict[str, int] = {}
        for h in hh:
            by_plan[h["plan_name"] or "None"] = by_plan.get(h["plan_name"] or "None", 0) + 1

        # Last 12 months (India time): new users, new households, entries recorded.
        today = timezone.localtime(now, IST).date()
        months = _month_starts(today, 12)
        since = datetime.combine(months[0], time.min, tzinfo=IST)
        trend = {
            m: {"month": m.isoformat(), "users": 0, "households": 0, "entries": 0} for m in months
        }
        for joined in users.filter(date_joined__gte=since).values_list("date_joined", flat=True):
            trend[timezone.localtime(joined, IST).date().replace(day=1)]["users"] += 1
        for h in hh:
            if h["created_at"] >= since:
                trend[timezone.localtime(h["created_at"], IST).date().replace(day=1)][
                    "households"
                ] += 1
        for row in services._rows("SELECT * FROM ffm_admin_monthly_entries(%s)", [since]):
            if row["month"] in trend:
                trend[row["month"]]["entries"] = row["entries"]

        upgrades = services._rows("SELECT * FROM ffm_admin_upgrade_requests(%s)", ["ALL"])
        approved_30d = [
            u
            for u in upgrades
            if u["status"] == "APPROVED" and u["decided_at"] and u["decided_at"] >= month_ago
        ]
        default_codes = set(Plan.objects.filter(is_default=True).values_list("code", flat=True))
        return Response(
            {
                "users": users.count(),
                "users_verified": users.filter(is_email_verified=True).count(),
                "users_suspended": users.filter(status=User.Status.SUSPENDED).count(),
                "signups_30d": users.filter(date_joined__gte=month_ago).count(),
                "households": len(hh),
                "households_new_30d": sum(1 for h in hh if h["created_at"] >= month_ago),
                "households_active_30d": sum(
                    1 for h in hh if h["last_activity"] and h["last_activity"] >= month_ago
                ),
                "households_suspended": sum(1 for h in hh if h["status"] == "SUSPENDED"),
                "households_deletion_pending": sum(
                    1 for h in hh if h["status"] == "DELETION_PENDING"
                ),
                "households_paid": sum(
                    1 for h in hh if h["plan_code"] and h["plan_code"] not in default_codes
                ),
                "households_by_plan": by_plan,
                "transactions": sum(h["transactions"] for h in hh),
                "upgrades_pending": sum(1 for u in upgrades if u["status"] == "PENDING"),
                "upgrades_approved_30d": len(approved_30d),
                "trend": list(trend.values()),
            }
        )


class HouseholdListView(TenantAPIView):
    """Metadata only: name, status, members, number of entries, plan. Never amounts."""

    permission_classes = ADMIN

    @extend_schema(
        operation_id="admin_households",
        parameters=[OpenApiParameter("q", str)],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        q = request.query_params.get("q", "").strip().lower()
        rows = [h for h in services.households() if not q or q in h["name"].lower()]
        return Response(rows)


class HouseholdStatusView(TenantAPIView):
    permission_classes = ADMIN
    action = ""

    @extend_schema(
        request=inline_serializer("StatusReason", {"reason": serializers.CharField()}),
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, household_id):
        reason = str(request.data.get("reason", "")).strip()[:300]
        if not reason:
            raise serializers.ValidationError({"reason": ["Please give a reason."]})
        status = "SUSPENDED" if self.action == "suspend" else "ACTIVE"
        services.set_household_status(request, household_id, status, reason)
        return Response({"status": status})


class HouseholdSubscriptionView(TenantAPIView):
    permission_classes = ADMIN

    @extend_schema(
        request=inline_serializer(
            "ChangePlan",
            {
                "plan_code": serializers.CharField(),
                "current_period_end": serializers.DateField(required=False, allow_null=True),
                "note": serializers.CharField(required=False, allow_blank=True),
            },
        ),
        responses=OpenApiTypes.OBJECT,
    )
    def patch(self, request, household_id):
        plan = generics.get_object_or_404(Plan, code=request.data.get("plan_code", ""))
        end = request.data.get("current_period_end") or None
        if end:
            end = serializers.DateField().to_internal_value(end)
        if not plan.is_default and end is None:
            raise serializers.ValidationError(
                {"current_period_end": ["A paid plan needs an end date."]}
            )
        services.change_plan(
            request, household_id, plan, end, str(request.data.get("note", ""))[:300]
        )
        return Response({"plan": plan.code, "current_period_end": end})


class GrantSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    requested_by = serializers.CharField(source="requested_by.full_name", read_only=True)
    decided_by = serializers.CharField(source="decided_by.full_name", default=None, read_only=True)

    class Meta:
        model = SupportAccessGrant
        fields = [
            "id",
            "household_id",
            "reason",
            "status",
            "hours",
            "requested_by",
            "decided_by",
            "decided_at",
            "expires_at",
            "ended_at",
            "views",
            "created_at",
        ]

    def get_status(self, obj) -> str:
        return obj.live_status(timezone.now())


class HouseholdSupportView(TenantAPIView):
    """Super Admin: see and make support-access requests for one household."""

    permission_classes = ADMIN

    @extend_schema(operation_id="admin_support_list", responses=GrantSerializer(many=True))
    def get(self, request, household_id):
        with household_context(household_id):
            grants = SupportAccessGrant.objects.filter(household_id=household_id).select_related(
                "requested_by", "decided_by"
            )
            return Response(GrantSerializer(grants, many=True).data)

    @extend_schema(
        operation_id="admin_support_request",
        request=inline_serializer("SupportRequest", {"reason": serializers.CharField()}),
        responses=GrantSerializer,
    )
    def post(self, request, household_id):
        reason = str(request.data.get("reason", "")).strip()[:300]
        if len(reason) < 10:
            raise serializers.ValidationError(
                {"reason": ["Explain in a sentence why you need to look (10+ characters)."]}
            )
        grant = services.request_access(request, household_id, reason)
        return Response(GrantSerializer(grant).data, status=201)


class UserListView(TenantAPIView):
    permission_classes = ADMIN

    @extend_schema(
        operation_id="admin_users",
        parameters=[OpenApiParameter("q", str)],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        q = request.query_params.get("q", "").strip()
        users = User.objects.order_by("-date_joined")
        if q:
            users = users.filter(Q(email__icontains=q) | Q(full_name__icontains=q))
        counts: dict = {}
        for m in services.memberships():
            if m["status"] == "ACTIVE":
                c = counts.setdefault(m["user_id"], [0, 0])
                c[0] += 1
                c[1] += m["role_code"] == "admin"
        return Response(
            [
                {
                    "id": str(u.pk),
                    "email": u.email,
                    "full_name": u.full_name,
                    "status": u.status,
                    "is_email_verified": u.is_email_verified,
                    "is_platform_admin": u.is_platform_admin,
                    "date_joined": u.date_joined,
                    "last_login": u.last_login,
                    "households": counts.get(u.pk, [0, 0])[0],
                    "admin_of": counts.get(u.pk, [0, 0])[1],
                }
                for u in users[:200]
            ]
        )


class UserStatusView(TenantAPIView):
    permission_classes = ADMIN
    action = ""

    @extend_schema(
        request=inline_serializer("UserStatusReason", {"reason": serializers.CharField()}),
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, user_id):
        user = generics.get_object_or_404(User, pk=user_id)
        reason = str(request.data.get("reason", "")).strip()[:300]
        if not reason:
            raise serializers.ValidationError({"reason": ["Please give a reason."]})
        services.set_user_status(request, user, self.action == "suspend", reason)
        return Response({"status": user.status})


# ---- plans -----------------------------------------------------------------------------


def plan_json(plan: Plan) -> dict:
    feats = {f.code: f for f in plan.features.all()}
    return {
        "id": str(plan.pk),
        "code": plan.code,
        "name": plan.name,
        "description": plan.description,
        "price_monthly": plan.price_monthly,
        "price_yearly": plan.price_yearly,
        "is_public": plan.is_public,
        "is_default": plan.is_default,
        "features": [
            {
                **meta,
                "enabled": feats[code].enabled if code in feats else False,
                "limit": feats[code].limit if code in feats else None,
            }
            for code, meta in BY_CODE.items()
            if code not in hidden_plan_features()
        ],
    }


class PlanWriteSerializer(serializers.Serializer):
    code = serializers.SlugField(max_length=30, required=False)
    name = serializers.CharField(max_length=60, required=False)
    description = serializers.CharField(max_length=300, required=False, allow_blank=True)
    price_monthly = serializers.DecimalField(10, 2, required=False, allow_null=True, min_value=0)
    price_yearly = serializers.DecimalField(10, 2, required=False, allow_null=True, min_value=0)
    is_public = serializers.BooleanField(required=False)
    features = serializers.ListField(child=serializers.DictField(), required=False)


def _save_features(request, plan, rows):
    for row in rows or []:
        code = row.get("code")
        if code not in BY_CODE:
            raise serializers.ValidationError({"features": [f"Unknown feature {code}."]})
        limit = row.get("limit")
        if limit not in (None, "") and (not str(limit).isdigit()):
            raise serializers.ValidationError({"features": [f"{code}: limit must be a number."]})
        PlanFeature.objects.update_or_create(
            plan=plan,
            code=code,
            defaults={
                "enabled": bool(row.get("enabled", True)),
                "limit": None if limit in (None, "") else int(limit),
            },
        )


class PlanListView(TenantAPIView):
    permission_classes = ADMIN

    @extend_schema(operation_id="admin_plans", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response([plan_json(p) for p in Plan.objects.prefetch_related("features")])

    @extend_schema(
        operation_id="admin_plan_create", request=PlanWriteSerializer, responses=OpenApiTypes.OBJECT
    )
    def post(self, request):
        data = PlanWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        feats = v.pop("features", [])
        if not v.get("code") or not v.get("name"):
            raise serializers.ValidationError({"code": ["Code and name are needed."]})
        if Plan.objects.filter(code=v["code"]).exists():
            raise serializers.ValidationError({"code": ["A plan with this code exists."]})
        plan = Plan.objects.create(**v)
        _save_features(request, plan, feats)
        services._log("plan.created", request, entity_type="plan", entity_id=str(plan.pk))
        return Response(plan_json(plan), status=201)


class PlanDetailView(TenantAPIView):
    permission_classes = ADMIN

    @extend_schema(
        operation_id="admin_plan_update", request=PlanWriteSerializer, responses=OpenApiTypes.OBJECT
    )
    def patch(self, request, plan_id):
        plan = generics.get_object_or_404(Plan, pk=plan_id)
        data = PlanWriteSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        v.pop("code", None)  # codes never change: other data points at them
        feats = v.pop("features", None)
        if plan.is_default and v.get("is_public") is False:
            raise serializers.ValidationError(
                {"is_public": ["The default plan is always offered."]}
            )
        for k, value in v.items():
            setattr(plan, k, value)
        plan.save()
        _save_features(request, plan, feats)
        services._log(
            "plan.updated",
            request,
            entity_type="plan",
            entity_id=str(plan.pk),
            changes={k: str(val) for k, val in v.items()} | {"features": feats or []},
        )
        return Response(plan_json(Plan.objects.prefetch_related("features").get(pk=plan.pk)))


class AuditView(TenantAPIView):
    """Platform-level entries: logins, sign-ups and every Super Admin action."""

    permission_classes = ADMIN

    @extend_schema(
        operation_id="admin_audit",
        parameters=[OpenApiParameter("page", int)],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        page = max(1, int(request.query_params.get("page", "1") or 1))
        rows = services.platform_audit(50, (page - 1) * 50)
        emails = dict(
            User.objects.filter(
                pk__in={r["actor_user_id"] for r in rows if r["actor_user_id"]}
            ).values_list("pk", "email")
        )
        for r in rows:
            r["actor_email"] = emails.get(r["actor_user_id"])
            r["ip"] = str(r["ip"]) if r["ip"] else None
        return Response({"page": page, "results": rows})


# ---- household side --------------------------------------------------------------


class SupportAccessListView(HouseholdScopedMixin, generics.ListAPIView):
    """Requests from Family Finance support, and grants you gave (design C1)."""

    serializer_class = GrantSerializer
    queryset = SupportAccessGrant.objects.select_related("requested_by", "decided_by")
    pagination_class = None
    required_permissions = {"GET": "support_access.grant"}


class SupportAccessActionView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "support_access.grant"}
    action = ""

    @extend_schema(
        request=inline_serializer(
            "SupportDecision", {"hours": serializers.IntegerField(required=False)}
        ),
        responses=GrantSerializer,
    )
    def post(self, request, household_id, grant_id):
        grant = generics.get_object_or_404(
            SupportAccessGrant.objects.filter(household=request.household), pk=grant_id
        )
        hours = request.data.get("hours")
        if hours not in (None, ""):
            try:
                hours = int(hours)
            except (TypeError, ValueError):
                raise serializers.ValidationError({"hours": [f"1 to {MAX_HOURS}."]}) from None
        grant = services.decide(request, grant, self.action, hours or None)
        return Response(GrantSerializer(grant).data)


# ---- Upgrade requests (paid plans before a payment gateway) ----------------------


class UpgradeRequestAdminListView(TenantAPIView):
    permission_classes = ADMIN

    @extend_schema(
        operation_id="admin_upgrade_requests",
        parameters=[OpenApiParameter("status", str, enum=["PENDING", "ALL"])],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        wanted = "ALL" if request.query_params.get("status") == "ALL" else "PENDING"
        rows = services._rows("SELECT * FROM ffm_admin_upgrade_requests(%s)", [wanted])
        for r in rows:
            r["amount"] = str(r["amount"])
        return Response(rows)


class UpgradeRequestDecideView(TenantAPIView):
    permission_classes = ADMIN
    action = "approve"

    @extend_schema(
        request=inline_serializer(
            "DecideUpgrade",
            {
                "payment_reference": serializers.CharField(required=False, allow_blank=True),
                "note": serializers.CharField(required=False, allow_blank=True),
            },
        ),
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request, household_id, request_id):
        from apps.subscriptions import upgrades

        note = str(request.data.get("note", "")).strip()[:300]
        if self.action == "approve":
            ref = str(request.data.get("payment_reference", "")).strip()[:64]
            req = upgrades.approve(
                request=request,
                household_id=household_id,
                request_id=request_id,
                payment_reference=ref,
                note=note,
            )
        else:
            if not note:
                raise serializers.ValidationError({"note": ["Tell the family why."]})
            req = upgrades.decline(
                request=request, household_id=household_id, request_id=request_id, reason=note
            )
        return Response({"id": str(req.id), "status": req.status, "period_end": req.period_end})
