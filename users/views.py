import base64
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, serializers, permissions, generics
from users.utils.response import get_message, localized_response
from users.utils.i18n import resolve_language
from ai_assistant.models import ProfileSummary
from .pagination import CustomPagination
from .serializers import TranslatefieldsBulkItemSerializer, UserDetailsSerializer, custom_password_validator, GoogleAuthSerializer, FacebookAuthSerializer, AppleAuthSerializer, AdminProfileUpdateSerializer, SocialRegistrationSerializer, SuperAdminLiteSerializer, DemoteSuperAdminSerializer, ManualProfileSetupSerializer, UserProfileSerializer, UserListSerializer, ForgotPasswordOTPSerializer, VerifyOTPSerializer ,ResetWithOTPSerializer, AssignClubAdminSerializer, TranslationFileSerializer,Translatefieldsserializer
from .models import UserProfile, UserDetails, PasswordResetOTP, TranslationFile,Translatefields
from .permissions import IsClubOrSuperAdmin, IsSuperAdmin
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate
from rest_framework.generics import RetrieveAPIView
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.utils.crypto import get_random_string
from django.core.mail import send_mail
from django.contrib.auth import get_user_model
from django.shortcuts import redirect, get_object_or_404
from django.urls import reverse
from django.conf import settings
from django.db import IntegrityError, transaction
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from django.db import models 
from rest_framework.generics import ListAPIView
import os
import jwt
from jwt import PyJWKClient
import requests
import logging
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django.core.mail import EmailMultiAlternatives 
from common.utils.response_handler import error_response, success_response
from xml.etree import ElementTree as ET
#RBAC
from rest_framework import permissions
from .models import UserRole, Role, Translation
from .serializers import RoleSerializer, UserRoleAssignSerializer, TranslationSerializer
from .permissions import IsSuperAdmin
# LOGOUT
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.exceptions import ValidationError

# For Profile Panel
from .models import UserProfile
from .serializers import UserProfileSerializer, UserMeUpdateSerializer
from django.db.models import Subquery, OuterRef

from django.db import models as dj_models
from rest_framework.permissions import IsAuthenticated
from .models import MenuItem
from .serializers import MenuItemSerializer
from .permissions import user_has_global_role

# CLUBS ADMIN
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status,filters
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from clubs.models import ClubAdminProfile

# Create Super ADMIN
from .serializers import CreateSuperAdminSerializer
from django.db import transaction
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.crypto import get_random_string

from .models import Role, UserRole

from django.db.models import Q

import secrets, string, random
from django.utils import timezone
from django.conf import settings
# for reset user password
from django.core import signing
import os, json
from google.cloud import translate_v2 as translate
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

load_dotenv()
RESET_SALT = "password-reset-otp"
RESET_TOKEN_TTL_SECONDS = 10 * 60  # 10 minutes

User=get_user_model()
logger = logging.getLogger(__name__)


def get_effective_user_type(user):
    """
    Detects the real user type using UserRole if available.
    Returns: 'super_admin', 'club_admin', or 'user'
    """
    if UserRole.objects.filter(user=user, role__code="super_admin", club__isnull=True).exists():
        return "super_admin"
    if UserRole.objects.filter(user=user, role__code="club_admin").exists():
        return "club_admin"
    return getattr(user, "user_type", "user")

def generate_strong_password(length: int = 12) -> str:
    """
    At least 1 lower, 1 upper, 1 digit, 1 special; min length 8.
    """
    length = max(length, 8)

    lowers  = string.ascii_lowercase
    uppers  = string.ascii_uppercase
    digits  = string.digits
    specials = "!@$"   # safer subset of punctuation

    # guarantee each category at least once
    required = [
        secrets.choice(lowers),
        secrets.choice(uppers),
        secrets.choice(digits),
        secrets.choice(specials),
    ]

    # fill the rest from the full pool
    pool = lowers + uppers + digits + specials
    required += [secrets.choice(pool) for _ in range(length - len(required))]

    # shuffle for randomness
    random.SystemRandom().shuffle(required)
    return "".join(required)


def send_verification_email(user, request, lang: str = None):
    """
    Build uid & token and send verification email to user.email
    with a styled button + fallback link.

    Args:
        user: User instance (must have email)
        request: HttpRequest (used to build absolute URL if BACKEND_URL not set)
        lang: optional language code ('en' or 'nl') for localized subject/body

    Raises:
        ValueError if user or user.email invalid or request missing when needed.
        Re-raises any exceptions from Email sending so caller can handle/log them.
    """
    if user is None or not getattr(user, "email", None):
        raise ValueError("Invalid user or missing user.email")

    # generate uid & token
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    # determine base backend URL
    backend_url = getattr(settings, "BACKEND_URL", None)
    if backend_url:
        base = str(backend_url).rstrip("/")
    else:
        if request is None:
            raise ValueError("BACKEND_URL not set and request is None; cannot build verification URL.")
        base = request.build_absolute_uri("/").rstrip("/")

    # build verification URL using named route 'verify-email'
    try:
        verify_path = reverse("verify-email")
    except Exception as e:
        logger.exception("reverse('verify-email') failed: %s", e)
        # fallback to sensible path — adjust if your route differs
        verify_path = "/verify-email/"

    verification_url = f"{base}{verify_path}?uid={uid}&token={token}"

    # localized subject and parts (fallback to defaults if translation missing)
    try:
        subject = get_message("VERIFY_EMAIL_SUBJECT", lang) or "Verify your email for BizApp"
        salutation_tpl = get_message("VERIFY_EMAIL_SALUTATION", lang) or "Hi {name},"
        line1 = get_message("VERIFY_EMAIL_LINE1", lang) or "Thanks for registering. Please verify your email by clicking the button below:"
        button_text = get_message("VERIFY_EMAIL_BUTTON", lang) or "Verify Email"
        fallback_text = get_message("VERIFY_EMAIL_FALLBACK", lang) or "If the button doesn’t work, copy and paste this link into your browser:"
        ignore_text = get_message("VERIFY_EMAIL_IGNORE", lang) or "If you did not sign up, please ignore this email."
    except Exception:
        # If translations helper fails for any reason, use plain defaults
        subject = "Verify your email for BizApp"
        salutation_tpl = "Hi {name},"
        line1 = "Thanks for registering. Please verify your email by clicking the button below:"
        button_text = "Verify Email"
        fallback_text = "If the button doesn’t work, copy and paste this link into your browser:"
        ignore_text = "If you did not sign up, please ignore this email."

    salutation = salutation_tpl.format(name=(user.full_name or user.email))

    # plain text fallback
    text_content = (
        f"{salutation}\n\n"
        f"{line1}\n\n"
        f"{verification_url}\n\n"
        f"{ignore_text}\n"
    )

    # html content with button + fallback link
    html_content = f"""
    <p>{salutation}</p>
    <p>{line1}</p>
    <p>
        <a href="{verification_url}"
           style="display: inline-block;
                  padding: 12px 24px;
                  font-size: 16px;
                  color: #ffffff;
                  background-color: #1a73e8;
                  text-decoration: none;
                  border-radius: 6px;
                  font-weight: bold;">
            {button_text}
        </a>
    </p>
    <p>{fallback_text}<br>
       <a href="{verification_url}">{verification_url}</a>
    </p>
    <p>{ignore_text}</p>
    """

    # from email (fallback to env)
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", None) or os.getenv("DEFAULT_FROM_EMAIL")
    if not from_email:
        logger.warning("DEFAULT_FROM_EMAIL not set; the SMTP provider may reject emails.")
        from_email = None

    # send
    try:
        msg = EmailMultiAlternatives(subject, text_content, from_email, [user.email])
        msg.attach_alternative(html_content, "text/html")
        msg.send()
        logger.info("Verification email sent to %s (uid=%s)", user.email, uid)
        return True
    except Exception as ex:
        logger.exception("Failed to send verification email to %s: %s", user.email, ex)
        # re-raise so caller (registration view) can include detail if desired
        raise
# ================================================
from .models import DashboardTranslation
from .serializers import DashboardTranslationSerializer

