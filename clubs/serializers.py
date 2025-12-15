from rest_framework import serializers
from .models import Club, UserClubNotificationStatus
from django.contrib.auth import get_user_model
from django.db.transaction import on_commit
from notifications.utils import send_admin_assignment_email
from django.db import transaction
from users.services import assign_club_admin_by_email
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import Member
from django.contrib.auth import get_user_model
from users.serializers import UserListSerializer
from users.services import assign_club_admin_by_email
from .models import AppManagement
from users.models import UserRole, UserRolePermission
from ai_assistant.models import ProfileSummary
from urllib.parse import urlparse, urlunparse
import re

User = get_user_model()

class ClubSerializer(serializers.ModelSerializer):
    total_members = serializers.SerializerMethodField()
    total_events = serializers.SerializerMethodField()
    member_status = serializers.SerializerMethodField()
    
    class Meta:
        model = Club
        fields = [
            "id", "name",  "logo", "banner_image", "description",  
            "contact_email", "contact_phone", "visibility", "tags",
            "created_at", "updated_at", "is_active", "news_visibility", "event_visibility", "member_visibility",
            "primary_color", "secondary_color", "tint_color", "header_image","member_status",
            "address", "website", "facebook", "instagram", "tiktok", "linkedin","total_members","total_events", "background_color"
        ]
        read_only_fields = ["id", "created_at", "updated_at", "is_active"]

    def get_total_members(self, obj):
        return obj.members.filter(status="approved").count()
    
    def get_total_events(self, obj):
        return obj.events.count()
    
    def get_member_status(self, obj):
        request = self.context.get("request")
        if request and request.user and request.user.is_authenticated:
            member = obj.members.filter(user=request.user).first()
            if member:
                return member.status
        return "not_joined"
    
class ClubListSerializer(serializers.ModelSerializer):
    total_members = serializers.SerializerMethodField()
    total_events = serializers.SerializerMethodField()
    member_status = serializers.SerializerMethodField()
    views_count = serializers.SerializerMethodField()
    

    class Meta:
        model = Club
        fields = [
            "id", "name", "logo", "banner_image", "description",
            "contact_email", "contact_phone", "visibility", "tags",
            "created_at", "updated_at", "is_active", "news_visibility", "event_visibility", "member_visibility",
            "primary_color", "secondary_color", "tint_color", "header_image", "member_status",
            "address", "website", "facebook", "instagram", "tiktok", "linkedin",
            "total_members", "total_events", "background_color","views_count","api_key",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "is_active"]

    def validate_name(self, value):
        # Check uniqueness excluding current instance (for updates)
        if self.instance:
            if Club.objects.filter(name=value).exclude(id=self.instance.id).exists():
                raise serializers.ValidationError("A club with this name already exists.")
        else:
            # For create operations
            if Club.objects.filter(name=value).exists():
                raise serializers.ValidationError("A club with this name already exists.")
        return value

    def get_total_members(self, obj):
        return obj.members.filter(status="approved").count()
    
    def get_views_count(self, obj):
        return obj.members.count()

    def get_total_events(self, obj):
        return obj.events.count()

    def get_member_status(self, obj):
        request = self.context.get("request")
        if request and request.user and request.user.is_authenticated:
            member = obj.members.filter(user=request.user).first()
            if member:
                return member.status
        return "not_joined"

    def _force_https(self, url: str) -> str:
        if not url:
            return None
        parts = list(urlparse(url))
        parts[0] = "https"
        return urlunparse(parts)

    def to_representation(self, instance):
        """
        Force https for image fields and handle language-specific name display
        """
        request = self.context.get("request")
        rep = super().to_representation(instance)

        # Force HTTPS for image fields
        for field in ["logo", "banner_image", "header_image"]:
            if rep.get(field):
                url = rep[field]
                if request and not url.startswith("http"):
                    url = request.build_absolute_uri(url)
                rep[field] = self._force_https(url)

        return rep


class ClubAdminInputSerializer(serializers.Serializer):
    email = serializers.EmailField()
    permissions = serializers.ListField(
        child=serializers.CharField(), allow_empty=False, min_length=1,
        error_messages={
            "empty": "At least one permission must be given.",
            "min_length": "At least one permission must be given."
        }
    )

