from rest_framework import serializers
from ai_assistant.models import ProfileSummary
from users.utils.response import get_message
from .models import DashboardTranslation,Translatefields, UserDetails, UserProfile, MenuItem, PasswordResetOTP, Role, UserRole, UserRolePermission, Translation, TranslationFile,default_push_notification_settings
import re
from django.conf import settings
from django.utils import timezone

#RBAC
from django.contrib.auth import get_user_model
from .models import Role, Permission, UserRole

from django.utils.crypto import get_random_string

User = get_user_model()

# password validation function
def custom_password_validator(password):
    errors = []
    
    if len(password) < 8:
        errors.append("Password must be at least 8 characters long.")
    
    if not re.search(r'[A-Z]', password):
        errors.append("Password must contain at least one uppercase letter.")
    
    if not re.search(r'[a-z]', password):
        errors.append("Password must contain at least one lowercase letter.")
    
    if not re.search(r'\d', password):
        errors.append("Password must contain at least one digit.")
    
    if not re.search(r'[^\w\s]', password):
        errors.append("Password must contain at least one special character.")
    
    if errors:
        raise serializers.ValidationError({"password": errors})

class UserDetailsSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True, style={'input_type': 'password'})
    confirm_password = serializers.CharField(write_only=True, required=True, style={'input_type': 'password'})
    roles = serializers.SerializerMethodField()

    class Meta:
        model = UserDetails
        fields = [
            'id', 'full_name', 'email', 'password', 'confirm_password',
            'user_type', 'is_profile_complete', 'is_active',
            'created_at', 'updated_at', 'roles',
        ]
        read_only_fields = ['created_at', 'updated_at', 'user_type', 'is_profile_complete', 'is_active']

    def validate(self, data):
        lang = self.context.get("lang", None)

        # Password match
        if data.get('password') != data.get('confirm_password'):
            # raise with localized message (so view can return it directly)
            raise serializers.ValidationError({
                "confirm_password": get_message("PASSWORDS_DO_NOT_MATCH", lang)
            })

        # custom password validation (raise serializers.ValidationError on failure)
        custom_password_validator(data.get('password'))

        return data

    def create(self, validated_data):
        validated_data.pop('confirm_password', None)
        password = validated_data.pop('password', None)
        validated_data['email'] = validated_data['email'].strip().lower()
        user = UserDetails(**validated_data)
        if password:
            user.set_password(password)
        user.is_active = False
        user.save()
        return user

    def update(self, instance, validated_data):
        validated_data.pop('confirm_password', None)
        password = validated_data.pop('password', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance

    def get_roles(self, obj):
        user_roles = UserRole.objects.filter(user=obj)
        return UserRoleSerializer(user_roles, many=True).data

class UserProfileSerializer(serializers.ModelSerializer):
    user = UserDetailsSerializer(read_only=True)  

    class Meta:
        model = UserProfile
        fields = [
            'id', 'user', 'profile_picture', 'profile_visibility', 
            'skills', 'interests', 'push_notification_settings', 'contact_number',
            'ai_matching_enabled', 'job_title', 'job_description', 'address',"push_notification_settings", 
        ]
        
    def to_representation(self, instance):
        rep = super().to_representation(instance)

        # Normalize contact_number
        if not rep.get("contact_number"):
            rep["contact_number"] = None

        return rep

class GoogleAuthSerializer(serializers.Serializer):
    id_token = serializers.CharField(required=True)

class FacebookAuthSerializer(serializers.Serializer):
    access_token = serializers.CharField(required=True)

class AppleAuthSerializer(serializers.Serializer):
    id_token = serializers.CharField(required=True)

# RBAC



User = get_user_model()

class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ("id", "code", "name")

class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ("id", "code", "description")

class UserRoleAssignSerializer(serializers.Serializer):
    user_id = serializers.UUIDField(required=False)  # New: Allow lookup by ID
    email = serializers.EmailField(required=False)   # Still allow lookup by email
    role_code = serializers.CharField()
    club_id = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs):
        from clubs.models import Club

        user_id = attrs.get("user_id")
        email = attrs.get("email")
        role_code = attrs["role_code"]
        club_id = attrs.get("club_id")

        # Ensure at least one identifier is provided
        if not user_id and not email:
            raise serializers.ValidationError({
                "user_id": "Either user_id or email is required.",
                "email": "Either email or user_id is required."
            })

        # Lookup user
        try:
            if user_id:
                attrs["user"] = User.objects.get(id=user_id)
            else:
                attrs["user"] = User.objects.get(email=email)
        except User.DoesNotExist:
            raise serializers.ValidationError({
                "user": "User not found with given identifier."
            })

        # Lookup role
        try:
            attrs["role"] = Role.objects.get(code=role_code)
        except Role.DoesNotExist:
            raise serializers.ValidationError({
                "role_code": "Unknown role."
            })

        # Club validation
        if role_code == "club_admin":
            if not club_id:
                raise serializers.ValidationError({
                    "club_id": "Club must be specified when assigning club_admin role."
                })
            else:
                try:
                    attrs["club"] = Club.objects.get(id=club_id)
                except Club.DoesNotExist:
                    raise serializers.ValidationError({"club_id": "Unknown club."})

        elif role_code != "super_admin":
            # for "user" role — club optional
            attrs["club"] = None

        else:
            attrs["club"] = None  # super_admin must never have a club

        return attrs

    def create(self, validated):
        user = validated["user"]
        role = validated["role"]
        club = validated.get("club")

        # Prevent exact duplicates
        if UserRole.objects.filter(user=user, role=role, club=club).exists():
            raise serializers.ValidationError(
                "User already has this role for this scope."
            )

        # Create without deleting other roles
        ur = UserRole.objects.create(user=user, role=role, club=club)
        return ur