class DashboardTranslationAPIView(APIView):
    """
    Handles:
      - GET: List, single word, or all words
      - POST: Create or replace all translations
    """
    permission_classes = [IsAuthenticated]

    # -------------------------------------------------------------
    # POST — CREATE OR REPLACE ALL TRANSLATIONS
    # -------------------------------------------------------------
    @transaction.atomic
    def post(self, request):
        """
        Replace all translations with new data from frontend JSON.
        Expected format:
        {
          "Dashboard Logo": "Dashboard Logo",
          "Superadmin controls": "Superadmin controls",
          ...
        }
        - Use default field_type="label" and platform="dashboard"
        """
        data = request.data

        # Validate the data format
        if not isinstance(data, dict) or not data:
            return Response(
                {"message": "Invalid data format. Must be a non-empty JSON object.", "status_message": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Clear all old translations before inserting new ones
        DashboardTranslation.objects.all().delete()

        valid_platform = "dashboard"
        valid_field_type = "text"

        new_records = []
        errors = []

        # Iterate through the JSON data to prepare new records
        for field_type_key in data:
            field_type_key = field_type_key.lower()
            for actual_word, changeable_word in data[field_type_key].items():
                # Default platform and field_type values
                platform = valid_platform
                field_type = field_type_key or valid_field_type

                if not actual_word or not changeable_word:
                    errors.append({"field_type":field_type_key,"key": actual_word, "error": "Missing actual_word or changeable_word"})
                    continue

                new_records.append(
                    DashboardTranslation(
                        actual_word=actual_word,
                        changeable_word=changeable_word,
                        field_type=field_type,
                        platform=platform,
                    )
                )

        # If no valid records were found to insert
        if not new_records:
            return Response(
                {"message": "No valid translation data found.", "status_message": False, "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Bulk create translations
        DashboardTranslation.objects.bulk_create(new_records)

        return Response(
            {
                "message": f"Translations added successfully.",
                "status_message": True,
                "errors": errors,
            },
            status=status.HTTP_200_OK,
        )


    def get(self, request, id=None):
        """
        GET /translations_dashboard/ -> Paginated list (all fields)
        GET /translations_dashboard/<uuid:id>/ -> Single word
        GET /translations_dashboard/words/all/ -> Structured JSON of all words
        """
        # Case 1: Single translation by ID
        if id:
            return self.get_single_word(request, id)


        # Case 3: Default — Paginated list (all columns)
        search_query = request.query_params.get("searchTerm", "")
        platform_filter = request.query_params.get("platform", "")
        field_type_filter = request.query_params.get("field_type", "")

        # ✅ Sorting setup — only allow valid fields
        sort_field = request.query_params.get("sort", "actual_word")  # default sort field
        order = request.query_params.get("order", "asc")              # default ascending

        qs = DashboardTranslation.objects.all()

        # Search filter
        if search_query:
            qs = qs.filter(
                Q(actual_word__icontains=search_query)
                | Q(changeable_word__icontains=search_query)
            )

        # Platform filter
        if platform_filter:
            qs = qs.filter(platform__iexact=platform_filter)

        # Field type filter
        if field_type_filter:
            qs = qs.filter(field_type__iexact=field_type_filter)

        # ✅ Sorting logic
        allowed_sort_fields = ["actual_word", "changeable_word"]
        if sort_field not in allowed_sort_fields:
            sort_field = "actual_word"

        if order == "desc":
            sort_field = f"-{sort_field}"

        qs = qs.order_by(sort_field)

        # ✅ Pagination setup
        paginator = CustomPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = DashboardTranslationSerializer(page, many=True)

        # ✅ Return full column data
        return paginator.get_paginated_response(serializer.data)

    # -------------------------------------------------------------
    # HELPER — GET SINGLE WORD
    # -------------------------------------------------------------
    def get_single_word(self, request, id):
        try:
            translation = DashboardTranslation.objects.get(id=id)
        except DashboardTranslation.DoesNotExist:
            return Response({"message": "Translation not found"}, status=status.HTTP_404_NOT_FOUND)

        serializer = DashboardTranslationSerializer(translation)
        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    # -------------------------------------------------------------
    # HELPER — GET ALL WORDS (STRUCTURED JSON)
    # -------------------------------------------------------------
    @transaction.atomic
    def patch(self, request, id):
        """
        Update a single translation by ID.
        Expected payload:
        {
        "actual": "Updated Actual Word",
        "changeable": "Updated Changeable Word",
        "type": "button",
        "Platform": "app"
        }
        """
        data = request.data

        # Find the translation by ID
        try:
            translation = DashboardTranslation.objects.get(id=id)
        except DashboardTranslation.DoesNotExist:
            return Response(
                {"message": "Translation not found", "status_message": False},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Validate and update the fields
        actual_word = data.get("actual_word")
        changeable_word = data.get("changeable_word")
        field_type = data.get("field_type", "").lower() or translation.field_type
        platform = data.get("platform", "dashboard").lower() or translation.platform

        if not all([actual_word, changeable_word]):
            return Response(
                {"message": "Missing required fields (actual or changeable word)", "status_message": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update the fields
        translation.actual_word = actual_word
        translation.changeable_word = changeable_word
        translation.field_type = field_type
        translation.platform = platform

        translation.save()  # Save the updated translation

        # Return success response
        return Response(
            {"message": "Translation updated successfully", "status_message": True},
            status=status.HTTP_200_OK,
        )
class DashboardTranslationAllWordAPIView(APIView):
    def get(self, request):
        translations = DashboardTranslation.objects.all().values("actual_word", "changeable_word")

        if not translations.exists():
            return Response(
                {"message": "No data present", "status_message": False},
                status=status.HTTP_404_NOT_FOUND
            )

        # Create simple key-value JSON
        words = {t["actual_word"]: t["changeable_word"] for t in translations}

        return Response(
             words,
            status=status.HTTP_200_OK
        )

def translate_to_dutch(text):
    b64 = os.getenv("GOOGLE_SERVICE_ACCOUNT_B64")
    service_json = base64.b64decode(b64).decode()
    service_info = json.loads(service_json)

    credentials = Credentials.from_service_account_info(service_info)
    client = translate.Client(credentials=credentials)
    if not text:
        return ""
    result = client.translate(text, target_language="nl")
    return result["translatedText"]

class TranslateEventToDutchView(APIView):
    """
    POST /api/translate/dutch/
    {
        "title": "This is a new event",
        "description": "Welcome to our event."
    }
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        title_en = request.data.get("title", "")
        desc_en = request.data.get("description", "")

        if not title_en and not desc_en:
            return Response(
                {"message": "title or description is required", "status_message": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Translate to Dutch
        title_nl = translate_to_dutch(title_en)
        desc_nl = translate_to_dutch(desc_en)

        return Response({
            "title_dutch": title_nl,
            "description_dutch": desc_nl
        }, status=status.HTTP_200_OK)

class TranslateNewsToDutchView(APIView):
    """
    POST /api/translate/dutch/
    {
        "title": "This is a new event",
        "description": "Welcome to our event."
    }
    """
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        title_en = request.data.get("title", "")
        desc_en = request.data.get("content", "")

        if not title_en and not desc_en:
            return Response(
                {"message": "title or description is required", "status_message": False},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Translate to Dutch
        title_nl = translate_to_dutch(title_en)
        desc_nl = translate_to_dutch(desc_en)

        return Response({
            "title_dutch": title_nl,
            "content_dutch": desc_nl
        }, status=status.HTTP_200_OK)

# ==========================================================
class UserRegistrationView(APIView):
    """
    API View to register a new user.
    """

    def post(self, request):
        # Determine language early and pass to serializer context
        lang = resolve_language(request)

        serializer = UserDetailsSerializer(data=request.data, context={"request": request, "lang": lang})
        if serializer.is_valid():
            user = serializer.save()

            # If the client sent explicit language in body, save it on the user
            req_lang = (request.data.get("language") or "").strip()
            if req_lang in ("en", "nl"):
                user.language = req_lang
            else:
                # otherwise keep the lang we resolved earlier (if user.language empty)
                user.language = user.language or lang
            user.save(update_fields=["language"])

            try:
                # If your send_verification_email supports language, pass it; otherwise it can use user.language
                send_verification_email(user, request, lang=user.language)
            except Exception as e:
                # log the exception in production
                return localized_response(
                    status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "USER_CREATED_EMAIL_FAILED",
                    data={"detail": str(e)},
                    lang=user.language,
                    status_message=False
                )

            return localized_response(
                status.HTTP_201_CREATED,
                "USER_REGISTERED_SUCCESS",
                data=serializer.data,
                lang=user.language,
                status_message=True
            )

        # serializer invalid: try to extract a friendly message
        # Prefer field-specific localized messages (serializer may already contain localized strings)
        errors = serializer.errors
        # Try: confirm_password -> localized string from serializer.validate
        if "confirm_password" in errors:
            msg = errors["confirm_password"][0]
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": msg,
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)

        # Other field errors: extract first error string if possible
        try:
            first_field = next(iter(errors))
            first_err = errors[first_field]
            if isinstance(first_err, (list, tuple)) and first_err:
                msg = first_err[0]
            else:
                msg = str(first_err)
        except StopIteration:
            msg = get_message("REQUEST_INVALID", lang)
        if msg == "User Detail with this email already exists.":
            if lang == "nl":
                msg = "Er bestaat al een gebruiker met dit e-mailadres."

        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": msg,
            "status_message": False,
            "errors": errors  # optional: helpful for clients to know field-level errors
        }, status=status.HTTP_400_BAD_REQUEST)

class EmailVerificationView(APIView):
    def get(self, request):
        uidb64 = request.GET.get('uid')
        token = request.GET.get('token')
        frontend_url = os.getenv('FRONTEND_URL')
        stage_frontend_url = os.getenv('STAGE_FRONTEND_URL')  # stage

        # Decide which URL to use based on request host
        host = request.get_host()
        if "stage" in host:
            selected_frontend = stage_frontend_url
        else:
            selected_frontend = frontend_url

        # Helper: send either JSON (no frontend) or redirect (frontend)
        def respond(success, message):
            if selected_frontend:
                redirect_url = f"{selected_frontend}/email-verified/"
            if selected_frontend:
                redirect_url = f"{selected_frontend}/email-verified/"
                return redirect(redirect_url)
            else:
                return Response({"success": success, "message": message},
                                status=status.HTTP_200_OK if success else status.HTTP_400_BAD_REQUEST)

        # Validate parameters
        if not uidb64 or not token:
            return respond(False, "Missing uid or token.")

        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return respond(False, "Invalid verification link.")

        # Already active check
        if user.is_active:
            return respond(True, "Email is already verified.")

        # Token check
        if default_token_generator.check_token(user, token):
            user.is_active = True
            user.save()
            return respond(True, "Email verification successful.")
        else:
            return respond(False, "Invalid or expired verification link.")


class UserLoginView(APIView):
    permission_classes = ()  # adjust as needed

    def post(self, request):
        # Decide language for this request (and later save on user)
        lang = resolve_language(request)
        # lang = request.data.get("language","en")

        email = (request.data.get("email") or "").strip().lower()
        password = request.data.get("password")
        login_source = request.data.get("login_source")
        fcm_token = request.data.get("fcm_token")
        fcm_type = request.data.get("fcm_type")
        print(lang,'ffggg')
        # Basic param validation
        if not login_source or login_source not in ("app", "web"):
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "LOGIN_SOURCE_REQUIRED",
                data={},
                lang=lang,
                status_message=False
            )

        # Early check: inactive user (if user exists)
        try:
            user_obj = User.objects.get(email=email)
            if not user_obj.is_active:
                return localized_response(
                    status.HTTP_403_FORBIDDEN,
                    "VERIFY_EMAIL",
                    data={},
                    lang=lang,
                    status_message=False
                )
        except User.DoesNotExist:
            # continue to authentication - we will return invalid credentials if not found
            pass

        # authenticate
        user = authenticate(request, email=email, password=password)
        if user is None:
            return localized_response(
                status.HTTP_401_UNAUTHORIZED,
                "INVALID_CREDENTIALS",
                data={},
                lang=lang,
                status_message=False
            )

        # Save user's language preference (from request if provided), and fcm fields
        # If login provided language, pick that; otherwise keep existing user.language
        req_lang = (request.data.get("language") or "").strip()
        if req_lang in ("en", "nl"):
            user.language = req_lang
        else:
            # if no explicit provided, ensure user.language exists
            user.language = user.language or lang

        # Save FCM fields if present
        if fcm_token is not None:
            user.fcm_token = fcm_token
        if fcm_type is not None:
            user.fcm_type = fcm_type

        user.save(update_fields=["language", "fcm_token", "fcm_type"])

        # Get effective user type
        effective_type = get_effective_user_type(user)

        # Enforce restrictions
        if effective_type == "user" and login_source == "web":
            return localized_response(
                status.HTTP_403_FORBIDDEN,
                "NORMAL_USER_WEB_RESTRICT",
                data={},
                lang=lang,
                status_message=False
            )

        if effective_type == "super_admin" and login_source == "app":
            return localized_response(
                status.HTTP_403_FORBIDDEN,
                "SUPERADMIN_APP_RESTRICT",
                data={},
                lang=lang,
                status_message=False
            )

        # success -> issue tokens
        refresh = RefreshToken.for_user(user)
        payload = {
            "id": str(user.id),
            "is_profile_complete": user.is_profile_complete,
            "email": user.email,
            "full_name": user.full_name,
            "user_type": effective_type,
            "language": lang,
            "access": str(refresh.access_token)
        }

        return localized_response(
            status.HTTP_200_OK,
            "LOGIN_SUCCESS",
            data=payload,
            lang=lang,
            status_message=True
        )


class UserForgotPasswordView(APIView):
    permission_classes = ()  # AllowAny if needed

    def post(self, request):
        lang = resolve_language(request)

        email = (request.data.get("email") or "").strip().lower()
        if not email:
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "EMAIL_REQUIRED",
                data={},
                lang=lang,
                status_message=False
            )

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return localized_response(
                status.HTTP_404_NOT_FOUND,
                "NO_USER_FOUND",
                data={},
                lang=lang,
                status_message=False
            )

        # Generate UID and token
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)

        frontend_url = os.getenv("FRONTEND_URL", "")
        stage_frontend_url = os.getenv("STAGE_FRONTEND_URL", "")

        host = request.get_host()
        if "stage" in host and stage_frontend_url:
            selected_frontend = stage_frontend_url
        else:
            selected_frontend = frontend_url

        reset_link = f"{selected_frontend}/reset-password/{uid}/{token}/"

        # Localized email subject & lines
        subject = get_message("RESET_EMAIL_SUBJECT", lang)
        line1 = get_message("RESET_EMAIL_LINE1", lang)
        btn_text = get_message("RESET_EMAIL_CLICK_BTN", lang)
        expire_line = get_message("RESET_EMAIL_EXPIRE", lang)
        ignore_line = get_message("RESET_EMAIL_IGNORE", lang)

        # Plain text and simple HTML email (you can replace with templates)
        text_content = f"""{line1}

        Click the link below to reset your password:
        {reset_link}

        {expire_line}

        {ignore_line}
        """

        html_content = f"""
        <p>{line1}</p>
        <p>
        <a href="{reset_link}" 
           style="display: inline-block; padding: 12px 24px; font-size: 16px; color: #ffffff;
                  background-color: #1a73e8; text-decoration: none; border-radius: 6px; font-weight: bold;">
           {btn_text}
        </a>
        </p>
        <p>{expire_line}</p>
        <p>{ignore_line}</p>
        """

        msg = EmailMultiAlternatives(subject, text_content, None, [email])
        msg.attach_alternative(html_content, "text/html")
        msg.send()

        return localized_response(
            status.HTTP_200_OK,
            "PASSWORD_RESET_LINK_SENT",
            data={},
            lang=lang,
            status_message=True
        )

class UserResetPasswordView(APIView):

    def post(self, request):
        lang = resolve_language(request)

        uid = request.data.get("uid")
        token = request.data.get("token")
        new_password = request.data.get("new_password")
        confirm_password = request.data.get("confirm_password")

        if not all([uid, token, new_password, confirm_password]):
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "ALL_FIELDS_REQUIRED",
                data={},
                lang=lang,
                status_message=False
            )

        if new_password != confirm_password:
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "PASSWORDS_DO_NOT_MATCH",
                data={},
                lang=lang,
                status_message=False
            )

        # run custom validator (raise serializers.ValidationError on failure)
        try:
            custom_password_validator(new_password)
        except Exception as e:
            # if your validator raises serializers.ValidationError, capture and return its detail
            try:
                # serializers.ValidationError -> .detail
                return Response(e.detail, status=status.HTTP_400_BAD_REQUEST)
            except Exception:
                return localized_response(
                    status.HTTP_400_BAD_REQUEST,
                    "Request is invalid.",
                    data={},
                    lang=lang,
                    status_message=False
                )

        # decode uid and get user
        try:
            uid_decoded = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=uid_decoded)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "INVALID_UID",
                data={},
                lang=lang,
                status_message=False
            )

        # verify token
        if not default_token_generator.check_token(user, token):
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "INVALID_OR_EXPIRED_TOKEN",
                data={},
                lang=lang,
                status_message=False
            )

        user.set_password(new_password)
        user.save()

        return localized_response(
            status.HTTP_200_OK,
            "PASSWORD_RESET_SUCCESS",
            data={},
            lang=lang,
            status_message=True
        )
    
class GoogleSocialLoginAPIView(APIView):
    """
    NEW LOGIC:
    1. Verify Google ID token
    2. Check if user exists using 'sub' field
    3. If exists: return JWT tokens
    4. If not exists: return user_not_found status with user data
    """
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        serializer = GoogleAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["id_token"]

        # Verify token with google-auth
        try:
            idinfo = google_id_token.verify_oauth2_token(
                token,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID
            )
        except ValueError as e:
            logger.warning("Invalid Google token: %s", str(e))
            return Response(
                {
                    "status": status.HTTP_400_BAD_REQUEST, 
                    "message": "Invalid Google token.",
                    "status_message": False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Extract Google user data
        google_sub = idinfo.get("sub")  # This is the unique Google identifier
        email = idinfo.get("email")
        full_name = idinfo.get("name") or idinfo.get("given_name") or ""

        if not google_sub:
            return Response(
                {
                    "status": status.HTTP_400_BAD_REQUEST, 
                    "message": "Google sub not present in token.",
                    "status_message": False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        User = get_user_model()

        # Check if user exists by google_sub (NEW LOGIC)
        try:
            user = User.objects.get(google_sub=google_sub)
            # User exists - proceed with login
            
            # Ensure user is active
            if not user.is_active:
                user.is_active = True
                user.save()

            # Ensure UserProfile exists
            try:
                _ = user.profile
            except UserProfile.DoesNotExist:
                UserProfile.objects.create(user=user)

            # Issue JWT tokens
            try:
                refresh = RefreshToken.for_user(user)
            except Exception as e:
                logger.error("Error issuing JWT for user %s: %s", user.email, str(e))
                return Response(
                    {
                        "status": status.HTTP_500_INTERNAL_SERVER_ERROR, 
                        "message": "Token generation failed.",
                        "status_message": False,
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            # Return success with tokens
            return Response({
                "status": status.HTTP_200_OK,
                "message": "Social login successful.",
                "status_message": True,
                "data": {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "user_type": user.user_type,
                    "is_profile_complete": user.is_profile_complete,
                    "access": str(refresh.access_token),
                    "refresh": str(refresh)
                }
            }, status=status.HTTP_200_OK)

        except User.DoesNotExist:
            # User doesn't exist - return user_not_found status
            return Response({
                "status": status.HTTP_404_NOT_FOUND,
                "message": "user_not_found",
                "status_message": True,
                "data": {
                    "google_sub": google_sub,
                    "email": email,
                    "full_name": full_name,
                }
            }, status=status.HTTP_200_OK)  # Use 200 OK since it's expected behavior


class FacebookSocialLoginAPIView(APIView):
    """
    NEW LOGIC:
    1. Verify Facebook access token
    2. Check if user exists using Facebook ID
    3. If exists: return JWT tokens
    4. If not exists: return user_not_found status with user data
    """
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        # 0) validate incoming payload
        serializer = FacebookAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user_token = serializer.validated_data["access_token"]

        # 1) If we have app credentials, verify the token belongs to our app using debug_token
        app_id = getattr(settings, "FACEBOOK_APP_ID", None)
        app_secret = getattr(settings, "FACEBOOK_APP_SECRET", None)
        if app_id and app_secret:
            debug_url = "https://graph.facebook.com/debug_token"
            app_access_token = f"{app_id}|{app_secret}"
            try:
                debug_resp = requests.get(
                    debug_url,
                    params={"input_token": user_token, "access_token": app_access_token},
                    timeout=5,
                )
                debug_resp.raise_for_status()
                debug_data = debug_resp.json().get("data", {})
            except requests.RequestException as e:
                logger.error("Facebook debug_token request failed: %s", e)
                return Response({
                    "status": status.HTTP_400_BAD_REQUEST,
                    "message": "Failed to validate Facebook token.", 
                    "status_message": False,
                }, status=status.HTTP_400_BAD_REQUEST)

            # token must be valid and issued for our app
            if not debug_data.get("is_valid"):
                logger.warning("Facebook token is not valid according to debug_token: %s", debug_data)
                return Response({
                    "status": status.HTTP_400_BAD_REQUEST,
                    "message": "Invalid Facebook token.", 
                    "status_message": False,
                }, status=status.HTTP_400_BAD_REQUEST)

            if str(debug_data.get("app_id")) != str(app_id):
                logger.warning("Facebook token app_id mismatch: token_app_id=%s app_id=%s",
                               debug_data.get("app_id"), app_id)
                return Response({
                    "status": status.HTTP_400_BAD_REQUEST,
                    "message": "Facebook token was not issued for this app.", 
                    "status_message": False,
                }, status=status.HTTP_400_BAD_REQUEST)
        else:
            # No app creds configured: allow fallback but log a warning.
            logger.warning("FACEBOOK_APP_ID/SECRET not configured. Skipping debug_token verification.")

        # 2) Fetch user info from /me
        try:
            me_resp = requests.get(
                "https://graph.facebook.com/me",
                params={"fields": "id,name,email", "access_token": user_token},
                timeout=5,
            )
            me_resp.raise_for_status()
            fb_data = me_resp.json()
        except requests.RequestException as e:
            logger.error("Facebook /me request failed: %s", e)
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Failed to fetch Facebook user info.", 
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)

        fb_id = fb_data.get("id")
        email = fb_data.get("email")
        name = fb_data.get("name", "")

        if not fb_id:
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Invalid Facebook response (no id).", 
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)

        User = get_user_model()

        # NEW LOGIC: Check if user exists by facebook_id instead of email
        try:
            user = User.objects.get(facebook_id=fb_id)
            # User exists - proceed with login
            
            # Ensure user is active
            if not user.is_active:
                user.is_active = True
                user.save()

            # Ensure UserProfile exists
            try:
                _ = user.profile
            except UserProfile.DoesNotExist:
                UserProfile.objects.create(user=user)

            # Issue JWT tokens
            try:
                refresh = RefreshToken.for_user(user)
            except Exception as e:
                logger.error("Error issuing JWT for user %s: %s", user.email, str(e))
                return Response({
                    "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "message": "Token generation failed.",
                    "status_message": False,
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Return success with tokens
            return Response({
                "status": status.HTTP_200_OK,
                "message": "Facebook social login successful.",
                "status_message": True,
                "data": {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "user_type": user.user_type,
                    "is_profile_complete": user.is_profile_complete,
                    "refresh": str(refresh),
                    "access": str(refresh.access_token)
                }
            }, status=status.HTTP_200_OK)

        except User.DoesNotExist:
            # User doesn't exist - return user_not_found status
            return Response({
                "status": status.HTTP_404_NOT_FOUND,
                "message": "user_not_found",
                "status_message": True,
                "data": {
                    "facebook_id": fb_id,
                    "email": email,
                    "full_name": name,
                }
            }, status=status.HTTP_200_OK)  # Use 200 OK since it's expected behavior


class AppleSocialLoginAPIView(APIView):
    """
    NEW LOGIC:
    1. Verify Apple ID token
    2. Check if user exists using Apple 'sub' field
    3. If exists: return JWT tokens
    4. If not exists: return user_not_found status with user data
    """
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        serializer = AppleAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        id_token = serializer.validated_data["id_token"]

        # Apple's JWKs endpoint
        JWKS_URL = "https://appleid.apple.com/auth/keys"

        try:
            # Use PyJWKClient to download keys and get signing key for the token
            jwk_client = PyJWKClient(JWKS_URL)
            signing_key = jwk_client.get_signing_key_from_jwt(id_token)
            public_key = signing_key.key

            # Decode claims. We'll verify signature & expiry & issuer, but check audience manually.
            claims = jwt.decode(
                id_token,
                key=public_key,
                algorithms=["RS256"],
                issuer="https://appleid.apple.com",
                options={"verify_aud": False},
            )
        except jwt.ExpiredSignatureError:
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Apple id_token has expired.", 
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)
        except jwt.InvalidIssuerError:
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Invalid token issuer.", 
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logging.exception("Apple token verification failed")
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Invalid Apple id_token.", 
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)

        # Validate audience (aud) against allowed client IDs from settings
        aud = claims.get("aud")
        allowed_auds = getattr(settings, "APPLE_ALLOWED_CLIENT_IDS", [])
        if isinstance(allowed_auds, str):
            allowed_auds = [a.strip() for a in allowed_auds.split(",") if a.strip()]

        def is_aud_allowed(aud_claim):
            if isinstance(aud_claim, (list, tuple)):
                return any(a in allowed_auds for a in aud_claim)
            return aud_claim in allowed_auds

        if not allowed_auds:
            # No client ids configured — warn, but proceed (not recommended for production)
            logging.warning("APPLE_ALLOWED_CLIENT_IDS not configured; skipping audience check (insecure).")
        elif not is_aud_allowed(aud):
            logging.warning("Apple token audience mismatch: aud=%s allowed=%s", aud, allowed_auds)
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Invalid audience in Apple token.", 
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)

        # Extract basic claims
        sub = claims.get("sub")  # Apple's stable user id
        email = claims.get("email")
        email_verified = claims.get("email_verified", False)
        # Apple sometimes returns email_verified as "true"/"false" string
        if isinstance(email_verified, str):
            email_verified = email_verified.lower() == "true"

        # name is usually only returned on first sign-in on the client side; backend may not receive it in id_token.
        # So also accept optional 'full_name' in request body if mobile supplies it.
        full_name = request.data.get("full_name") or claims.get("name") or ""

        if not sub:
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "Apple sub not present in token.",
                "status_message": False,
            }, status=status.HTTP_400_BAD_REQUEST)

        User = get_user_model()

        # NEW LOGIC: Check if user exists by apple_sub instead of email
        try:
            user = User.objects.get(apple_sub=sub)
            # User exists - proceed with login
            
            # Ensure user is active
            if not user.is_active:
                user.is_active = True
                user.save()

            # Ensure UserProfile exists
            try:
                _ = user.profile
            except UserProfile.DoesNotExist:
                UserProfile.objects.create(user=user)

            # Issue JWT tokens
            try:
                refresh = RefreshToken.for_user(user)
            except Exception as e:
                logger.error("Error issuing JWT for user %s: %s", user.email, str(e))
                return Response({
                    "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "message": "Token generation failed.",
                    "status_message": False,
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Return success with tokens
            return Response({
                "status": status.HTTP_200_OK,
                "message": "Apple social login successful.",
                "status_message": True,
                "data": {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "user_type": user.user_type,
                    "is_profile_complete": user.is_profile_complete,
                    "refresh": str(refresh),
                    "access": str(refresh.access_token)
                }
            }, status=status.HTTP_200_OK)

        except User.DoesNotExist:
            # User doesn't exist - return user_not_found status
            # If no email is present, create a fallback pseudo-email using the 'sub'
            if not email:
                email = f"{sub}@appleid.apple.com"
                
            return Response({
                "status": status.HTTP_404_NOT_FOUND,
                "message": "user_not_found",
                "status_message": True,
                "data": {
                    "apple_sub": sub,
                    "email": email,
                    "full_name": full_name,
                }
            }, status=status.HTTP_200_OK)  # Use 200 OK since it's expected behavior



# --- RBAC VIEWS 


class RbacMeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    def get(self, request):
        qs = (UserRole.objects
              .filter(user=request.user)
              .select_related("role", "club"))
        roles = []
        for ur in qs:
            roles.append({
                "role": ur.role.code,
                "scope": "global" if ur.club_id is None else "club",
                "club_id": str(ur.club_id) if ur.club_id else None,
            })
        # fetch/create profile
        profile, _ = UserProfile.objects.get_or_create(user=request.user)

        data = {
            "id": str(request.user.id),
            "is_profile_complete": request.user.is_profile_complete,
            "email": request.user.email,
            "full_name": getattr(request.user, "full_name", ""),
            "job_title": profile.job_title,
            "job_description": profile.job_description,
            "profile_picture": profile.profile_picture.url if profile.profile_picture else None,
            "roles": roles,
        }
        return Response({"data": data}, status=status.HTTP_200_OK)

class RoleListView(APIView):
    permission_classes = [IsSuperAdmin]  # keep private for now
    def get(self, request):
        roles = Role.objects.all().order_by("code")
        return Response({"data": RoleSerializer(roles, many=True).data}, status=status.HTTP_200_OK)

# class AssignRoleView(APIView):
#     permission_classes = [IsSuperAdmin]
#     def post(self, request):
#         ser = UserRoleAssignSerializer(data=request.data)
#         if not ser.is_valid():
#             return Response({"error": ser.errors}, status=status.HTTP_400_BAD_REQUEST)
#         ur = ser.save()
#         return Response({
#             "data": {
#                 "user_id": str(ur.user_id),
#                 "role": ur.role.code,
#                 "club_id": str(ur.club_id) if ur.club_id else None
#             }
#         }, status=status.HTTP_201_CREATED)
class AssignRoleView(APIView):
    permission_classes = [IsSuperAdmin]
    
    def post(self, request):
        ser = UserRoleAssignSerializer(data=request.data)
        if not ser.is_valid():
            return Response({"message": ser.errors}, status=status.HTTP_400_BAD_REQUEST)
        ur = ser.save()
        return Response({
            "data": {
                "email": ur.user.email,  # Changed from user_id to email
                "user_id": str(ur.user_id),  # Keep user_id for backward compatibility if needed
                "role": ur.role.code,
                "club_id": str(ur.club_id) if ur.club_id else None
            }
        }, status=status.HTTP_201_CREATED)
    

class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh = request.data.get("refresh")
        if not refresh:
            raise ValidationError({"refresh": "Refresh token required"})
        try:
            token = RefreshToken(refresh)
            token.blacklist()
        except Exception:
            return Response({"message": "Invalid refresh token", "status_message": False,}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"message": "Logged out", "status_message": True,}, status=status.HTTP_205_RESET_CONTENT)


class ProfileMeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        data = UserProfileSerializer(profile).data

        # Scope and club_id logic
        if request.user.user_type == "super_admin":
            scope = "global"
            club_id = None
        elif request.user.user_type == "club_admin":
            scope = "club"
            club_id = getattr(request.user, "club_id", None)
        else:
            scope = "user"
            club_id = None

        # Single role from user_type
        data["roles"] = [{
            "role": request.user.user_type,
            "scope": scope,
            "club_id": club_id
        }]

        # Snapshot for convenience
        data["user_snapshot"] = {
            "id": str(request.user.id),
            "email": request.user.email,
            "full_name": getattr(request.user, "full_name", "")
        }

        return Response({"data": data}, status=status.HTTP_200_OK)





class MenuView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if user_has_global_role(request.user, "super_admin"):
            items = MenuItem.objects.all()
        else:
            perm_codes = set(
                request.user.user_roles
                  .select_related("role")
                  .prefetch_related("role__role_permissions__permission")
                  .values_list("role__role_permissions__permission__code", flat=True)
            )
            items = MenuItem.objects.filter(
                dj_models.Q(required_permission="") | dj_models.Q(required_permission__in=list(perm_codes))
            )
        return Response({"data": MenuItemSerializer(items, many=True).data}, status=status.HTTP_200_OK)
    
# Super_Admin

class SuperAdminLoginView(APIView):
    def post(self, request):
        email = request.data.get("email")
        password = request.data.get("password")

        if not email or not password:
            return Response({"message": "Email and password are required"}, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(request, email=email, password=password)
        if not user:
            return Response({"message": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)

        # Check if user has 'super_admin' role
        has_super_admin_role = UserRole.objects.filter(user=user, role__code="super_admin").exists()
        if not has_super_admin_role:
            return Response({"message": "You are not authorized as super admin"}, status=status.HTTP_403_FORBIDDEN)

        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        return Response({
            "message": "Login Successful.",
            "data": {
                "id": str(user.id),
                "email": user.email,
                "full_name": getattr(user, "full_name", ""),
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            }
        }, status=status.HTTP_200_OK)
    
User = get_user_model()

class ProfileDetailView(APIView):
    permission_classes = [IsAuthenticated]  # assuming only logged-in users can view details

    def get(self, request, user_id):
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({"status_message": False,"message": "User not found"}, status=status.HTTP_404_NOT_FOUND)

        serializer = UserDetailsSerializer(user)
        data = serializer.data

        # Scope and club_id logic based on target user's type
        if user.user_type == "super_admin":
            scope = "global"
            club_id = None
        elif user.user_type == "club_admin":
            scope = "club"
            club_id = getattr(user, "club_id", None)
        else:
            scope = "user"
            club_id = None

        # Replace roles with single role entry
        data["roles"] = [{
            "role": user.user_type,
            "scope": scope,
            "club_id": club_id
        }]

        return Response({"status_message": True,"data": data}, status=status.HTTP_200_OK)


## CLUB ADMIN


User = get_user_model()

# class ClubAdminLoginView(APIView):
#     def post(self, request):
#         email = request.data.get("email")
#         password = request.data.get("password")

#         if not email or not password:
#             return Response({"error": "Email and password are required."}, status=status.HTTP_400_BAD_REQUEST)

#         user = authenticate(request, email=email, password=password)


#         if not user:
#             return Response({"error": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)

#         # ClubAdminProfile check
#         is_club_admin = ClubAdminProfile.objects.filter(user=user, is_active=True).exists()
#         if not is_club_admin:
#             return Response({"error": "User is not a club admin."}, status=status.HTTP_403_FORBIDDEN)

#         if not user.is_active:
#             return Response({"error": "User account is inactive."}, status=status.HTTP_403_FORBIDDEN)

#         refresh = RefreshToken.for_user(user)

#         return Response({
#             "refresh": str(refresh),
#             "access": str(refresh.access_token),
#             "user": {
#                 "id": str(user.id),
#                 "email": user.email,
#                 "full_name": getattr(user, "full_name", ""),
#             }
#         }, status=status.HTTP_200_OK)


# class ClubAdminLoginView(APIView):
#     def post(self, request):
#         try:
#             email = request.data.get("email")
#             password = request.data.get("password")

#             if not email or not password:
#                 return Response({"error": "Email and password are required."}, status=status.HTTP_400_BAD_REQUEST)

#             user = authenticate(request, email=email, password=password)

#             if not user:
#                 return Response({"error": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)

#             # ClubAdminProfile check
#             is_club_admin = ClubAdminProfile.objects.filter(user=user, is_active=True).exists()
#             if not is_club_admin:
#                 return Response({"error": "User is not a club admin."}, status=status.HTTP_403_FORBIDDEN)

#             if not user.is_active:
#                 return Response({"error": "User account is inactive."}, status=status.HTTP_403_FORBIDDEN)

#             refresh = RefreshToken.for_user(user)

#             return Response({
#                 "refresh": str(refresh),
#                 "access": str(refresh.access_token),
#                 "user": {
#                     "id": str(user.id),
#                     "email": user.email,
#                     "full_name": getattr(user, "full_name", ""),
#                 }
#             }, status=status.HTTP_200_OK)
#         except Exception as e:
#             import traceback
#             traceback_str = traceback.format_exc()
#             return Response({
#                 "error": "Internal Server Error",
#                 "detail": str(e),
#                 "traceback": traceback_str
#             }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# Without referncing to the club admin profilefrom .models import UserRole

class ClubAdminLoginView(APIView):
    def post(self, request):
        email = request.data.get("email")
        password = request.data.get("password")

        if not email or not password:
            return Response({"message": "Email and password are required."}, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(request, email=email, password=password)

        if not user:
            return Response({"message": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)

        # NEW RBAC check here
        is_club_admin = UserRole.objects.filter(user=user, role__code="club_admin").exists()
        if not is_club_admin:
            return Response({"message": "User is not a club admin."}, status=status.HTTP_403_FORBIDDEN)

        if not user.is_active:
            return Response({"message": "User account is inactive."}, status=status.HTTP_403_FORBIDDEN)

        refresh = RefreshToken.for_user(user)

        return Response({
            "message": "Login Successful",
            "data": {
                "id": str(user.id),
                "email": user.email,
                "full_name": getattr(user, "full_name", ""),
                "refresh": str(refresh),
                "access": str(refresh.access_token)
            }
        }, status=status.HTTP_200_OK)

class AdminEditProfileView(APIView):
    """
    Endpoint for admin users (club_admin / super_admin) to update their own profile.
    Allowed fields (all optional):
      - profile_picture
      - job_title
      - job_description
      - full name
      - password
    """
    permission_classes = [permissions.IsAuthenticated, IsClubOrSuperAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]  # support file upload + JSON/form

    def post(self, request, *args, **kwargs):
        # Ensure profile exists
        try:
            profile = request.user.profile
        except UserProfile.DoesNotExist:
            profile = UserProfile.objects.create(user=request.user)

        # Use serializer with all fields optional
        serializer = AdminProfileUpdateSerializer(profile, data=request.data, partial=True)

        if serializer.is_valid():
            serializer.save()

            # mark profile complete (optional)
            try:
                request.user.is_profile_complete = True
                request.user.save(update_fields=["is_profile_complete"])
            except Exception:
                pass

            return Response({
                "status": status.HTTP_200_OK,
                "message": "Profile updated successfully.",
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": serializer.errors["email"][0]
        }, status=status.HTTP_400_BAD_REQUEST)

# Create SUper Admin
class CreateSuperAdminView(APIView):
    """
    POST { "email": "<email>" }
    Only super_admins can call this.
    - If user doesn't exist: create with dummy password, assign super_admin role, email creds + reset link.
    - If user exists: assign super_admin role (if missing), email promotion notice.
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request):
        ser = CreateSuperAdminSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email = ser.validated_data["email"].strip().lower()

        User = get_user_model()
        created = False

        # Ensure the role exists
        super_role, _ = Role.objects.get_or_create(
            code="super_admin",
            defaults={"name": "Super Admin"}
        )

        with transaction.atomic():
            try:
                user = User.objects.get(email=email)
            except User.DoesNotExist:
                created = True
                # Create a dummy password and user
                dummy_password = generate_strong_password(12)
                user = User(
                    email=email,
                    full_name=email.split("@")[0],
                    is_active=True,              # Admin-created accounts are active
                    is_profile_complete=False,
                )
                user.set_password(dummy_password)
                user.save()
                # Ensure profile exists (optional)
                try:
                    UserProfile.objects.create(user=user)
                except Exception:
                    pass

            # Assign super_admin role if not already present
            if not UserRole.objects.filter(user=user, role=super_role, club__isnull=True).exists():
                UserRole.objects.create(user=user, role=super_role, club=None)
            else:
                return Response(
                    {
                        "status": status.HTTP_400_BAD_REQUEST,
                        "message": "User already has Super Admin role.",
                        "data": {
                            "id": str(user.id),
                            "full_name": user.full_name,
                            "email": user.email,
                        },
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Send emails
        if created:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            frontend_url = os.getenv("FRONTEND_URL")              # dev
            stage_frontend_url = os.getenv("STAGE_FRONTEND_URL")  # stage

            host = request.get_host()
            if "stage" in host:
                selected_frontend = stage_frontend_url
            else:
                selected_frontend = frontend_url
            login_link =  f"{selected_frontend}/login/"
            subject = "Your Super Admin access to BizApp"
            
            text_content = (
                f"Hello,\n\n"
                f"An account has been created for you as a Super Admin on BizApp.\n\n"
                f"Temporary password: {dummy_password}\n\n"
                f"Please login using the link below:\n{login_link}\n\n"
                f"If you did not expect this, contact your BizApp administrator."
            )

            # HTML email with button
            html_content = f"""
            <p>Hello,</p>
            <p>An account has been created for you as a <b>Super Admin</b> on BizApp.</p>
            <p><b>Temporary password:</b> {dummy_password}</p>
            <p>Please login using the button below:</p>
            <p>
                <a href="{login_link}" 
                style="display: inline-block; 
                        padding: 12px 24px; 
                        font-size: 16px; 
                        color: #ffffff; 
                        background-color: #1a73e8; 
                        text-decoration: none; 
                        border-radius: 6px; 
                        font-weight: bold;">
                Login to Dashboard
                </a>
            </p>
            <p>If you did not expect this, contact your BizApp administrator.</p>
            """

            msg = EmailMultiAlternatives(subject, text_content, settings.DEFAULT_FROM_EMAIL, [email])
            msg.attach_alternative(html_content, "text/html")
            msg.send()
        else:
            subject = "You’ve been granted Super Admin access"
            text_content = (
                f"Hello {getattr(user, 'full_name', '') or user.email},\n\n"
                f"Your account has been granted Super Admin access on BizApp.\n\n"
                f"You can log in with your existing credentials. If needed, use the 'Forgot Password' option."
            )
            msg = EmailMultiAlternatives(subject, text_content, settings.DEFAULT_FROM_EMAIL, [email])
            msg.send()

        return Response({
            "status": status.HTTP_200_OK,
            "message": "Super admin created and notified." if created else "Existing user promoted to super admin and notified.",
            "data": {
                "id": str(user.id),
                "full_name": user.full_name,
                "email": user.email,
                "created": created,
                "role_assigned": "super_admin",
                "is_profile_complete": user.is_profile_complete,
            }
        }, status=status.HTTP_200_OK)
    

class SocialRegistrationView(APIView):
    """
    Handle social registration when user doesn't exist
    Expected payload for Google: {
        "full_name": "User Name",
        "email": "user@example.com", 
        "google_sub": "google_user_id",
        "provider": "google"
    }
    Expected payload for Facebook: {
        "full_name": "User Name",
        "email": "user@example.com", 
        "facebook_id": "facebook_user_id",
        "provider": "facebook"
    }
    Expected payload for Apple: {
        "full_name": "User Name",
        "email": "user@example.com", 
        "apple_sub": "apple_user_id",
        "provider": "apple"
    }
    """
    permission_classes = (permissions.AllowAny,)
    
    def post(self, request):
        serializer = SocialRegistrationSerializer(data=request.data)
        
        if serializer.is_valid():
            try:
                with transaction.atomic():
                    user = serializer.save()
                    
                    # Issue JWT tokens
                    refresh = RefreshToken.for_user(user)
                    
                    return Response({
                        "status": status.HTTP_201_CREATED,
                        "message": "Social registration successful.",
                        "status_message": True,
                        "data": {
                            "id": str(user.id),
                            "email": user.email,
                            "full_name": user.full_name,
                            "user_type": user.user_type,
                            "is_profile_complete": user.is_profile_complete,
                            "refresh": str(refresh),
                            "access": str(refresh.access_token),
                        }
                    }, status=status.HTTP_201_CREATED)
                    
            except IntegrityError as e:
                logger.error("IntegrityError during social registration: %s", str(e))
                return Response({
                    "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "message": "Registration failed due to data conflict.",
                    "status_message": False,
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                
        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": serializer.errors["email"][0],
            "status_message": False,
        }, status=status.HTTP_400_BAD_REQUEST)
    


class SuperAdminListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]
    pagination_class = CustomPagination
    serializer_class = SuperAdminLiteSerializer

    def get_queryset(self):
        qs = (
            User.objects
            .filter(
                user_roles__role__code__iexact="super_admin",
                user_roles__club__isnull=True,  # global role
            )
            .distinct()
            .select_related("profile")
            .order_by("-created_at")
        )

        try:
            logger.info("SuperAdminListView base count = %s", qs.count())
        except Exception as e:
            logger.warning("Count failed: %s", e)

        # rename "q" -> "searchTerm"
        search = self.request.query_params.get("searchTerm")
        if search:
            qs = qs.filter(Q(full_name__icontains=search) | Q(email__icontains=search))
        return qs
    
class DemoteSuperAdminView(APIView):
    """
    POST /api/users/demote-super-admin/
    Body: {"user_id": "<uuid>"}
    Demotes a GLOBAL super admin to a normal user (does NOT delete the user).
    """
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    @transaction.atomic
    def post(self, request):
        ser = DemoteSuperAdminSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        target_id = ser.validated_data["user_id"]

        # prevent accidental self-demotion (optional but recommended)
        if str(request.user.id) == str(target_id):
            return Response({"message": "You cannot demote yourself."},
                            status=status.HTTP_403_FORBIDDEN)

        # fetch target user
        user = User.objects.get(id=target_id)

        # get the super_admin role
        try:
            super_role = Role.objects.get(code="super_admin")
        except Role.DoesNotExist:
            return Response({"message": "Role 'super_admin' not found."},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # remove ONLY the GLOBAL assignment(s)
        deleted_count, _ = UserRole.objects.filter(
            user=user,
            role=super_role,
            club__isnull=True,   # global role
        ).delete()

        if deleted_count == 0:
            return Response({"message": "User is not a global super admin."},
                            status=status.HTTP_400_BAD_REQUEST)

        # sync user_type for quick checks (if you use it)
        if getattr(user, "user_type", None) == "super_admin":
            user.user_type = "user"
            user.save(update_fields=["user_type"])

        return Response({
            "message": "User demoted to normal user",
            "data": {
                "user_id": str(user.id),
                "email": user.email,
                "full_name": getattr(user, "full_name", ""),
                "removed_assignments": deleted_count
            }
        }, status=status.HTTP_200_OK)
    
class ManualProfileSetupView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        lang = resolve_language(request)

        # ensure a profile exists
        profile, _ = UserProfile.objects.get_or_create(user=request.user)

        # -- Normalize expected keys from incoming form-data --
        # Postman/form-data sometimes sends slightly different field names.
        # Map common variations to the names your serializer expects.
        mutable = request.data.copy()
        # allow either 'job_description' or 'job_descripton' (typo), etc.
        if "job_descripton" in mutable and "job_description" not in mutable:
            mutable["job_description"] = mutable.pop("job_descripton")
        # ensure 'name' vs 'full_name'
        if "full_name" in mutable and "name" not in mutable:
            mutable["name"] = mutable.pop("full_name")

        serializer = ManualProfileSetupSerializer(
            profile,
            data=mutable,
            partial=True,
            context={"request": request, "lang": lang},
        )

        # debug: show whether serializer.is_valid and errors
        try:
            is_valid = serializer.is_valid()
        except Exception as exc:
            # serializer validation raised an internal exception
            logger.exception("Serializer raised during is_valid(): %s", exc)
            return Response({
                "status": 500,
                "status_message": False,
                "message": "Serializer validation crashed.",
                "detail": str(exc),
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        if not is_valid:
            # Return the full serializer.errors so you can see which field failed
            logger.debug("ManualProfileSetup serializer errors: %s", serializer.errors)
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "status_message": False,
                "message": "Validation error",
                "errors": serializer.errors,
            }, status=status.HTTP_400_BAD_REQUEST)

        # Save inside transaction and catch unexpected errors (report trace in response while debugging)
        try:
            with transaction.atomic():
                profile = serializer.save()
        except Exception as exc:
            logger.exception("Error saving manual profile for user %s: %s", request.user.id, exc)
            return Response({
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "status_message": False,
                "message": "Error saving profile",
                "detail": str(exc),
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Build response data
        try:
            data = UserProfileSerializer(profile, context={"request": request}).data
        except Exception as exc:
            logger.exception("Error serializing profile for user %s: %s", request.user.id, exc)
            return Response({
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "status_message": False,
                "message": "Error serializing response",
                "detail": str(exc),
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({
            "status": status.HTTP_200_OK,
            "status_message": True,
            "message": get_message("PROFILE_SAVED_SUCCESS", lang) if callable(get_message) else "Profile saved successfully.",
            "data": data
        }, status=status.HTTP_200_OK)
    

class UserListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]
    pagination_class = CustomPagination
    serializer_class = UserListSerializer

    def get_queryset(self):
        qs = User.objects.all().select_related("profile").order_by("-created_at")
        search = self.request.query_params.get("searchTerm")
        if search:
            qs = qs.filter(Q(full_name__icontains=search) | Q(email__icontains=search))
        
        role_filter = self.request.query_params.get("user_type")
        if role_filter in ["user", "club_admin", "super_admin"]:
            qs = qs.filter(user_type=role_filter)

        # --- sorting ---
        sort_field = self.request.query_params.get("sort", None)
        order = self.request.query_params.get("order", "asc")

        # supportable sorts (map friendly names -> actual DB field / annotation)
        # company requires annotation, so we handle it explicitly below
        valid_sort_fields = {
            "full_name": "full_name",
            "email": "email",
            "company": "company_name",   # will be provided by annotate below
            "user_type": "user_type",    # <--- added
        }

        # If user asked to sort by company we must annotate first
        if sort_field == "company":
            qs = qs.annotate(company_name=Subquery(
                ProfileSummary.objects.filter(user=OuterRef("id")).values("company")[:1]
            ))

        if sort_field in valid_sort_fields:
            field = valid_sort_fields[sort_field]
            if order == "desc":
                field = f"-{field}"
            qs = qs.order_by(field)
        else:
            # fallback: already ordered by -created_at at top; keep that
            pass

        return qs

    
class ActivateUserView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def post(self, request, user_id):
        user = get_object_or_404(UserDetails, id=user_id)
        if user.is_active:
            return Response({"message": "User is already active"}, status=status.HTTP_400_BAD_REQUEST)

        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response({
            "message": f"User activated successfully",
            "data": {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "is_active": user.is_active
            }
        }, status=status.HTTP_200_OK)


class DeactivateUserView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def post(self, request, user_id):
        user = get_object_or_404(UserDetails, id=user_id)
        if not user.is_active:
            return Response({"message": "User is already inactive"}, status=status.HTTP_400_BAD_REQUEST)

        user.is_active = False
        user.save(update_fields=["is_active"])
        return Response({
            "message": f"User  deactivated successfully",
            "data": {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "is_active": user.is_active
            }
        }, status=status.HTTP_200_OK)
    
class DeleteUserView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]

    def delete(self, request, user_id):
        user = get_object_or_404(User, id=user_id)

        # Prevent self-deletion (optional safeguard)
        if user.id == request.user.id:
            return Response(
                {"message": "Super Admin cannot delete their own account."},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Restrict deletion: only allow normal users
        if user.user_type != "user":
            return Response(
                {"message": f"Cannot delete account."},
                status=status.HTTP_403_FORBIDDEN
            )
        
        user.delete()
        return Response(
            {"message": f"User deleted successfully."},
            status=status.HTTP_200_OK
        )
    
class ForgotPasswordOTPView(APIView):
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        lang = resolve_language(request)
        ser = ForgotPasswordOTPSerializer(data=request.data, context={"request": request, "lang": lang})
        try:
            ser.is_valid(raise_exception=True)
        except Exception as e:
            # Try to extract email error (serializer.ValidationError)
            try:
                err_detail = e.detail.get("email", ["Invalid email"])[0]
                msg = str(err_detail)
            except Exception:
                msg = get_message("INVALID_EMAIL", lang) or "Invalid email"
            return localized_response(status.HTTP_404_NOT_FOUND, msg, data={}, lang=lang, status_message=False)

        email = ser.validated_data["email"].strip().lower()
        user = User.objects.get(email=email)

        # Generate 6-digit numeric OTP
        code = get_random_string(length=6, allowed_chars="0123456789")

        # Create DB record with TTL (10 minutes)
        otp = PasswordResetOTP.objects.create(
            user=user,
            code=code,
            expires_at=timezone.now() + timezone.timedelta(minutes=10),
        )

        # Localized email content
        subject = get_message("OTP_EMAIL_SUBJECT", lang) or "Your password reset OTP"
        line1 = get_message("OTP_EMAIL_LINE1", lang) or "Your OTP is:"
        expire_line = get_message("OTP_EMAIL_EXPIRE", lang) or "This code expires in 10 minutes."
        ignore_line = get_message("OTP_EMAIL_IGNORE", lang) or "If you didn’t request this, you can ignore this email."

        text_content = f"{line1} {code}\n{expire_line}\n\n{ignore_line}"
        html_content = f"""
            <p>{line1}</p>
            <p style="font-size:20px; font-weight:bold; letter-spacing:3px;">{code}</p>
            <p>{expire_line}</p>
            <p>{ignore_line}</p>
        """

        try:
            msg = EmailMultiAlternatives(subject, text_content, None, [email])
            msg.attach_alternative(html_content, "text/html")
            msg.send()
        except Exception as ex:
            # Log exception in production; return localized failure to client
            return localized_response(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "EMAIL_SEND_FAILED",
                data={"detail": str(ex)},
                lang=lang,
                status_message=False
            )

        return localized_response(
            status.HTTP_200_OK,
            "OTP_SENT",
            data={},
            lang=lang,
            status_message=True
        )
    
class VerifyPasswordOTPView(APIView):
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        lang = resolve_language(request)
        ser = VerifyOTPSerializer(data=request.data, context={"request": request, "lang": lang})
        try:
            ser.is_valid(raise_exception=True)
        except Exception as e:
            # Extract first error message from serializer detail
            message = None
            try:
                if isinstance(e.detail, dict):
                    first_key = list(e.detail.keys())[0]
                    message = str(e.detail[first_key][0])
                else:
                    message = str(e.detail)
            except Exception:
                message = get_message("INVALID_OTP_REQUEST", lang) or "Invalid request"
            return localized_response(status.HTTP_400_BAD_REQUEST, message, data={}, lang=lang, status_message=False)

        user = ser.validated_data["user"]
        otp_rec = ser.validated_data["otp_rec"]

        # Create signed reset token (short-lived usage by client)
        payload = {"uid": str(user.id), "otp_id": otp_rec.id}
        reset_token = signing.dumps(payload, salt=RESET_SALT)

        return localized_response(
            status.HTTP_200_OK,
            "OTP_VERIFIED",
            data={
                "reset_token": reset_token,
                "expires_in": RESET_TOKEN_TTL_SECONDS,
            },
            lang=lang,
            status_message=True
        )


class ResetPasswordWithOTPView(APIView):
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        ser = ResetWithOTPSerializer(data=request.data)
        try:
            ser.is_valid(raise_exception=True)
        except serializers.ValidationError as e:
            # Extract first error message from DRF serializer
            if isinstance(e.detail, dict):
                first_key = list(e.detail.keys())[0]
                message = str(e.detail[first_key][0])
            else:
                message = str(e.detail)
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": message,
                "status_message": False,
                "data": {}
            }, status=status.HTTP_400_BAD_REQUEST)

        token = ser.validated_data["reset_token"]
        new_password = ser.validated_data["new_password"]

        # Load & validate signed token (also enforces age)
        try:
            payload = signing.loads(token, salt=RESET_SALT, max_age=RESET_TOKEN_TTL_SECONDS)
        except signing.BadSignature:
            return Response({"message": "Invalid or tampered token.", "status_message": False},
                            status=status.HTTP_400_BAD_REQUEST)
        except signing.SignatureExpired:
            return Response({"message": "Token has expired.", "status_message": False},
                            status=status.HTTP_400_BAD_REQUEST)

        uid = payload.get("uid")
        otp_id = payload.get("otp_id")

        # Cross-check user & OTP record
        try:
            user = User.objects.get(id=uid)
        except User.DoesNotExist:
            return Response({"message": "User mismatch.", "status_message": False},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            otp_rec = PasswordResetOTP.objects.get(id=otp_id, user=user)
        except PasswordResetOTP.DoesNotExist:
            return Response({"message": "OTP record not found.", "status_message": False},
                            status=status.HTTP_400_BAD_REQUEST)

        if otp_rec.is_used or otp_rec.is_expired():
            return Response({"message": "OTP no longer valid.", "status_message": False},
                            status=status.HTTP_400_BAD_REQUEST)

        # All good: set password, mark OTP used
        user.set_password(new_password)
        user.save()
        otp_rec.is_used = True
        otp_rec.save(update_fields=["is_used"])

        return Response(
            {"message": "Password reset successful.", "status_message": True},
            status=status.HTTP_200_OK
        )
    
class ResendPasswordOTPView(APIView):
    permission_classes = (permissions.AllowAny,)

    def post(self, request):
        ser = ForgotPasswordOTPSerializer(data=request.data)
        try:
            ser.is_valid(raise_exception=True)
        except serializers.ValidationError as e:
            return Response({
                "status": status.HTTP_404_NOT_FOUND,
                "message": str(e.detail.get("email", ["Invalid email"])[0]),
                "status_message": False,
                "data": {}
            }, status=status.HTTP_404_NOT_FOUND)
        email = ser.validated_data["email"].strip().lower()

        # Find the user
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response(
                {"message": "No user found with this email.", "status_message": False},
                status=status.HTTP_404_NOT_FOUND
            )

        # Invalidate any previous *unused* OTPs for this user (so only the latest works)
        PasswordResetOTP.objects.filter(user=user, is_used=False).update(is_used=True)

        # Create a fresh OTP (10-minute TTL to match your flow)
        code = get_random_string(length=6, allowed_chars="0123456789")
        otp = PasswordResetOTP.objects.create(
            user=user,
            code=code,
            expires_at=timezone.now() + timezone.timedelta(minutes=10),
        )

        # Email the OTP (same HTML style as other mails you’re already sending)
        subject = "Your new password reset OTP"
        text_content = f"Your OTP is: {code}\nThis code expires in 10 minutes."
        html_content = f"""
            <p>Your new OTP is:</p>
            <p style="font-size:20px; font-weight:bold; letter-spacing:3px;">{code}</p>
            <p>This code will expire in <b>10 minutes</b>.</p>
            <p>If you didn’t request this, you can ignore this email.</p>
        """
        msg = EmailMultiAlternatives(subject, text_content, None, [email])
        msg.attach_alternative(html_content, "text/html")
        msg.send()

        return Response(
            {
                "status": status.HTTP_200_OK,
                "message": "OTP re-sent to your email address.",
                "status_message": True,
            },
            status=status.HTTP_200_OK,
        )
    
class GetUserByEmailView(APIView):
    """
    GET /api/users/get-user/?email=<email>
    Returns full user profile by email.
    """

    def get(self, request):
        email = request.query_params.get("email")
        if not email:
            return Response({
                "status": 400,
                "status_message": False,
                "message": "Email query parameter is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.select_related("profile").get(email=email)
        except User.DoesNotExist:
            return Response({
                "status": 404,
                "status_message": False,
                "message": "User not found with this email."
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = UserListSerializer(user, context={"request": request})
        return Response({
            "status": 200,
            "status_message": True,
            "message": "User fetched successfully",
            "data": serializer.data
        }, status=status.HTTP_200_OK)
    
    def patch(self, request):
        email = request.query_params.get("email")
        if not email:
            return Response({
                "status": 400,
                "status_message": False,
                "message": "Email query parameter is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.select_related("profile").get(email=email)
        except User.DoesNotExist:
            return Response({
                "status": 404,
                "status_message": False,
                "message": "User not found with this email."
            }, status=status.HTTP_404_NOT_FOUND)

        # Extract data from request
        data = request.data

        # ✅ Update User model fields
        full_name = data.get("full_name")
        if full_name:
            user.full_name = full_name

        # ✅ Update related UserProfile fields (if exist)
        profile = getattr(user, "profile", None)
        if profile is None:
            from users.models import UserProfile  # adjust import path if needed
            profile = UserProfile.objects.create(user=user)
        profile_fields = ["job_title", "address", "job_description"]
        for field in profile_fields:
            if field in data:
                setattr(profile, field, data[field])

        # Handle profile picture update (if multipart/form-data)
        if "profile_picture" in request.FILES:
            profile.profile_picture = request.FILES["profile_picture"]

        profile.save()

        company_data = request.data.get("company")
        if company_data:
            profile_summary = ProfileSummary.objects.filter(user=user).first()
            if not profile_summary:
                profile_summary = ProfileSummary.objects.create(company=company_data)
                profile_summary.user.add(user)
            else:
                profile_summary.company = company_data
                profile_summary.save()

        user.save()

        serializer = UserListSerializer(user, context={"request": request})
        return Response({
            "status": 200,
            "status_message": True,
            "message": "User updated successfully",
            "data": serializer.data
        }, status=status.HTTP_200_OK)

    
from .serializers import UserProfileDetailSerializer
class UserProfileDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        lang = resolve_language(request)

        serializer = UserProfileDetailSerializer(request.user, context={"request": request})
        return Response({
            "status": 200,
            "status_message": True,
            "message": get_message("USER_FETCH_SUCCESS", lang),
            "data": serializer.data
        }, status=status.HTTP_200_OK)
    
    def put(self, request):
        lang = resolve_language(request)

        serializer = UserProfileDetailSerializer(
            request.user, 
            data=request.data, 
            context={"request": request}
        )
        if serializer.is_valid():
            serializer.save()
            return Response({
                "status": 200,
                "status_message": True,
                "message": get_message("PROFILE_UPDATED_SUCCESS", lang),
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            "status": 400,
            "status_message": False,
            "message": get_message("VALIDATION_ERROR", lang),
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request):
        lang = resolve_language(request)

        serializer = UserProfileDetailSerializer(
            request.user,
            data=request.data,
            partial=True,
            context={"request": request}
        )
        if serializer.is_valid():
            serializer.save()
            return Response({
                "status": 200,
                "status_message": True,
                "message": get_message("PROFILE_PARTIAL_UPDATED_SUCCESS", lang),
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            "status": 400,
            "status_message": False,
            "message": get_message("VALIDATION_ERROR", lang),
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

class TranslationUploadView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"message": "No file uploaded."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # Parse XML for translations (same logic as before)
            tree = ET.parse(file_obj)
            root = tree.getroot()
            created, updated = 0, 0

            for string in root.findall("string"):
                key = string.get("name")
                if not key:  # avoid inserting null records
                    continue
                lang = string.get("lang", "en")
                value = string.text

                obj, is_created = Translation.objects.update_or_create(
                    key=key, lang=lang,
                    defaults={"value": value}
                )
                if is_created:
                    created += 1
                else:
                    updated += 1

            # Handle TranslationFile (singleton)
            translation_file, created_file = TranslationFile.objects.get_or_create(id=1, defaults={
                "file": file_obj,
                "uploaded_by": request.user
            })

            if not created_file:  # already exists → update
                translation_file.file.delete(save=False)  # delete old file from storage
                translation_file.file = file_obj
                translation_file.uploaded_by = request.user
                translation_file.save()

            return Response({
                "message": "Translations uploaded successfully",
                "created": created,
                "updated": updated,
                "file": TranslationFileSerializer(translation_file, context={"request": request}).data
            }, status=status.HTTP_201_CREATED)

        except Exception as e:
            return Response({"message": f"Invalid XML"}, status=status.HTTP_400_BAD_REQUEST)


class TranslationFetchView(APIView):
    """
    Fetch translations for a given language with fallback to English.
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        lang = request.query_params.get("lang", "en")

        # Fetch translations in requested language
        translations = Translation.objects.filter(lang=lang)
        data = {t.key: t.value for t in translations}

        # Fallback to English for missing keys
        english = Translation.objects.filter(lang="en")
        for t in english:
            if t.key not in data:
                data[t.key] = t.value

        return Response({"translations": data}, status=status.HTTP_200_OK)
    
class TranslationFileView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        translation_file = TranslationFile.objects.first()
        if not translation_file:
            return Response({"message": "No translation file found."}, status=status.HTTP_404_NOT_FOUND)

        return Response({
            "file": TranslationFileSerializer(translation_file, context={"request": request}).data
        }, status=status.HTTP_200_OK)
        
     
class TranslatefieldsCreateView(APIView):
    def post(self, request):
        try:
            serializer = Translatefieldsserializer(data=request.data)
            if not serializer.is_valid():
                return Response({
                    "status": 400,
                    "status_message": False,
                    "message": "Validation failed",
                    "data": serializer.errors
                }, status=status.HTTP_400_BAD_REQUEST)

            serializer.save()
            return Response({
                "status": 200,
                "status_message": True,
                "message": "Field translation created successfully",
                "data": serializer.data
            }, status=status.HTTP_201_CREATED)

        except Exception as e:
            print("❌ ERROR in TranslatefieldsCreateView:", str(e))
            return Response({
                "status": 500,
                "status_message": False,
                "message": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        
class TranslatefieldsListView(ListAPIView):
    serializer_class = Translatefieldsserializer
    pagination_class = CustomPagination
    queryset = Translatefields.objects.all()
    filter_backends = [filters.SearchFilter]
    search_fields = ['field', 'nl_label', 'en_label', 'de_label', 'platform', 'field_type']

    def get_queryset(self):
        queryset = super().get_queryset()

        platform = self.request.query_params.get('platform')
        field_type = self.request.query_params.get('field_type')
        search = self.request.query_params.get('search')

        # ✅ Filtering
        if platform:
            queryset = queryset.filter(platform__iexact=platform)
        if field_type:
            queryset = queryset.filter(field_type__iexact=field_type)
        if search:
            queryset = queryset.filter(
                models.Q(field__icontains=search)
                | models.Q(nl_label__icontains=search)
                | models.Q(en_label__icontains=search)
                | models.Q(de_label__icontains=search)
                | models.Q(platform__icontains=search)
                | models.Q(field_type__icontains=search)
            )

        # ✅ Sorting with ?sort=<field>&order=asc/desc
        sort_field = self.request.query_params.get("sort", None)
        order = self.request.query_params.get("order", "asc").lower()

        valid_sort_fields = ["field", "nl_label", "en_label", "de_label", "platform", "field_type", "id"]

        if sort_field in valid_sort_fields:
            if order == "desc":
                sort_field = f"-{sort_field}"
            queryset = queryset.order_by(sort_field)

        return queryset


class TranslatefieldsDetailView(RetrieveAPIView):
    serializer_class = Translatefieldsserializer
    queryset = Translatefields.objects.all()
    lookup_field = 'id'

    def get(self, request, *args, **kwargs):
        try:
            instance = self.get_object()
            serializer = self.get_serializer(instance)
            return Response({
                "status": 200,
                "status_message": True,
                "message": "Record fetched successfully",
                "data": serializer.data
            }, status=status.HTTP_200_OK)
        except Translatefields.DoesNotExist:
            return Response({
                "status": 404,
                "status_message": False,
                "message": "Record not found"
            }, status=status.HTTP_404_NOT_FOUND)
    
class TranslatefieldsUpdateView(APIView):
     def patch(self, request, id):
        """Partial update (for single field edits)"""
        try:
            tf = Translatefields.objects.get(id=id)
        except Translatefields.DoesNotExist:
            return Response({
                "status": 404,
                "message": "Field translation not found",
                "status_message": False,
                "data": {}
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = Translatefieldsserializer(tf, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response({
                "status": 400,
                "message": "Validation failed",
                "status_message": False,
                "data": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        serializer.save()
        return Response({
            "status": 200,
            "message": "Field translation updated successfully",
            "status_message": True,
            "data": serializer.data
        }, status=status.HTTP_200_OK)
     
     

class TranslatefieldsBulkUpsertView(APIView):
    """
    POST /api/translatefields/bulk-upsert/

    Body: JSON array of objects (see example).
    Behavior:
      - For each item, upsert by (field, platform):
          * If exists -> update nl_label, en_label, field_type, de_label=""
          * Else -> create with de_label=""
      - All-or-nothing (transaction).
    """

    def post(self, request):
        if not isinstance(request.data, list):
            return Response({
                "status": 400,
                "status_message": False,
                "message": "Request body must be a JSON array of objects."
            }, status=status.HTTP_400_BAD_REQUEST)

        # Validate all items first
        item_serializer = TranslatefieldsBulkItemSerializer(data=request.data, many=True)
        if not item_serializer.is_valid():
            return Response({
                "status": 400,
                "status_message": False,
                "message": "Validation failed",
                "data": item_serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        validated_items = item_serializer.validated_data

        created = []
        updated = []

        # Upsert by (field, platform)
        with transaction.atomic():
            for item in validated_items:
                field = item.get("field")
                platform = item.get("platform")
                defaults = {
                    "nl_label": item.get("nl_label", ""),
                    "en_label": item.get("en_label", ""),
                    "de_label": "",  # enforce empty per requirement
                    "field_type": item.get("field_type", None),
                }
                obj, was_created = Translatefields.objects.update_or_create(
                    field=field, platform=platform, defaults=defaults
                )
                if was_created:
                    created.append(str(obj.id))
                else:
                    updated.append(str(obj.id))

        # Re-serialize affected rows (optional but nice)
        affected_ids = created + updated
        affected_qs = Translatefields.objects.filter(id__in=affected_ids).order_by("field", "platform")
        out = TranslatefieldsBulkItemSerializer(affected_qs, many=True).data

        return Response({
            "status": 201,
            "status_message": True,
            "message": "Bulk upsert successful",
            "data": {
                "created_count": len(created),
                "updated_count": len(updated),
                "items": out
            }
        }, status=status.HTTP_201_CREATED)



class TranslatefieldsLangListView(APIView):
    """
    GET /api/translatefields/lang-list/?lang=en|nl&platform=app&field_type=button&search=login

    Always returns items shaped like:
      {
        "field": "...",
        "lang_label": "...",   # en_label or nl_label based on ?lang=
        "platform": "...",
        "field_type": "..."
      }
    """

    def get(self, request):
        lang = (request.query_params.get('lang') or 'en').lower()
        if lang not in ('en', 'nl'):
            return Response(
                {"status": 400, "status_message": False, "message": "Invalid lang. Use 'en' or 'nl'."},
                status=status.HTTP_400_BAD_REQUEST
            )

        label_field = 'en_label' if lang == 'en' else 'nl_label'

        qs = Translatefields.objects.all()
        platform = request.query_params.get('platform')
        field_type = request.query_params.get('field_type')
        search = request.query_params.get('search')

        if platform:
            qs = qs.filter(platform__iexact=platform)
        if field_type:
            qs = qs.filter(field_type__iexact=field_type)
        if search:
            qs = qs.filter(
                models.Q(field__icontains=search) |
                models.Q(nl_label__icontains=search) |
                models.Q(en_label__icontains=search) |
                models.Q(de_label__icontains=search) |
                models.Q(platform__icontains=search) |
                models.Q(field_type__icontains=search)
            )

        rows = qs.values('field', 'platform', 'field_type', label_field)

        items = [{
            "field": r["field"],
            "lang_label": r.get(label_field) or "",
            "platform": r["platform"],
            "field_type": r["field_type"],
        } for r in rows]

        return Response(items, status=status.HTTP_200_OK)