class ClubWithAdminsCreateSerializer(serializers.ModelSerializer):
    admins = ClubAdminInputSerializer(many=True)
    
    def validate_name(self, value):
        if Club.objects.filter(name=value).exists():
            raise serializers.ValidationError("A club with this name already exists.")
        return value
    
    def validate_admins(self, value):
        if not value or len(value) == 0:
            raise serializers.ValidationError("A club must have at least one admin.")
        
        for admin_data in value:
            email = admin_data.get("email")
            if not email:
                continue

            user = User.objects.filter(email=email).first()
            is_super_role = False
            if user:
                is_super_role = UserRole.objects.filter(user=user, role__code="super_admin").exists()

            if is_super_role:
                raise serializers.ValidationError(
                    f"Een Super Admin kan niet worden aangesteld als Club Admin."
                )

        return value
    
    class Meta:
        model = Club
        fields = ["name", "description", "contact_email", "admins"]

    def create(self, validated_data):
        admins_data = validated_data.pop("admins", [])

        with transaction.atomic():
            # Create the club
            club = Club.objects.create(**validated_data)

            # Assign admins
            for admin_data in admins_data:
                try:
                    assign_club_admin_by_email(
                        email=admin_data["email"],
                        club=club,
                        permission_codes=admin_data.get("permissions", []),
                    )
                except DjangoValidationError as e:
                    raise serializers.ValidationError(e.message_dict or e.messages)

            # Queue email notifications
            on_commit(lambda: [
                send_admin_assignment_email(
                    admin_data["email"],
                    club.name,
                    admin_data["permissions"]
                )
                for admin_data in admins_data
            ])

        return club
    

class MemberSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    job_title = serializers.CharField(source="user.team", read_only=True)  # or custom field
    email = serializers.EmailField(source="user.email", read_only=True)
    profile_picture = serializers.SerializerMethodField()
    # job_title = serializers.CharField(source="user.profile.job_title", read_only=True)
    address = serializers.CharField(source="user.profile.address", read_only=True)
    company = serializers.SerializerMethodField()
    class Meta:
        model = Member
        fields = [
            "id", "user", "club", "full_name", "email",
            "job_title", "status", "join_date", "last_active","address","company","profile_picture",
        ]
        read_only_fields = ["id", "join_date", "last_active"]

    def get_company(self, obj):
        summary = ProfileSummary.objects.filter(user=obj.user).first()
        return summary.company if summary else None
    
    def get_profile_picture(self, obj):
        request = self.context.get("request")
        profile = getattr(obj.user, "profile", None)  # ✅ safe access
        if profile and profile.profile_picture:
            url = profile.profile_picture.url
            if request:
                return request.build_absolute_uri(url).replace("http://", "https://")
            return url
        return None
class ClubWithAdminsEditSerializer(serializers.ModelSerializer):
    admins = ClubAdminInputSerializer(many=True)

    class Meta:
        model = Club
        fields = ["name", "admins"] 

    def validate_name(self, value):
        # Check uniqueness excluding current instance
        if Club.objects.filter(name=value).exclude(id=self.instance.id).exists():
            raise serializers.ValidationError("A club with this name already exists.")
        return value

    def update(self, instance, validated_data):
        admins_data = validated_data.pop("admins", [])

        # Update club fields
        instance.name = validated_data.get("name", instance.name)
        instance.save()

        # Sync admins
        existing_admins = {ur.user.email: ur for ur in instance.user_roles.filter(role__code="club_admin")}
        incoming_emails = [admin["email"] for admin in admins_data]

        # Remove admins not in incoming list
        for email, ur in existing_admins.items():
            if email not in incoming_emails:
                ur.delete()

        # Add or update incoming admins
        for admin_data in admins_data:
            email = admin_data["email"]
            permissions = admin_data.get("permissions", [])

            assign_club_admin_by_email(
                email=email,
                club=instance,
                permission_codes=permissions,
            )

        return instance
    
# Add this to your serializers.py

