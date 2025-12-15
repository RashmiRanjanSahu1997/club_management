from django.core.mail import send_mail
from django.conf import settings

PERMISSION_LABELS = {
    "manage:app": "app settings",
    "manage:events": "events",
    "manage:access": "access control",
    "manage:members": "member administration",
    "manage:news": "news",
}

def send_admin_assignment_email(to_email, club_name, permissions):
    """
    Notify a user that they have been promoted to club admin with assigned permissions.
    """
    readable_perms = [PERMISSION_LABELS.get(p, p) for p in permissions]
    subject = f"You’ve been promoted to Club Admin of {club_name}"
    body = (
        f"Hello,\n\n"
        f"You have been assigned as a Club Admin for \"{club_name}\".\n"
        f"You have the permission to manage the following: {', '.join(readable_perms)}.\n\n"
        f"Best regards,\n"
        f"The BizApp Team"
    )

    send_mail(
        subject,
        body,
        settings.DEFAULT_FROM_EMAIL,
        [to_email],
        fail_silently=False,
    )