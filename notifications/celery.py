from celery import shared_task
from django.utils import timezone
from users.models import UserDetails
from .models import PushNotification, NL_TZ

# @shared_task
def send_scheduled_notifications():
    now_nl = timezone.now().astimezone(NL_TZ)  # current Amsterdam time

    notifications = PushNotification.objects.filter(
        is_sent=False,
        publication_date=now_nl.date(),
        publication_time__lte=now_nl.time()
    )

    for notification in notifications:
        users = UserDetails.objects.filter(
            profile__push_notification_settings__contains=[notification.notification_type]
        )

        for user in users:
            # 🚀 Replace with FCM/OneSignal/etc.
            print(f"Sending '{notification.title}' to {user.email} at {now_nl}")

        notification.is_sent = True
        notification.save()