class ClubDetailWithUserMembershipSerializer(serializers.ModelSerializer):
    """
    Serializer for club details with authenticated user's membership information
    """
    user_membership = serializers.SerializerMethodField()
    
    class Meta:
        model = Club
        fields = [
            "id", "name", "logo", "banner_image", "description",
            "contact_email", "contact_phone", "visibility", "tags",
            "created_at", "updated_at", "is_active", "news_visibility", 
            "event_visibility", "member_visibility", "primary_color", 
            "secondary_color", "tint_color", "address", "website", "header_image",
            "facebook", "instagram", "tiktok", "linkedin", "user_membership", "background_color"
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
    
    def get_user_membership(self, obj):
        """
        Get the membership details of the authenticated user for this club
        """
        request = self.context.get('request')
        if request and hasattr(request, 'user') and request.user.is_authenticated:
            try:
                membership = Member.objects.get(user=request.user, club=obj)
                return {
                    "member_id": str(membership.id),
                    "status": membership.status,
                    "join_date": membership.join_date,
                    "last_active": membership.last_active
                }
            except Member.DoesNotExist:
                return None
        return None
    
class MemberWithClubSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    club_id = serializers.UUIDField(source="club.id", read_only=True)
    club_name = serializers.CharField(source="club.name", read_only=True)
    club_logo = serializers.SerializerMethodField()
    job_title = serializers.CharField(source="user.profile.job_title", read_only=True)
    contact_number = serializers.CharField(source="user.profile.contact_number", read_only=True)
    profile_picture = serializers.SerializerMethodField()

    class Meta:
        model = Member
        fields = [
            "id", "full_name", "email", "status", "join_date",
            "club_id", "club_name", "club_logo","profile_picture","job_title","contact_number"
        ]
    def get_profile_picture(self, obj):
        """Return absolute https URL for profile picture"""
        request = self.context.get("request")
        profile = getattr(obj.user, "profile", None)
        if profile and profile.profile_picture:
            url = profile.profile_picture.url
            if request:
                return request.build_absolute_uri(url).replace("http://", "https://")
            return url
        return None
    
    def get_club_logo(self, obj):
        """Return absolute https URL for club logo"""
        request = self.context.get("request")
        if obj.club and obj.club.logo:
            url = obj.club.logo.url
            if request:
                return request.build_absolute_uri(url).replace("http://", "https://")
            return url
        return None
class MemberDetailSerializer(serializers.ModelSerializer):
    # Pull user details
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    user_type = serializers.CharField(source="user.user_type", read_only=True)

    # Pull user profile details
    profile_picture = serializers.SerializerMethodField()
    job_title = serializers.CharField(source="user.profile.job_title", read_only=True)
    job_description = serializers.CharField(source="user.profile.job_description", read_only=True)
    address = serializers.CharField(source="user.profile.address", read_only=True)
    company_website_URL = serializers.URLField(source="user.profile.company_website_URL", read_only=True)
    company = serializers.SerializerMethodField()
    club_name = serializers.CharField(source="club.name", read_only=True)

    class Meta:
        model = Member
        fields = [
            "id", "status", "join_date", "last_active",
            "full_name", "email", "user_type",
            "profile_picture", "job_title", "job_description",
            "address", "company_website_URL", "company",
            "club_name",
        ]
    def get_company(self, obj):
        summary = ProfileSummary.objects.filter(user=obj.user).first()
        return summary.company if summary else None
    
    def get_profile_picture(self, obj):
        """Return absolute https URL for profile picture"""
        request = self.context.get("request")
        profile = getattr(obj.user, "profile", None)
        if profile and profile.profile_picture:
            url = profile.profile_picture.url
            if request:
                return request.build_absolute_uri(url).replace("http://", "https://")
            return url
        return None
    
class AppManagementSerializer(serializers.ModelSerializer):
    class Meta:
        model = AppManagement
        fields = [
            "id",
            "login_screen_header", "dashboard_header", "splash_screen",
            "gradient_enabled", "gradient_color",
            "created_at", "updated_at"
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def to_representation(self, instance):
        """Convert image fields to absolute HTTPS URLs"""
        rep = super().to_representation(instance)
        request = self.context.get("request")

        for field in ["login_screen_header", "dashboard_header", "splash_screen"]:
            url = rep.get(field)
            if url and request:
                abs_url = request.build_absolute_uri(url).replace("http://", "https://")
                rep[field] = abs_url

        return rep

class AppManageSerializer(serializers.ModelSerializer):
    class Meta:
        model = AppManagement
        fields = [
            "id",
            "login_screen_header", "dashboard_header", "splash_screen",
            "gradient_enabled", "gradient_color",
            "created_at", "updated_at"
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    # def to_representation(self, instance):
    #     """Convert image fields to absolute HTTPS URLs"""
    #     rep = super().to_representation(instance)
    #     request = self.context.get("request")

    #     for field in ["login_screen_header", "dashboard_header", "splash_screen"]:
    #         url = rep.get(field)
    #         if url and request:
    #             abs_url = request.build_absolute_uri(url).replace("http://", "https://")
    #             rep[field] = abs_url

    #     return rep
class AddClubAdminSerializer(serializers.Serializer):
    """
    Handles adding a club admin to an existing club.
    Flow is identical to ClubWithAdminsCreateSerializer but no club creation.
    """
    email = serializers.EmailField()
    permissions = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=False,
        min_length=1,
        error_messages={
            "empty": "At least one permission must be given.",
            "min_length": "At least one permission must be given."
        }
    )
 
    def validate_email(self, value):
        """
        Validations:
        - Super Admin cannot be assigned as a Club Admin
        - Email should not already be an admin of this club
        """
        club = self.context.get("club")
        user = User.objects.filter(email=value).first()
 
        # 1) Super Admin check
        if user and UserRole.objects.filter(user=user, role__code="super_admin").exists():
            raise serializers.ValidationError("Een Super Admin kan niet worden aangesteld als Club Admin.")
 
        # 2) Already an admin in this club
        if user and UserRole.objects.filter(user=user, club=club, role__code="club_admin").exists():
            raise serializers.ValidationError("De geselecteerde gebruiker is al een beheerder.")
 
        return value
 
    def create(self, validated_data):
        from .models import Club
        from users.models import UserRole, UserRolePermission
        from users.services import assign_club_admin_by_email
 
        email = validated_data["email"]
        permissions = validated_data.get("permissions", [])
        club = self.context["club"]
 
        with transaction.atomic():
            # double-check before assignment (safety)
            user = User.objects.filter(email=email).first()
            if user and UserRole.objects.filter(user=user, role__code="super_admin").exists():
                raise serializers.ValidationError("Een Super Admin kan niet worden aangesteld als Club Admin.")
            if user and UserRole.objects.filter(user=user, club=club, role__code="club_admin").exists():
                raise serializers.ValidationError("De geselecteerde gebruiker is al een beheerder.")
 
            try:
                assign_club_admin_by_email(
                    email=email,
                    club=club,
                    permission_codes=permissions,
                )
            except DjangoValidationError as e:
                raise serializers.ValidationError(e.message_dict or e.messages)
 
            # After commit, send email
            on_commit(lambda: send_admin_assignment_email(email, club.name, permissions))
 
        return club
    
class UserClubMembershipSerializer(serializers.ModelSerializer):
    """
    Serializer for clubs where user is an approved member
    Returns essential club data with membership info
    """
    # Membership ID (renamed for clarity)
    member_id = serializers.UUIDField(source="id", read_only=True)
    
    # Club information (without club_ prefix)
    id = serializers.UUIDField(source="club.id", read_only=True)
    name = serializers.CharField(source="club.name", read_only=True)
    logo = serializers.SerializerMethodField()
    banner_image = serializers.SerializerMethodField()
    header_image = serializers.SerializerMethodField()
    description = serializers.CharField(source="club.description", read_only=True)
    primary_color = serializers.CharField(source="club.primary_color", read_only=True)
    secondary_color = serializers.CharField(source="club.secondary_color", read_only=True)
    tint_color = serializers.CharField(source="club.tint_color", read_only=True)
    background_color = serializers.CharField(source="club.background_color", read_only=True)
    has_unread = serializers.SerializerMethodField()
    def get_has_unread(self, obj):
        request = self.context.get("request")
        user = request.user
        return UserClubNotificationStatus.objects.filter(
            user=user,
            club=obj.club,
            has_unread=True
        ).exists()
    def _build_url(self, request, file_field):
        """Helper to return absolute HTTPS URL if file exists"""
        if file_field and hasattr(file_field, "url"):
            url = file_field.url
            return request.build_absolute_uri(url).replace("http://", "https://")
        return None

    def get_logo(self, obj):
        request = self.context.get("request")
        return self._build_url(request, obj.club.logo) if request else None

    def get_banner_image(self, obj):
        request = self.context.get("request")
        return self._build_url(request, obj.club.banner_image) if request else None

    def get_header_image(self, obj):
        request = self.context.get("request")
        return self._build_url(request, obj.club.header_image) if request else None
    
    class Meta:
        model = Member
        fields = [
            "member_id",  # Membership ID
            "id", "name", "logo", "banner_image", "header_image", 
            "description", "primary_color", "secondary_color", 
            "tint_color", "background_color","has_unread"
        ]


PASSWORD_REGEX = re.compile(
    r'^(?=.*[A-Z])(?=.*\d)(?=.*[@#$%^&+=!.,?_*]).{8,}$'
)
class AddOrInviteClubAdminSerializer(serializers.Serializer):
    """
    Only accepts:
      - email (required)
      - permissions (required, non-empty list of codes)
      - password (optional; only used if creating a new user)
    """
    email = serializers.EmailField()
    permissions = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=False,
        min_length=1,
        error_messages={
            "empty": "At least one permission must be given.",
            "min_length": "At least one permission must be given.",
        },
    )
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    def validate_password(self, value: str):
        if value and not PASSWORD_REGEX.match(value):
            raise serializers.ValidationError(
                "Password must be at least 8 characters long and include at least one uppercase letter and one number."
            )
        return value

    def validate_email(self, value):
        club = self.context.get("club")
        user = User.objects.filter(email=value).first()

        # super admin cannot be assigned as club admin
        if user and UserRole.objects.filter(user=user, role__code="super_admin").exists():
            raise serializers.ValidationError("Een Super Admin kan niet worden aangesteld als Club Admin.")

        # already an admin in this club
        if user and UserRole.objects.filter(user=user, club=club, role__code="club_admin").exists():
            raise serializers.ValidationError("De geselecteerde gebruiker is al een beheerder.")
        return value

    def create(self, validated_data):
        # view handles creation/assignment; we just pass along validated payload
        return validated_data




class ClubAdminInputSerializer(serializers.Serializer):
    email = serializers.EmailField()
    permissions = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=False,
        min_length=1,
        error_messages={
            "empty": "At least one permission must be given.",
            "min_length": "At least one permission must be given.",
        },
    )

