from django.db import models
from django.conf import settings
from django.utils import timezone
import uuid
from datetime import datetime, time

import pytz
NL_TZ = pytz.timezone("Europe/Amsterdam")

class NewsArticle(models.Model):
    class Audience(models.TextChoices):
        PUBLIC = "public", "Public"
        MEMBERS = "members", "Club Members Only"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    club = models.ForeignKey(
        "clubs.Club",  # Assuming you have a Club model
        on_delete=models.CASCADE,
        related_name="news_articles"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="news_posts"
    )
    title = models.CharField(max_length=255)
    content = models.TextField()  # rich text handled via frontend/editor
    title_dutch = models.CharField(max_length=255, blank=True, default="")
    content_dutch = models.TextField(blank=True, default="")
    banner_image = models.ImageField(upload_to="news/banners/", null=True, blank=True)
    tags = models.JSONField(default=list, blank=True)  # ["AI", "Event", "Finance"]
    audience = models.CharField(
        max_length=20, choices=Audience.choices, default=Audience.PUBLIC
    )
    views_count = models.PositiveIntegerField(default=0)
    
    # Scheduling fields
    publication_date = models.DateField(null=True, blank=True)
    publication_time = models.TimeField(null=True, blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    test_field = models.CharField(max_length=255, null=True, blank=True)
    notification = models.ManyToManyField("notifications.PushNotification", related_name='news_notifications')

    class Meta:
        ordering = ["-created_at"]

    @property
    def publication_datetime(self):
        """Return aware datetime in Europe/Amsterdam"""
        if self.publication_date:
            pub_time = self.publication_time or time.min
            dt = datetime.combine(self.publication_date, pub_time)

            # Always localize to Amsterdam
            dt = NL_TZ.localize(dt)
            return dt
        return self.created_at.astimezone(NL_TZ)

    @property
    def is_published(self):
        """Check Amsterdam time"""
        pub_dt = self.publication_datetime
        if pub_dt:
            now_nl = timezone.now().astimezone(NL_TZ)
            return pub_dt <= now_nl
        return False

    def __str__(self):
        return f"{self.title} ({self.audience})"
    
    @property
    def unique_visitors_count(self):
        # Count unique views by counting distinct users who have viewed the event
        return self.news_views.count()
    
class NewsView(models.Model):
    news = models.ForeignKey(NewsArticle, on_delete=models.CASCADE, related_name='news_views')
    user = models.ForeignKey("users.UserDetails", on_delete=models.CASCADE)  
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-viewed_at']
        unique_together = ['news', 'user']  

    def __str__(self):
        return f"{self.user.email} viewed {self.news.title} at {self.viewed_at}"