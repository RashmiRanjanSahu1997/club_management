import uuid
from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
# from events.models import Event, EventRegistration, EventDateException

User = get_user_model()

class Club(models.Model):
    VISIBILITY_CHOICES = [
        ('public', 'Public'),
        ('private', 'Private'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, unique=True)
    logo = models.ImageField(upload_to='club_logos/', blank=True, null=True)
    banner_image = models.ImageField(upload_to='club_banners/', blank=True, null=True)
    description = models.TextField(blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    visibility = models.CharField(max_length=10, choices=VISIBILITY_CHOICES, default='public')
    tags = models.JSONField(blank=True, null=True)  # e.g. ["industry:tech", "region:APAC"]
    is_active = models.BooleanField(default=True)
    news_visibility = models.BooleanField(default=True)
    event_visibility = models.BooleanField(default=True)
    member_visibility = models.BooleanField(default=True)
    primary_color = models.CharField(max_length=20, blank=True, null=True)
    secondary_color = models.CharField(max_length=20, blank=True, null=True)
    tint_color = models.CharField(max_length=20, blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, null=True)
    website = models.URLField(blank=True, null=True)
    facebook = models.URLField(blank=True, null=True)
    instagram = models.URLField(blank=True, null=True)
    tiktok = models.URLField(blank=True, null=True)
    linkedin = models.URLField(blank=True, null=True)
    background_color = models.CharField(max_length=255, blank=True, null=True)
    header_image = models.ImageField(upload_to='club_headers/', blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    api_key = models.CharField(
        max_length=128,
        blank=True,
        null=True,
        unique=True,
        help_text="One-time/stable API key for club-specific API access (store securely)."
    )
    api_key_is_active = models.BooleanField(default=True)
    api_key_created_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class ClubAdminProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='club_admin_profile')
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='admins')
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.email} - Admin of {self.club.name}"


class Member(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('blocked', 'Blocked'),
        ('removed', 'Removed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='club_memberships')
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='members')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    join_date = models.DateTimeField(default=timezone.now)
    last_active = models.DateTimeField(blank=True, null=True)  # Track engagement/activity

    def __str__(self):
        return f"{self.user.email} in {self.club.name} ({self.status})"


class NotificationTemplate(models.Model):
    TEMPLATE_TYPE_CHOICES = [
        ('event', 'New Event'),
        ('news', 'Breaking News'),
        ('announcement', 'Announcement'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='notification_templates')
    name = models.CharField(max_length=255)
    template_type = models.CharField(max_length=20, choices=TEMPLATE_TYPE_CHOICES)
    content = models.TextField()  # Template text with placeholders

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} ({self.club.name})"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='notifications')
    template = models.ForeignKey(NotificationTemplate, on_delete=models.SET_NULL, null=True, blank=True)
    sent_to_all = models.BooleanField(default=False)
    sent_to_event = models.ForeignKey("events.Event", null=True, blank=True, on_delete=models.SET_NULL, related_name='notifications')
    sent_to_members = models.ManyToManyField(Member, blank=True, related_name='notifications')
    content = models.TextField()
    sent_at = models.DateTimeField(null=True, blank=True)
    delivery_metrics = models.JSONField(blank=True, null=True)  # e.g., delivery status, interactions

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Notification ({self.club.name}) sent at {self.sent_at}"



class AppManagement(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Images
    login_screen_header = models.ImageField(upload_to="login_headers/", blank=True, null=True)
    dashboard_header = models.ImageField(upload_to="dashboard_headers/", blank=True, null=True)
    splash_screen = models.ImageField(upload_to="splash_screens/", blank=True, null=True)

    # Gradient options
    gradient_enabled = models.BooleanField(default=False)
    gradient_color = models.CharField(max_length=20, blank=True, null=True)  # hex code like #2B60EB

    # Optional stats (views/downloads etc.
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # def __str__(self):
    #     return f"App settings for {self.club.name}"

class UserClubNotificationStatus(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    club = models.ForeignKey(Club, on_delete=models.CASCADE)
    has_unread = models.BooleanField(default=False)

    class Meta:
        unique_together = ("user", "club")