class ClubWithAdminsCreateSerializer(serializers.ModelSerializer):
    admins = ClubAdminInputSerializer(many=True)

    class Meta:
        model = Club
        fields = ["name", "admins"]  # payload only has name + admins

    def validate_name(self, value):
        if Club.objects.filter(name=value).exists():
            raise serializers.ValidationError("A club with this name already exists.")
        return value

    def validate_admins(self, admins):
        if not admins:
            raise serializers.ValidationError("A club must have at least one admin.")
        emails = [a["email"].lower() for a in admins if a.get("email")]
        if len(emails) != len(set(emails)):
            raise serializers.ValidationError("Duplicate emails in admins list.")
        # block assigning existing super_admins
        existing = User.objects.filter(email__in=emails)
        super_emails = [
            u.email for u in existing
            if UserRole.objects.filter(user=u, role__code="super_admin", club__isnull=True).exists()
        ]
        if super_emails:
            raise serializers.ValidationError(
                f"Een Super Admin kan niet worden aangesteld als Club Admin: {', '.join(super_emails)}"
            )
        # normalize permissions (strip + unique)
        for a in admins:
            perms = a.get("permissions", [])
            a["permissions"] = list({str(p).strip() for p in perms if str(p).strip()})
        return admins

    def create(self, validated_data):
        # Creation of the club itself is handled in the view to allow emailing after commit if you prefer.
        # If you want, you can also create here and return the club.
        club = Club.objects.create(name=validated_data["name"])
        return club




