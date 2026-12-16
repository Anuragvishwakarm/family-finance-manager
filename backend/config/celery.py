"""
Celery = the background worker. Slow jobs (sending emails, building exports,
bill reminders) are put on a Redis queue and run here, so the website stays fast.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("ffm")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
