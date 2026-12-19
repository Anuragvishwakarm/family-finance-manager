from django.conf import settings

from .models import Invitation


def invitation_email(invitation: Invitation, token: str) -> tuple[str, str]:
    inviter = invitation.invited_by.full_name
    household = invitation.household.name
    link = f"{settings.FRONTEND_URL}/invite/{token}"
    subject = f"{inviter} invited you to {household} on Family Finance"
    body = (
        f'Hi,\n\n{inviter} has invited you to join the household "{household}" '
        f"on Family Finance as {invitation.role.name}.\n\n"
        f"To accept, open this link:\n\n{link}\n\n"
        f"The link works for {settings.INVITATION_TTL_DAYS} days. If you do not have an "
        f"account yet, sign up with this email address ({invitation.email}).\n"
    )
    return subject, body
