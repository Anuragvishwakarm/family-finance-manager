"""
Background jobs (run by the Celery worker). Sending email is slow and can fail,
so the API only queues the job and answers the user straight away.
"""

from celery import shared_task
from django.core.mail import send_mail

from .emails import password_reset_email, verification_email
from .models import User


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=5)
def send_verification_email(user_id: str) -> None:
    user = User.objects.filter(pk=user_id, is_email_verified=False).first()
    if user is None:
        return
    subject, body = verification_email(user)
    send_mail(subject, body, None, [user.email])


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=5)
def send_password_reset_email(user_id: str) -> None:
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        return
    subject, body = password_reset_email(user)
    send_mail(subject, body, None, [user.email])