#=====================================================
class DashboardTranslationSerializer(serializers.ModelSerializer):
    class Meta:
        model = DashboardTranslation
        fields = ['id', 'actual_word', 'changeable_word', 'platform', 'field_type']
#=====================================================
class AssignClubAdminSerializer(serializers.Serializer):
    user_id = serializers.UUIDField(required=False)
    email = serializers.EmailField(required=False)
    club_id = serializers.UUIDField()
    permissions = serializers.ListField(
        child=serializers.CharField(), write_only=True
    )

    def validate(self, attrs):
        from clubs.models import Club

        user_id = attrs.get("user_id")
        email = attrs.get("email")
        club_id = attrs["club_id"]

        # user lookup
        if not user_id and not email:
            raise serializers.ValidationError("Either user_id or email is required.")
        try:
            if user_id:
                attrs["user"] = User.objects.get(id=user_id)
            else:
                attrs["user"] = User.objects.get(email=email)
        except User.DoesNotExist:
            raise serializers.ValidationError("User not found.")

        # role lookup
        try:
            attrs["role"] = Role.objects.get(code="club_admin")
        except Role.DoesNotExist:
            raise serializers.ValidationError("Role 'club_admin' not found.")

        # club lookup
        try:
            attrs["club"] = Club.objects.get(id=club_id)
        except Club.DoesNotExist:
            raise serializers.ValidationError("Unknown club.")

        return attrs

    def create(self, validated):
        user = validated["user"]
        role = validated["role"]
        club = validated["club"]
        permissions = validated.get("permissions", [])

        # prevent duplicate
        if UserRole.objects.filter(user=user, role=role, club=club).exists():
            raise serializers.ValidationError(
                "User is already a club_admin for this club."
            )

        # create UserRole
        ur = UserRole.objects.create(user=user, role=role, club=club)

        # assign subset of permissions
        for code in permissions:
            try:
                perm = Permission.objects.get(code=code)
                UserRolePermission.objects.create(user_role=ur, permission=perm)
            except Permission.DoesNotExist:
                raise serializers.ValidationError(
                    {"permissions": f"Invalid permission code: {code}"}
                )

        return ur

           
    
