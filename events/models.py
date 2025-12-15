import uuid
from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import datetime, time
import pytz
from django.utils import timezone

NL_TZ = pytz.timezone("Europe/Amsterdam")
# from clubs.models import Club, Member

User = get_user_model()

import uuid
import pytz
import logging
from datetime import datetime, time
from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone

logger = logging.getLogger(__name__)
User = get_user_model()

NL_TZ = pytz.timezone("Europe/Amsterdam")

class Event(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    club = models.ForeignKey("clubs.Club", on_delete=models.CASCADE, related_name='events')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    title_dutch = models.CharField(max_length=255, blank=True)
    description_dutch = models.TextField(blank=True)
    event_date = models.DateField(null=True, blank=True)
    event_start_time = models.TimeField(null=True, blank=True)   
    event_end_time = models.TimeField(null=True, blank=True)   
    location = models.CharField(max_length=255, blank=True) 
    banner_image = models.ImageField(upload_to='event_banners/', blank=True, null=True)
    max_attendees = models.PositiveIntegerField(null=True, blank=True) 

    reminder_sent = models.BooleanField(default=False) # Track if 2-hour reminder was sent

    publication_date = models.DateField(null=True, blank=True)
    publication_time = models.TimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notification = models.ManyToManyField("notifications.PushNotification", related_name='event_notifications')
    views_count = models.PositiveIntegerField(default=0)
    @property
    def total_registrations(self):
        return self.registrations.count()

    @property
    def publish_at(self):
        """
        Returns combined datetime (publication_date + publication_time)
        localized to Netherlands timezone.
        """
        try:
            if self.publication_date:
                pub_time = self.publication_time or time.min
                dt = datetime.combine(self.publication_date, pub_time)
                if timezone.is_naive(dt):
                    dt = NL_TZ.localize(dt)
                else:
                    dt = dt.astimezone(NL_TZ)

                logger.debug(f"[publish_at] Event {self.id} => {dt.isoformat()}")
                return dt
            return None
        except Exception as e:
            logger.error(f"[publish_at] Error for event {self.id}: {str(e)}")
            return None

    @property
    def is_published(self):
        """Return True only if event is allowed to be visible now"""
        try:
            pub_dt = self.publish_at
            now_nl = timezone.now().astimezone(NL_TZ)
            result = pub_dt and (pub_dt <= now_nl)
            logger.debug(
                f"[is_published] Event {self.id} => pub_at={pub_dt}, now={now_nl}, result={result}"
            )
            return result
        except Exception as e:
            logger.error(f"[is_published] Error for event {self.id}: {str(e)}")
            return False
    @property
    def unique_visitors_count(self):
        # Count unique views by counting distinct users who have viewed the event
        return self.event_views.count()


class EventRegistration(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='registrations')
    member = models.ForeignKey("clubs.Member", on_delete=models.CASCADE, related_name='event_registrations')
    attendees_count = models.PositiveIntegerField(default=1)
    registered_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='registered')  # could be extended (e.g., cancelled)

    def __str__(self):
        return f"{self.member.user.email} registration for {self.event.title}"
    
class EventDateException(models.Model):
    """
    Dates or date ranges to consider for scheduling conflicts when creating events.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    club = models.ForeignKey("clubs.Club", on_delete=models.CASCADE, related_name='date_exceptions')
    start_date = models.DateField()
    end_date = models.DateField()
    description = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Exception: {self.start_date} to {self.end_date} ({self.club.name})"
class EventView(models.Model):
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name='event_views')
    user = models.ForeignKey("users.UserDetails", on_delete=models.CASCADE)  
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-viewed_at']
        unique_together = ['event', 'user']  

    def __str__(self):
        return f"{self.user.email} viewed {self.event.title} at {self.viewed_at}"
