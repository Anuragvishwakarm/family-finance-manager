"""Large exports run in the worker and notify the person when ready (W13)."""

from celery import shared_task

from apps.core.tenancy import household_context


@shared_task
def run_export(job_id: str, household_id: str, user_id: str) -> None:
    from apps.households.models import HouseholdMember
    from apps.notifications.models import Notification

    from . import services
    from .models import ExportJob

    with household_context(household_id, user_id=user_id):
        job = ExportJob.objects.select_related("household", "created_by").get(pk=job_id)
        member = HouseholdMember.objects.select_related("role").get(
            household_id=household_id, user_id=user_id, status=HouseholdMember.Status.ACTIVE
        )
        job.status = ExportJob.Status.RUNNING
        job.save(update_fields=["status", "updated_at"])
        try:
            services.render(job, services.context(job.household, job.created_by, member))
            title = f"Your {job.title} ({job.get_format_display()}) is ready"
        except Exception as exc:  # noqa: BLE001 - shown to the person, job marked failed
            job.status = ExportJob.Status.FAILED
            job.error = str(exc)[:300]
            job.save(update_fields=["status", "error", "updated_at"])
            title = f"Your {job.title} export could not be made"
        Notification.objects.get_or_create(
            household_id=household_id,
            user_id=user_id,
            dedupe_key=f"export:{job.id}",
            defaults={"type": "export.ready", "title": title, "link": "/reports?exports=1"},
        )