# For profile Update
class UserMeUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ["profile_picture",
                  "profile_visibility", "skills", "interests",
                  "push_notification_settings", "ai_matching_enabled", "job_title", "job_description"]



class MenuItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuItem
        fields = ["code", "label", "icon", "route", "required_permission", "order"]

class UserRoleSerializer(serializers.ModelSerializer):
    scope = serializers.SerializerMethodField()

    class Meta:
        model = UserRole
        fields = ["role", "club", "scope"]

    def get_scope(self, obj):
        role_code = obj.role.code
        if role_code == "super_admin":
            return "global"
        elif role_code == "club_admin":
            return "club"
        elif role_code == "user":
            return "user"
        return "unknown"


class AdminProfileUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for updating both UserProfile and User fields.
    Allowed fields (all optional):
      - profile_picture (ImageField)
      - job_title (CharField, job title)
      - job_description (TextField, short description)
      - full_name (CharField, User)
      - last_name (CharField, User)
      - password (CharField, User -> set_password)
    """
    full_name = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(required=False, write_only=True, allow_blank=True)

    # Read user.full_name when serializing back
    user_full_name = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            "profile_picture",
            "job_title",
            "job_description",
            "full_name",          # for input
            "password",           # for input
            "user_full_name",     # for output
        ]
        extra_kwargs = {
            "full_name": {"write_only": True},   # prevent duplicate in output
            "password": {"write_only": True},
        }

    def get_user_full_name(self, obj):
        return obj.user.full_name if obj.user else None

    def update(self, instance, validated_data):
        user = instance.user
        if "full_name" in validated_data:
            user.full_name = validated_data.pop("full_name")
        if "password" in validated_data:
            password = validated_data.pop("password")
            if password:
                user.set_password(password)
        user.save()
        return super().update(instance, validated_data)

# Create Super Admin 
class CreateSuperAdminSerializer(serializers.Serializer):
    email = serializers.EmailField()

class SocialRegistrationSerializer(serializers.ModelSerializer):
    """
    Serializer for social registration - supports Google, Facebook, and Apple
    Used when user doesn't exist and needs to register after social login attempt
    """
    google_sub = serializers.CharField(write_only=True, required=False)
    facebook_id = serializers.CharField(write_only=True, required=False)  # NEW
    apple_sub = serializers.CharField(write_only=True, required=False)    # NEW
    provider = serializers.CharField(write_only=True, required=True)      # NEW
    
    class Meta:
        model = UserDetails
        fields = ['full_name', 'email', 'google_sub', 'facebook_id', 'apple_sub', 'provider']

    def validate(self, data):
        """
        Validate that the correct provider field is provided
        """
        provider = data.get('provider')
        
        if provider == 'google' and not data.get('google_sub'):
            raise serializers.ValidationError("google_sub is required for Google registration")
        elif provider == 'facebook' and not data.get('facebook_id'):
            raise serializers.ValidationError("facebook_id is required for Facebook registration")
        elif provider == 'apple' and not data.get('apple_sub'):
            raise serializers.ValidationError("apple_sub is required for Apple registration")
        
        # Ensure only one provider field is set
        provider_fields = ['google_sub', 'facebook_id', 'apple_sub']
        provided_fields = [field for field in provider_fields if data.get(field)]
        
        if len(provided_fields) > 1:
            raise serializers.ValidationError("Only one social provider identifier should be provided")
            
        return data

    def validate_email(self, value):
        """
        Check if email already exists
        """
        if UserDetails.objects.filter(email=value).exists():
            raise serializers.ValidationError("User with this email already exists.")
        return value

    def create(self, validated_data):
        """
        Create user with social data
        """
        provider = validated_data.pop('provider')
        google_sub = validated_data.pop('google_sub', None)
        facebook_id = validated_data.pop('facebook_id', None)
        apple_sub = validated_data.pop('apple_sub', None)
        
        user = UserDetails(**validated_data)
        # Set a random password since it's not needed for social login
        user.set_password(get_random_string(32))
        
        # Set the appropriate social identifier
        if provider == 'google' and google_sub:
            user.google_sub = google_sub
        elif provider == 'facebook' and facebook_id:
            user.facebook_id = facebook_id
        elif provider == 'apple' and apple_sub:
            user.apple_sub = apple_sub
            
        user.is_active = True  # Social signups are auto-verified
        user.is_profile_complete = False
        user.save()
        
        # Create user profile
        UserProfile.objects.create(user=user)
        return user
    
class SuperAdminLiteSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="full_name", read_only=True)
    profile_picture = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "name", "profile_picture", "role")

    def get_profile_picture(self, obj):
        profile = getattr(obj, "profile", None)
        if not profile or not getattr(profile, "profile_picture", None):
            return None
        
        request = self.context.get("request")
        url = profile.profile_picture.url

        if request:
            return request.build_absolute_uri(url).replace("http://", "https://")
        return url

    def get_role(self, obj):
        return "Super admin"
    
class DemoteSuperAdminSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()

    def validate_user_id(self, value):
        if not User.objects.filter(id=value).exists():
            raise serializers.ValidationError("User not found.")
        return value
    
class ManualProfileSetupSerializer(serializers.ModelSerializer):
    name = serializers.CharField(write_only=True)
    job_title = serializers.CharField(write_only=True)
    job_description = serializers.CharField(write_only=True)
    address = serializers.CharField(write_only=True, required=False, allow_blank=True)
    contact_number = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = UserProfile
        fields = ["profile_picture", "name", "job_title", "job_description", "address", "contact_number"]

    def _get_lang(self):
        # serializer context may contain lang set by view
        return self.context.get("lang")

    # def validate_name(self, value):
    #     lang = self._get_lang()
    #     if not re.match(r"^[A-Za-z\s.'-]+$", value):
    #         raise serializers.ValidationError(get_message("NAME_INVALID", lang))
    #     return value

    # def validate_job_title(self, value):
    #     lang = self._get_lang()
    #     if not re.match(r"^[A-Za-z\s&.,'-]+$", value):
    #         raise serializers.ValidationError(get_message("JOB_TITLE_INVALID", lang))
    #     return value

    def validate_contact_number(self, value):
        lang = self._get_lang()
        if value and not re.match(r"^[\d\s\-\+\(\)]+$", value):
            raise serializers.ValidationError(get_message("CONTACT_INVALID", lang))
        return value

    def validate(self, attrs):
        lang = self._get_lang()
        missing = [k for k in ["name", "job_title", "job_description"] if not attrs.get(k)]
        if missing:
            # build dict of localized required messages
            raise serializers.ValidationError({k: get_message("FIELD_REQUIRED", lang) for k in missing})
        return attrs

    def update(self, instance, validated_data):
        user = instance.user
        name = validated_data.pop("name", None)
        job_title = validated_data.pop("job_title", None)
        job_description = validated_data.pop("job_description", None)
        address = validated_data.pop("address", None)
        contact_number = validated_data.pop("contact_number", None)

        if name is not None:
            user.full_name = name
            user.is_profile_complete = True
            user.save(update_fields=["full_name", "is_profile_complete"])

        if job_title is not None:
            instance.job_title = job_title
        if job_description is not None:
            instance.job_description = job_description
        if address is not None:
            instance.address = address
        if contact_number is not None:
            instance.contact_number = contact_number

        return super().update(instance, validated_data)
    
class UserListSerializer(serializers.ModelSerializer):
    profile_picture = serializers.SerializerMethodField()
    company = serializers.SerializerMethodField()
    job_title = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    job_description = serializers.SerializerMethodField()

    class Meta:
        model = UserDetails
        fields = [
            "id",
            "full_name",
            "email",
            "profile_picture",
            "company",
            "job_title",
            "address",
            "job_description",
            "user_type",
        ]

    def get_profile_picture(self, obj):
        profile = getattr(obj, "profile", None)
        if not profile or not profile.profile_picture:
            return None
        request = self.context.get("request")
        url = profile.profile_picture.url
        if request:
            return request.build_absolute_uri(url).replace("http://", "https://")
        return url

    def get_company(self, obj):
        summary = ProfileSummary.objects.filter(user=obj).first()
        return summary.company if summary else None

    def get_job_title(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.job_title if profile else None

    def get_address(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.address if profile else None

    def get_job_description(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.job_description if profile else None
    
class ForgotPasswordOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        lang = self.context.get("lang")
        if not User.objects.filter(email=value.strip().lower()).exists():
            raise serializers.ValidationError(get_message("NO_USER_FOUND", lang) or "No user found with this email.")
        return value


class VerifyOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.CharField(min_length=6, max_length=6)

    def validate(self, attrs):
        lang = self.context.get("lang")
        email = attrs["email"].strip().lower()
        otp = attrs["otp"].strip()

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            raise serializers.ValidationError({"email": get_message("NO_USER_FOUND", lang) or "No user found with this email."})

        # latest matching unused OTP
        try:
            otp_rec = PasswordResetOTP.objects.filter(user=user, code=otp, is_used=False).latest("created_at")
        except PasswordResetOTP.DoesNotExist:
            raise serializers.ValidationError({"otp": get_message("INVALID_OTP", lang) or "Invalid OTP."})

        if otp_rec.expires_at and timezone.now() > otp_rec.expires_at:
            raise serializers.ValidationError({"otp": get_message("OTP_EXPIRED", lang) or "OTP has expired."})

        # attach to validated attrs
        attrs["user"] = user
        attrs["otp_rec"] = otp_rec
        return attrs

class ResetWithOTPSerializer(serializers.Serializer):
    # email = serializers.EmailField()
    reset_token = serializers.CharField()
    new_password = serializers.CharField()
    confirm_password = serializers.CharField()

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        # reuse your existing password strength checks
        custom_password_validator(attrs["new_password"])  # present in this file already :contentReference[oaicite:4]{index=4}
        return attrs
    

# serializers.py

class UserProfileDetailSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(
        source="profile.job_title", required=False, allow_blank=True, allow_null=True
    )
    title = serializers.CharField(
        source="profile.title", required=False, allow_blank=True, allow_null=True
    )
    address = serializers.CharField(
        source="profile.address", required=False, allow_blank=True, allow_null=True
    )
    profile_picture = serializers.ImageField(
        source="profile.profile_picture", required=False, allow_null=True
    )

    # New fields
    job_description = serializers.CharField(
        source="profile.job_description", required=False, allow_blank=True, allow_null=True
    )
    short_bio = serializers.CharField(
        source="profile.short_bio", required=False, allow_blank=True, allow_null=True
    )
    main_rule = serializers.CharField(
        source="profile.main_rule", required=False, allow_blank=True, allow_null=True
    )
    profile_visibility = serializers.CharField(
        source="profile.profile_visibility", required=False, allow_blank=True, allow_null=True
    )
    ai_matching_enabled = serializers.CharField(
        source="profile.ai_matching_enabled", required=False, allow_blank=True, allow_null=True
    )

    push_notification_settings = serializers.JSONField(
        source="profile.push_notification_settings",required=False, allow_null=True
    )
    contact_number = serializers.CharField(
        source="profile.contact_number", required=False, allow_blank=True, allow_null=True
    )
    is_profile_complete = serializers.BooleanField(read_only=True)
    company_name = serializers.SerializerMethodField()
    company_url = serializers.SerializerMethodField()
    linkedin_profile_url = serializers.CharField(
        source="profile.linkedin_profile_url", required=False, allow_blank=True, allow_null=True)
    class Meta:
        model = User  # using User model
        fields = [
            "id",
            "full_name",
            "email",
            "profile_picture",
            "job_description",
            "main_rule",
            "job_title",
            "address",
            "ai_matching_enabled",
            "profile_visibility",
            "push_notification_settings",
            "contact_number",
            "is_profile_complete",
            "company_name",
            "company_url",
            "title",
            "new_notification",
            "linkedin_profile_url",
            "short_bio",

        ]
    def get_company_name(self, obj):
        """Return the company name of the most recent company"""
        recent_company = obj.companies.order_by("-updated_at").first()
        return recent_company.company if recent_company and recent_company.company else None

    def get_company_url(self, obj):
        """Return the most recently updated company's URL (with https:// if missing)"""
        recent_company = obj.companies.order_by("-updated_at").first()
        if recent_company and recent_company.url:
            url = recent_company.url.strip()
            if not re.match(r'^https?://', url, re.IGNORECASE):
                url = "https://" + url
            return url
        return None
    def to_representation(self, instance):
        """Ensure push_notification_settings always has all default keys"""
        rep = super().to_representation(instance)
        request = self.context.get("request")

        # Absolute HTTPS for profile picture
        if rep.get("profile_picture") and request:
            url = rep["profile_picture"]
            rep["profile_picture"] = request.build_absolute_uri(url).replace("http://", "https://")

        # Merge push_notification_settings with defaults
        profile = getattr(instance, "profile", None)
        if profile:
            current_settings = profile.push_notification_settings or {}
            merged = {**default_push_notification_settings(), **current_settings}
            rep["push_notification_settings"] = merged
        else:
            rep["push_notification_settings"] = default_push_notification_settings()

        # Normalize contact_number
        if not rep.get("contact_number"):
            rep["contact_number"] = None

        return rep




    def update(self, instance, validated_data):
        profile_data = validated_data.pop("profile", {})

        # --- Update user fields ---
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        # --- Ensure profile exists ---
        profile, _ = UserProfile.objects.get_or_create(user=instance)

        # --- Merge & update profile data ---
        if profile_data:
            # Handle push_notification_settings merge
            if "push_notification_settings" in profile_data:
                current = profile.push_notification_settings or {}
                new_data = profile_data.pop("push_notification_settings") or {}
                profile.push_notification_settings = {**current, **new_data}

            for attr, value in profile_data.items():
                setattr(profile, attr, value)

            profile.save()

        # Update is_profile_complete flag
        # If it was already True, leave it as True.
        # If it was False, set it to True (user just completed the profile later).
        if not instance.is_profile_complete:
            instance.is_profile_complete = True
            instance.save(update_fields=["is_profile_complete"])

        return instance




class TranslationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Translation
        fields = ["key", "lang", "value"]

class TranslationFileSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = TranslationFile
        fields = ["id", "file", "file_url", "uploaded_at", "uploaded_by"]

    def get_file_url(self, obj):
        request = self.context.get("request")
        if obj.file and request:
            return request.build_absolute_uri(obj.file.url)
        return None


class Translatefieldsserializer(serializers.ModelSerializer):
    class Meta:
        model = Translatefields
        fields = "__all__"


class TranslatefieldsBulkItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = Translatefields
        fields = ("id", "field", "nl_label", "en_label", "de_label", "platform", "field_type")
        read_only_fields = ("id",)

    def validate(self, attrs):
        # Force de_label to empty string regardless of input
        attrs["de_label"] = ""
        # (Optional) standardize platform/field_type casing if you want
        if "platform" in attrs and isinstance(attrs["platform"], str):
            attrs["platform"] = attrs["platform"].lower()
        if "field_type" in attrs and isinstance(attrs["field_type"], str):
            attrs["field_type"] = attrs["field_type"].lower()
        return attrs