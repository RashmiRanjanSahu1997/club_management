import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.contrib.postgres.fields import ArrayField
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from datetime import timedelta
from django.utils import timezone
from django.core.exceptions import ValidationError

USER_TYPE=(
    ('user','User'),
    ('club_admin','Club_Admin'),
    ('super_admin','Super_Admin')
)
PERMISSIONS=()

PROFILE_VISIBILITY_CHOICES = (
    ('all', 'All Members'),

    ('nobody',"Nobody"),
    ('shared_club', 'Members from Shared Clubs'),
)

PUSH_NOTIFICATION_CHOICES = (
    ("event_reminder", "Event Reminder"),
    ("news", "News"),
    ("new_member", "New Member Joined"),
    ("general","general")
)
class UserManager(BaseUserManager):
    def create_user(self, email, full_name, password=None, **extra_fields):
        """
        Create and return a regular user with email and password.
        """
        if not email:
            raise ValueError("The Email field is required")
        if not full_name:
            raise ValueError("The Full Name field is required")
        if not password:
            raise ValueError("The Password field is required")

        email = self.normalize_email(email).lower()
        extra_fields.pop('username', None)
        user = self.model(email=email, full_name=full_name, **extra_fields)
        user.set_password(password)  # Hash the password before saving
        user.save(using=self._db)
        return user

    def create_superuser(self, email, full_name, password=None, **extra_fields):
        """
        Create and return a superuser with email and password.
        """
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("user_type", "super_admin")

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(email, full_name, password, **extra_fields)

class DateTimeMixin(models.Model):
    id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        primary_key=True,
        auto_created=True,
        editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        abstract = True

class UserDetails(AbstractUser, DateTimeMixin):
    username=None
    full_name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=255, null=True, blank=True)
    user_type = models.CharField(
        max_length=255, choices=USER_TYPE, default='user'
    )
    is_profile_complete = models.BooleanField(
        default=False, verbose_name=_("Is profile complete")
    )
    # social login identifiers
    google_sub = models.CharField(max_length=255, null=True, blank=True, unique=True)
    facebook_id = models.CharField(max_length=255, null=True, blank=True, unique=True)
    apple_sub = models.CharField(max_length=255, null=True, blank=True, unique=True)

    language = models.CharField(max_length=2, choices=[('en', 'English'), ('nl', 'Dutch')], default='en')
    fcm_token = models.TextField(null=True, blank=True)
    fcm_type= models.TextField(null=True, blank=True)
    new_notification = models.BooleanField(
        default=False, verbose_name=_("Is New Notification")
    )
    
    objects = UserManager()
    EMAIL_FIELD = "email"
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ['full_name']

    def __str__(self):
        return f"{self.full_name}"
    
    def get_full_name(self):
        return self.full_name
    
    class Meta:
        verbose_name = "User Detail"         
        verbose_name_plural = "User Details" 

def default_push_notification_settings():
    return {
        "event_reminder": True,
        "new_events": True,
        "new_member_joined": True,
        "news": True
    }

class UserProfile(DateTimeMixin):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    profile_picture = models.ImageField(upload_to='profiles/', null=True, blank=True)
    job_title = models.CharField(max_length=255, blank=True, null=True)
    title = models.CharField(max_length=255, blank=True, null=True)
    job_description = models.TextField(blank=True, null=True)
    short_bio = models.TextField(blank=True, null=True)
    linkedin_profile_url = models.CharField(max_length=255, blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, null=True)  
    main_rule=models.TextField(blank=True, null=True)
    contact_number = models.CharField(max_length=20, blank=True, null=True, default="")
    social_media_URL = models.URLField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Link to user's social media profile"
    )
    company_website_URL = models.URLField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Link to user's company or portfolio website"
    )
    profile_visibility = models.CharField(
        max_length=20,
        choices=PROFILE_VISIBILITY_CHOICES,
        default='all'
    )
    skills = models.JSONField(default=list, blank=True)  
    interests = models.JSONField(default=list, blank=True) 
    push_notification_settings = models.JSONField(
        default=default_push_notification_settings, blank=True,null=True,
        help_text="List of enabled notifications (event_reminder, new_member)"
    )
    ai_matching_enabled = models.CharField(
        max_length=20,
        choices=PROFILE_VISIBILITY_CHOICES,
        default='all'
    )

    def __str__(self):
        return f"{self.user.full_name}'s Profile"
    
    class Meta:
        verbose_name = "User Profile"         
        verbose_name_plural = "User Profiles" 

# RBAC
# --- RBAC MODELS 
class Role(models.Model):
    code = models.CharField(max_length=40, unique=True)       # "user", "club_admin", "super_admin"
    name = models.CharField(max_length=80)

    def __str__(self): return self.name


