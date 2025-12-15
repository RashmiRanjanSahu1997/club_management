import uuid
from datetime import datetime
import pytz
from django.db import models
from django.conf import settings
from clubs.models import Club


NL_TZ = pytz.timezone("Europe/Amsterdam")

NOTIFICATION_TYPES = (
    ("event_reminder", "Event Reminder"),
    ("new_event", "New Event Created"),
    ("news", "News"),
    ("new_member", "New Member Joined"),
    ("general","general"),
)

class PushNotification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    title_dutch = models.CharField(max_length=255)
    description = models.TextField()
    description_dutch = models.TextField()
    publication_date = models.DateField()
    publication_time = models.TimeField()
    notification_type = models.CharField(max_length=50, choices=NOTIFICATION_TYPES)
    club = models.ForeignKey(
        "clubs.Club",
        on_delete=models.CASCADE,
        related_name="club_notifications",
        null=True, blank=True  
    )
    users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="user_notifications",
        blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_notifications"
    )
    is_sent = models.BooleanField(default=False)

    class Meta:
        ordering = ["publication_date", "publication_time"]

    def __str__(self):
        return f"{self.title} ({self.notification_type}) - {self.publication_date} {self.publication_time}"

    @property
    def publication_datetime(self):
        """Return NL timezone-aware datetime for sending."""
        naive_dt = datetime.combine(self.publication_date, self.publication_time)
        return NL_TZ.localize(naive_dt)

    def save(self, *args, **kwargs):
        """
        Ensure publication_date & publication_time are saved in Europe/Amsterdam timezone
        even if input comes in as naive or from another region.
        """
        if self.publication_date and self.publication_time:
            naive_dt = datetime.combine(self.publication_date, self.publication_time)

            # First localize to NL
            localized_dt = NL_TZ.localize(naive_dt)

            # Normalize in case DST is active
            normalized_dt = NL_TZ.normalize(localized_dt)

            # Update fields back to NL timezone values
            self.publication_date = normalized_dt.date()
            self.publication_time = normalized_dt.time()

        super().save(*args, **kwargs)
