from celery import shared_task


@shared_task
def run_daily() -> dict:
    """Celery Beat calls this every night at 00:30 IST (see CELERY_BEAT_SCHEDULE)."""
    from .jobs import run_all

    return run_all()