class Permission(models.Model):
    code = models.CharField(max_length=80, unique=True)       # e.g., "manage:club", "manage:clubs"
    description = models.TextField(blank=True)

    def __str__(self): return self.code


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("role", "permission")

    def __str__(self): return f"{self.role.code} -> {self.permission.code}"


class UserRole(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    # NULL = global role (e.g., super_admin). Non-null = scoped to one club.
    club = models.ForeignKey("clubs.Club", null=True, blank=True, on_delete=models.CASCADE, related_name="user_roles")
    scope = models.CharField(max_length=20, default="unknown")
    class Meta:
        unique_together = ("user", "role", "club")
    
    def clean(self):
        if self.role.code == "club_admin" and self.club is None:
            raise ValidationError("Club admin must always be linked to a club.")

    def save(self, *args, **kwargs):
        # Auto-set scope based on role and club before saving
        self.full_clean() # ensure clean() runs
        if self.role.code == "super_admin":
            self.scope = "global"
        elif self.role.code == "club_admin":
            self.scope = "club"
        elif self.role.code == "user":
            self.scope = "user"
        else:
            self.scope = "unknown"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.email} as {self.role.code} @ {self.club_id or 'GLOBAL'}"
    
class UserRolePermission(models.Model):
    user_role = models.ForeignKey(
        "UserRole", on_delete=models.CASCADE, related_name="custom_permissions"
    )
    permission = models.ForeignKey(
        "Permission", on_delete=models.CASCADE, related_name="user_role_permissions"
    )

    class Meta:
        unique_together = ("user_role", "permission")

    def __str__(self):
        return f"{self.user_role.user.email} - {self.permission.code} ({self.user_role.club})"

class MenuItem(models.Model):
    code = models.CharField(max_length=60, unique=True)
    label = models.CharField(max_length=60)
    icon = models.CharField(max_length=40, blank=True)
    route = models.CharField(max_length=120)
    required_permission = models.CharField(max_length=80, blank=True)  # empty => any authenticated user
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "code"]

    def __str__(self):
        return f"{self.label} ({self.code})"
    

class PasswordResetOTP(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="password_reset_otps")
    code = models.CharField(max_length=6)  # e.g., "123456"
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveIntegerField(default=0)  # optional; for basic brute-force protection

    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at
    
class Translation(models.Model):
    key = models.CharField(max_length=200)
    lang = models.CharField(max_length=10, default="en")  # en, nl, fr etc.
    value = models.TextField()

    class Meta:
        unique_together = ("key", "lang")

    def __str__(self):
        return f"{self.key} [{self.lang}]"
#=======================================================
class DashboardTranslation(models.Model):
    PLATFORM_CHOICES = [
        ('dashboard', 'Dashboard'), 
        ('app', 'App'),
         # Default platform
        # You can add more platforms here if needed
    ]
    
    TYPE_CHOICES = [
        ('button', 'Button'),
        ('message', 'Message'),
        ('text', 'Text'),
        ('input', 'Input'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actual_word = models.CharField(max_length=200)  # The original word/phrase
    changeable_word = models.CharField(max_length=200)  # The word/phrase that can be changed by the superadmin
    platform = models.CharField(max_length=100, choices=PLATFORM_CHOICES, default='dashboard')  # Default is Dashboard
    field_type = models.CharField(max_length=100, choices=TYPE_CHOICES,default='text')  # Type of field (Button, Message, etc.)

    def __str__(self):
        return f"Actual: {self.actual_word} - Changeable: {self.changeable_word} - Type: {self.field_type} - Platform: {self.platform}"

#=======================================================
class TranslationFile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.FileField(upload_to="translations/")
    uploaded_at = models.DateTimeField(auto_now=True)  # auto-update timestamp
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_translation_files"
    )

    def __str__(self):
        return f"Translation File - {self.file.name}"
    
    
    
class Translatefields(models.Model):
    
    PLATFORM_CHOICES = [
        ('dashboard', 'Dashboard'),
        ('app', 'App'),
    ]

    FIELD_TYPE_CHOICES = [
        ('text', 'Text field'),
        ('button', 'Button'),
        ('input', 'Input field'),
        ('message', 'Message'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    field=models.CharField(max_length=200,blank=True, null=True)
    nl_label=models.CharField(max_length=200,blank=True, null=True)
    en_label=models.CharField(max_length=200,blank=True, null=True)
    de_label=models.CharField(max_length=200,blank=True, null=True)
    platform = models.CharField(max_length=200, choices=PLATFORM_CHOICES, blank=True, null=True)
    field_type = models.CharField(max_length=200, choices=FIELD_TYPE_CHOICES, blank=True, null=True)
    

    def __str__(self):
        return f"{self.field} - {self.platform}"
