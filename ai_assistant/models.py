import uuid
from django.db import models
from django.conf import settings
 
# models.py
class ProfileSummary(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    ]
 
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="companies")

    # Common fields
    name = models.CharField(max_length=255, blank=True, null=True)
    job_title = models.CharField(max_length=255, blank=True, null=True)
    skills = models.TextField(blank=True, null=True)  # CSV or JSON list
   
    # Option 1 fields
    
    url = models.URLField(blank=True, null=True)
    raw_text = models.TextField(blank=True, null=True)
    linkedin_raw_text =models.TextField(blank=True, null=True)
    company = models.CharField(max_length=255, blank=True, null=True)

    # New fields for company information
    address = models.JSONField(blank=True, null=True)  # Store multiple addresses as JSON
    logo_url = models.URLField(blank=True, null=True)
    logo_file = models.ImageField(upload_to="logos/", blank=True, null=True)
    
    # social_media_links = models.JSONField(blank=True, null=True)  # Store social links as JSON
    
    # Additional company details
    facebook_url = models.URLField(blank=True, null=True)
    instagram_url = models.URLField(blank=True, null=True)
    linkedin_url = models.URLField(blank=True, null=True)
    twitter_url = models.URLField(blank=True, null=True)
    tiktok_url = models.URLField(blank=True, null=True)
   
    email = models.EmailField(blank=True, null=True)

    # for output we directly use job_description field from users.UserProfile model
 
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    error_message = models.TextField(blank=True, null=True)
   
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
 
    def __str__(self):
        return f"{self.name} - {self.job_title} ({self.status})"