PASSWORD_REGEX = re.compile(r'^(?=.*[A-Z])(?=.*\d)(?=.*[@#$%^&+=!.,?_*]).{8,}$')

class _AdminItemInput(serializers.Serializer):
    email = serializers.EmailField()
    permissions = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=False,
        min_length=1,
        error_messages={
            "empty": "At least one permission must be given.",
            "min_length": "At least one permission must be given.",
        },
    )
    # Optional; only used if we create a new user for this email
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    # Silently ignore unknown keys in each admin object
    def to_internal_value(self, data):
        data = super().to_internal_value({
            "email": data.get("email"),
            "permissions": data.get("permissions", []),
            "password": data.get("password", ""),
        })
        return data

    def validate_password(self, value: str):
        if value and not PASSWORD_REGEX.match(value):
            raise serializers.ValidationError(
                "Password must be at least 8 characters long and include at least one uppercase letter, "
                "one number, and one special character."
            )
        return value

class ClubAdminsEditSerializernew(serializers.Serializer):
    name = serializers.CharField(required=False, allow_blank=False)
    admins = _AdminItemInput(many=True)

    def validate_admins(self, admins):
        if not admins:
            raise serializers.ValidationError("A club must have at least one admin.")
        emails = [a["email"].lower() for a in admins if a.get("email")]
        if len(emails) != len(set(emails)):
            raise serializers.ValidationError("Duplicate emails in admins list.")
        return admins
