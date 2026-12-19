"""Building export files, in the request or in the background (design W13)."""

from datetime import timedelta
from types import SimpleNamespace

from django.core import signing
from django.utils import timezone

from apps.audit import services as audit
from apps.households.errors import BusinessRuleError

from . import builders, exporters
from .models import ExportJob

LARGE = 5000  # rows; bigger exports are made by the worker
KEEP_DAYS = 7
LINK_SECONDS = 15 * 60
SALT = "ffm.export-download"


def context(household, user, membership):
    """What a builder needs: the same three things a request carries."""
    return SimpleNamespace(household=household, user=user, membership=membership)


def missing_permission(membership, key: str) -> bool:
    spec = builders.REGISTRY[key]
    return not all(membership.has_perm(p) for p in spec.permissions)


def _slug(text: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in text.lower()).strip("-")


def render(job: ExportJob, ctx) -> None:
    """Build the report and its file, store it on the job."""
    p = job.params
    from datetime import date

    report = builders.build(
        ctx,
        job.report_type,
        date.fromisoformat(p["from"]),
        date.fromisoformat(p["to"]),
        p.get("options", {}),
    )
    make, content_type, ext = exporters.FORMATS[job.format]
    data = make(report, exporters.meta_for(ctx.household, ctx.user))
    job.content = data
    job.size = len(data)
    job.row_count = report.row_count
    job.content_type = content_type
    job.file_name = f"{_slug(report.title)}-{p['from']}-to-{p['to']}.{ext}"
    job.status = ExportJob.Status.DONE
    job.finished_at = timezone.now()
    job.expires_at = job.finished_at + timedelta(days=KEEP_DAYS)
    job.save()


def create(*, request, key: str, fmt: str, params: dict) -> ExportJob:
    from datetime import date

    from apps.subscriptions import entitlements

    entitlements.check(request.household, "exports.monthly")

    ctx = context(request.household, request.user, request.membership)
    report = builders.build(
        ctx,
        key,
        date.fromisoformat(params["from"]),
        date.fromisoformat(params["to"]),
        params.get("options", {}),
    )
    job = ExportJob.objects.create(
        household=request.household,
        created_by=request.user,
        report_type=key,
        title=report.title,
        format=fmt,
        params=params,
        row_count=report.row_count,
    )
    audit.record(
        "report.exported",
        request=request,
        entity=job,
        changes={"report": report.title, "format": fmt, "from": params["from"], "to": params["to"]},
    )
    if report.row_count > LARGE:
        from django.db import transaction

        from .tasks import run_export

        hid, uid = str(request.household.id), str(request.user.pk)
        transaction.on_commit(lambda: run_export.delay(str(job.id), hid, uid))
        return job
    render(job, ctx)
    return job


def expire_old(household) -> None:
    ExportJob.objects.filter(
        household=household, status=ExportJob.Status.DONE, expires_at__lt=timezone.now()
    ).update(status=ExportJob.Status.EXPIRED, content=None)


def download_token(job: ExportJob) -> str:
    return signing.dumps(
        {"j": str(job.id), "h": str(job.household_id), "u": str(job.created_by_id)}, salt=SALT
    )


def read_token(token: str) -> dict:
    try:
        return signing.loads(token, salt=SALT, max_age=LINK_SECONDS)
    except signing.SignatureExpired:
        raise BusinessRuleError(
            "This download link has expired. Open Reports and download again.", "link_expired"
        ) from None
    except signing.BadSignature:
        raise BusinessRuleError("This download link is not valid.", "bad_link") from None
