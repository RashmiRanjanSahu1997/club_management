from clubs.permissions import get_club_from_bearer
from notifications.models import PushNotification
from users.pagination import CustomPagination
from users.permissions import IsClubAdminOfParam, IsClubOrSuperAdmin, IsSuperAdmin, IsClubAdmin
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status, permissions
from django.apps import apps
from users.utils.i18n import resolve_language
from users.utils.response import localized_response
from .models import AppManagement, Club, Member, ClubAdminProfile
from .serializers import AddOrInviteClubAdminSerializer, AppManageSerializer, AppManagementSerializer, ClubAdminsEditSerializernew, ClubListSerializer, ClubSerializer, ClubWithAdminsCreateSerializer, MemberSerializer, ClubWithAdminsEditSerializer, ClubDetailWithUserMembershipSerializer, MemberWithClubSerializer, AddClubAdminSerializer, UserClubMembershipSerializer
from .serializers import AppManagementSerializer, ClubSerializer, ClubWithAdminsCreateSerializer, MemberDetailSerializer, MemberSerializer, ClubWithAdminsEditSerializer, ClubDetailWithUserMembershipSerializer, MemberWithClubSerializer, AddClubAdminSerializer
from users.permissions import IsSuperAdmin
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework import generics
from django.db.models import Q
from common.utils.response_handler import success_response
from users.serializers import UserListSerializer
from drf_yasg.utils import swagger_auto_schema
from common.utils.response_handler import error_response, success_response
from users.models import Role, UserDetails, UserRole, Permission, RolePermission, UserRolePermission
from rest_framework.generics import ListAPIView
from django.contrib.auth import get_user_model
User = get_user_model()
from ai_assistant.models import ProfileSummary
from users.models import UserProfile
from django.db.models import OuterRef, Subquery
from django.db.models import F
from django.db.models import Q
from rest_framework.pagination import PageNumberPagination
from rest_framework import filters
from django.db.models import Q, Count
from django.db import transaction
from django.db.models.functions import TruncMonth
from datetime import datetime, date
import calendar
import uuid
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.core.mail import send_mail
from django.conf import settings
from django.utils.crypto import get_random_string
import random
import string
import pytz
NL_TZ = pytz.timezone("Europe/Amsterdam")
@swagger_auto_schema(request_body=ClubSerializer)
class ClubCreateView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request):
        serializer = ClubSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            club = serializer.save()
            return Response(
                {"message": "Club created successfully", "data": ClubSerializer(club).data},
                status=status.HTTP_201_CREATED
            )
        return error_response(serializer.errors, http_status=status.HTTP_400_BAD_REQUEST)
    
class ClubDetailView(APIView):
    """
    GET api/clubs/view/{club_id}/
    PATCH api/clubs/edit/{club_id}/
    DELETE api/clubs/delete/{club_id}/
    Role: Super Admin
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:access"

    def get(self, request, club_id):
        """View club details"""
        club = get_object_or_404(Club, id=club_id)
        serializer = ClubSerializer(club, context={"request": request})
        def build_https_url(file_field):
            if file_field:
                url = file_field.url
                return request.build_absolute_uri(url).replace("http://", "https://")
            return None

        return Response({
            "message":"Club details fetched successfully.",
            "data":{
                "club_id": str(club.id),
                "name": club.name,
                "logo": build_https_url(club.logo),
                "banner_image": build_https_url(club.banner_image),
                "header_image": build_https_url(club.header_image),
                "visibility": club.visibility,
                "tags": club.tags,
                "created_at": club.created_at, 
                "updated_at": club.updated_at,
                "is_active": club.is_active,
                "contact_email": club.contact_email,
                "contact_phone": club.contact_phone,
                "website" : club.website,
                "facebook" :club.facebook,
                "instagram" : club.instagram,
                "tiktok" :club.tiktok,
                "linkedin" :club.linkedin,
                "address":club.address,
                "admins": [
                    {
                        **UserListSerializer(ur.user, context={"request": request}).data,
                        "permissions": list(
                            ur.custom_permissions.values_list("permission__code", flat=True)
                        )
                    }
                    for ur in club.user_roles.filter(role__code="club_admin")
                ]
            }
        })

    def patch(self, request, club_id):
        """Edit club details"""
        club = get_object_or_404(Club, id=club_id)
        serializer = ClubSerializer(club, data=request.data, partial=True, context={"request": request})
        if serializer.is_valid():
            serializer.save()
            return Response({"message": "Club updated successfully", "data": serializer.data}, status=status.HTTP_200_OK)
        return error_response(serializer.errors, http_status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, club_id):
        """Delete a club"""
        club = get_object_or_404(Club, id=club_id)
        club.delete()
        return Response({"message": "Club deleted successfully"}, status=status.HTTP_204_NO_CONTENT)
    

class ClubListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = CustomPagination
    serializer_class = ClubListSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Club.objects.all()

        club_id = self.request.query_params.get("clubid")
        search = self.request.query_params.get("searchTerm")

        # Case 1: Both clubid and searchTerm provided
        if club_id and search:
            try:
                club = Club.objects.get(id=club_id)
            except Club.DoesNotExist:
                return Club.objects.none()

            if (
                search.lower() in club.name.lower()
                or search.lower() in (club.contact_email or "").lower()
                or search.lower() in (club.description or "").lower()
            ):
                qs = Club.objects.filter(id=club.id)
            else:
                return Club.objects.none()

        # Case 2: Only clubid
        elif club_id:
            try:
                qs = Club.objects.filter(id=club_id)
            except Club.DoesNotExist:
                return Club.objects.none()

        # Case 3: Only searchTerm
        elif search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(contact_email__icontains=search)
                | Q(description__icontains=search)
            )

        # Case 4: No filters → return all
        else:
            sort_field = self.request.query_params.get("sort", "created_at")
            order = self.request.query_params.get("order", "desc")
            if order.lower() == "desc":
                sort_field = f"-{sort_field}"
            qs = qs.order_by(sort_field)

        # Apply visibility rules
        if user.user_type != "super_admin":
            qs = qs.filter(
                Q(visibility="public") |
                Q(user_roles__user=user, user_roles__role__code="club_admin")
            ).distinct()

        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context


    
    
class ActivateClubView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)
        if club.is_active:
            return Response({"message": "Club is already active"}, status=400)
        club.is_active = True
        club.save(update_fields=["is_active"])
        return Response({"message": f"Club is activated successfully"}, status=200)


class DeactivateClubView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)
        if not club.is_active:
            return Response({"message": "Club is already inactive"}, status=400)
        club.is_active = False
        club.save(update_fields=["is_active"])
        return Response({"message": f"Club is deactivated successfully"}, status=200)
    

class ClubWithAdminsCreateView(APIView):
    """
    POST /api/clubs/create-with-admins/
    Creates a club with both English and Dutch names, along with admins
    
    Expected payload:
    {
        "name": "English Club Name",
        "description": "Club description",
        "contact_email": "admin@club.com",
        "admins": [
            {
                "email": "admin@example.com",
                "permissions": ["manage:events", "manage:members"]
            }
        ]
    }
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request):
        data = request.data.copy()
            
        serializer = ClubWithAdminsCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        club = serializer.save()

        return success_response(
            message="Club created successfully with admins assigned",
            data={
                "club_id": str(club.id),
                "name": club.name,
                "contact_email": club.contact_email,
                "admins": [
                    {
                        **UserListSerializer(ur.user, context={"request": request}).data,
                        "permissions": list(
                            ur.custom_permissions.values_list("permission__code", flat=True)
                        )
                    }
                    for ur in club.user_roles.filter(role__code="club_admin")
                ]
            },
        )
    

class ClubMemberListView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:members"
    pagination_class = CustomPagination

    def get(self, request, club_id):
        # ✅ If club_id = "all", fetch all members across clubs
        if str(club_id).lower() == "all":
            status_param = request.query_params.get("status")
            latest_membership = Member.objects.filter(
                user=OuterRef("user")
            )

            if status_param and status_param.lower() != "all":
                latest_membership = latest_membership.filter(status=status_param)

            latest_membership = latest_membership.order_by("-join_date")

            qs = (
                Member.objects.annotate(latest_id=Subquery(latest_membership.values("id")[:1]))
                .filter(id=F("latest_id"))
                .select_related("user", "club", "user__profile")
            )
        else:
            club = get_object_or_404(Club, id=club_id)
            qs = club.members.select_related("user").all()

        # 🔍 Apply search if searchTerm provided
        search_term = request.query_params.get("searchTerm", "").strip()
        if search_term:
            qs = qs.filter(
                Q(user__full_name__icontains=search_term) |
                Q(user__email__icontains=search_term) |
                Q(user__profile__address__icontains=search_term) |
                Q(user__companies__company__icontains=search_term)
            ).distinct()

        # 🔍 Apply status filter if provided
        status_param = request.query_params.get("status")
        if status_param and status_param.lower() != "all":
            qs = qs.filter(status=status_param)

        # 🔽 Sorting
        sort_by = request.query_params.get("sortBy", "user__full_name")   # default = name
        order = request.query_params.get("order", "asc")                  # asc or desc

        valid_sort_fields = {
            "full_name": "user__full_name",
            "email": "user__email",
            "status": "status",
            "address": "user__profile__address",
            "company": "user__profilesummary__company"
        }

        if sort_by in valid_sort_fields:
            sort_field = valid_sort_fields[sort_by]
            if order == "desc":
                sort_field = f"-{sort_field}"
            qs = qs.order_by(sort_field)
        else:
            qs = qs.order_by("user__full_name")  # fallback

        # 📄 Check if limit=-1 → return all members (no pagination)
        limit = request.query_params.get("limit")
        if limit and str(limit) == "-1":
            serializer = MemberSerializer(qs, many=True, context={"request": request})
            return Response({
                "status": status.HTTP_200_OK,
                "message": "All members retrieved successfully",
                "status_message": True,
                "data": serializer.data
            })

        # 📄 Apply pagination otherwise
        paginator = self.pagination_class()
        paginated_qs = paginator.paginate_queryset(qs, request, view=self)
        serializer = MemberSerializer(paginated_qs, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)




class ClubMemberStatusUpdateView(APIView):
    """
    POST /clubs/{club_id}/members/{member_id}/status/
    Body: {"status": "approved"} | {"status": "rejected"} | {"status": "blocked"}
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:members"

    def post(self, request, club_id, member_id):
        member = get_object_or_404(Member, id=member_id, club_id=club_id)
        old_status = member.status  # Track old status

        new_status = request.data.get("status")
        if new_status not in dict(Member.STATUS_CHOICES):
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": f"Invalid status.",
                "status_message": False
            }, status=status.HTTP_400_BAD_REQUEST)

        member.status = new_status
        member.save(update_fields=["status"])

        # Trigger notification if status changed to "approved"
        if new_status == "approved" and old_status != "approved":

            club_members = Member.objects.filter(
                club=member.club,
                status='approved'
                ).exclude(id=member.id).select_related('user')
            users_to_notify = []
            for member_user in club_members:
                user = member_user.user
                
                # Check if user has FCM token in UserDetails
                if not hasattr(user, 'fcm_token') or not user.fcm_token or not user.fcm_token.strip():
                    continue
                
                token = user.fcm_token
                
                # Check notification settings from UserProfile (not UserDetails)
                try:
                    if not hasattr(user, 'profile') or not user.profile:
                        continue
                        
                    settings = getattr(user.profile, 'push_notification_settings', {})
                    if not settings:
                        settings = {}
                    
                    # Check if new_member_joined is enabled (default to True if not set)
                    if settings.get('new_member_joined', True):
                        users_to_notify.append({
                            'user': user,
                            'token': token,
                            'language': getattr(user, 'language', 'en') or 'en'  # Language from UserDetails
                        })
                except Exception as e:
                    logger.warning(f"Error checking notification settings for user {user.id}: {str(e)}")


            if users_to_notify:
                try:
                    with transaction.atomic():
                        now = timezone.now()
                        notification = PushNotification.objects.create(
                            title=f"New Member in {member.club.name}",
                            title_dutch=f"Nieuw lid in {member.club.name}",                           # required
                            description=f"{member.user.full_name} has joined {member.club.name}!",
                            description_dutch=f"{member.user.full_name} is lid geworden van {member.club.name}!",  # required
                            publication_date=now.date(),
                            publication_time=now.time(),
                            notification_type="new_member",
                            club=member.club,
                            created_by=request.user,   # required
                            is_sent=True,
                        )

                        user_ids = [u["user"].id for u in users_to_notify]
                        if user_ids:
                            notification.users.add(*user_ids)

                        notification.save()
                        logger.info(f"PushNotification created (id={notification.id}) for {len(user_ids)} users")
                except Exception as e:
                    logger.exception("Failed to create PushNotification in ClubMemberStatusUpdateView")
            from notifications.tasks import send_new_member_notification
            # Trigger async task
            send_new_member_notification.delay(str(member.id))

        return Response({
            "status": status.HTTP_200_OK,
            "message": f"Membership status updated ",
            "status_message": True,
            "data": {
                "member_id": str(member.id),
                "user": member.user.full_name,
                "club": member.club.name,
                "status": member.status
            }
        }, status=status.HTTP_200_OK)



class RequestJoinClubView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, club_id):
        # Resolve language for this request (prefers request.data['language'] -> user.language -> fallback)
        lang = resolve_language(request)

        # Retrieve the club object
        club = get_object_or_404(Club, id=club_id)

        # Optional debug logs (remove in production)
        # print(f"User: {request.user}, Club: {club.name}")

        # Check if the user is already a club admin
        is_admin = UserRole.objects.filter(user=request.user, club=club).exists()
        if is_admin:
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "ALREADY_ADMIN",
                data={},
                lang=lang,
                status_message=False
            )

        # Check if the user has already requested to join the club (status "pending")
        existing_request = Member.objects.filter(user=request.user, club=club, status="pending").first()
        if existing_request:
            return localized_response(
                status.HTTP_400_BAD_REQUEST,
                "ALREADY_REQUESTED_TO_JOIN",
                data={},
                lang=lang,
                status_message=False
            )

        # Create the member if no pending request exists
        member = Member.objects.create(user=request.user, club=club, status="pending")

        return localized_response(
            status.HTTP_201_CREATED,
            "JOIN_REQUEST_SUBMITTED",
            data={},   # you can return member id/details if desired
            lang=lang,
            status_message=True
        )

class MemberDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, member_id):
        member = get_object_or_404(Member.objects.select_related("user", "club", "user__profile"), id=member_id)
        serializer = MemberDetailSerializer(member, context={"request": request})
        return Response({
            "status": 200,
            "message": "Member details retrieved successfully",
            "status_message": True,
            "data": serializer.data
        })
class ClubMemberDeleteView(APIView):
    """
    DELETE /clubs/{club_id}/members/{member_id}/delete/
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:members"

    def delete(self, request, club_id, member_id):
        member = get_object_or_404(Member, id=member_id, club_id=club_id)
        member_name = member.user.full_name
        club_name = member.club.name

        member.delete()

        return Response({
            "status": status.HTTP_200_OK,
            "message": f"Member removed from club successfully",
            "status_message": True
        }, status=status.HTTP_200_OK)
    

class ClubMemberEditView(APIView):
    """
    PATCH /clubs/{club_id}/members/{member_id}/edit/
    Updates:
      - Member.status (if provided)
      - User.full_name
      - UserProfile.job_title, address, profile_picture
      - ProfileSummary.company
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:members"

    def patch(self, request, club_id, member_id):
        member = get_object_or_404(Member, id=member_id, club_id=club_id)
        user = member.user

        data = request.data.copy()
        if "profile_picture" in data and "profile_picture" not in request.FILES:
            data.pop("profile_picture", None)
        # --- 1. Update Member.status if provided
        new_status = data.get("status")
        if new_status:
            if new_status not in dict(Member.STATUS_CHOICES):
                return Response({
                    "status": status.HTTP_400_BAD_REQUEST,
                    "message": f"Invalid status.",
                    "status_message": False
                }, status=status.HTTP_400_BAD_REQUEST)
            member.status = new_status
            member.save(update_fields=["status"])

        # --- 2. Update User.full_name if provided
        full_name = data.get("full_name")
        if full_name:
            user.full_name = full_name
            user.save(update_fields=["full_name"])

        # --- 3. Update UserProfile fields
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile_fields_updated = False

        if "job_title" in data:
            profile.job_title = data["job_title"]
            profile_fields_updated = True

        if "job_description" in data:
            profile.job_description = data["job_description"]
            profile_fields_updated = True
        if "address" in data:
            profile.address = data["address"]
            profile_fields_updated = True

        if "profile_picture" in request.FILES:
            profile.profile_picture = request.FILES["profile_picture"]
            profile_fields_updated = True

        if profile_fields_updated:
            profile.save()

        # --- 4. Update ProfileSummary.company if provided
        if "company" in data:
            profile_summary, _ = ProfileSummary.objects.get_or_create(user=user)
            profile_summary.company = data["company"]
            profile_summary.save(update_fields=["company"])

        return Response({
            "status": status.HTTP_200_OK,
            "message": "Member updated successfully",
            "status_message": True,
            "data": {
                "member_id": str(member.id),
                "user_id": str(user.id),
                "full_name": user.full_name,
                "job_title": profile.job_title,
                "address": profile.address,
                "company": ProfileSummary.objects.filter(user=user).values_list("company", flat=True).first(),
                "status": member.status,
            }
        }, status=status.HTTP_200_OK)
    
class AppManagementView(APIView):
    """
    GET api/clubs/manage-app/<club_id>/ - Get club details for app management
    PUT api/clubs/manage-app/<club_id>/ - Update club properties
    Role: Super Admin or Club Admin with permission
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:app"

    def get(self, request, club_id):
        """Get club details for app management"""
        club = get_object_or_404(Club, id=club_id)
        serializer = ClubListSerializer(club, context={"request": request})
        return Response({
            "status": status.HTTP_200_OK,
            "message": "Club details fetched successfully for app management",
            "status_message": True,
            "data": serializer.data
        }, status=status.HTTP_200_OK)

    def put(self, request, club_id):
        """Update club properties"""
        club = get_object_or_404(Club, id=club_id)
        
        data = request.data.copy()

        # Handle logo field
        if 'logo' in data:
            if data['logo'] is None or data['logo'] == 'null' or data['logo'] == '':
                # Remove from data to keep existing value
                data.pop('logo')
            elif isinstance(data['logo'], str):
                # Check if it's an existing URL path (not a new file)
                if data['logo'].startswith('/media/') or data['logo'].startswith('http'):
                    data.pop('logo')  # Don't update the image field

        # Handle banner_image field
        if 'banner_image' in data:
            if data['banner_image'] is None or data['banner_image'] == 'null' or data['banner_image'] == '':
                data.pop('banner_image')
            elif isinstance(data['banner_image'], str):
                if data['banner_image'].startswith('/media/') or data['banner_image'].startswith('http'):
                    data.pop('banner_image')

        # Handle header_image field
        if 'header_image' in data:
            if data['header_image'] is None or data['header_image'] == 'null' or data['header_image'] == '':
                data.pop('header_image')
            elif isinstance(data['header_image'], str):
                if data['header_image'].startswith('/media/') or data['header_image'].startswith('http'):
                    data.pop('header_image')

        serializer = ClubListSerializer(club, data=data, partial=True, context={"request": request})

        if serializer.is_valid():
            serializer.save()
            return Response({
                "status": status.HTTP_200_OK,
                "message": "Club properties updated successfully", 
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)
        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": "Validation failed",
            "status_message": False,
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)
    
class ClubEditWithAdminsView(APIView):
    """
    PATCH /api/clubs/edit-with-admins/{club_id}/
    Updates club name and admin assignments
    
    Expected payload:
    {
        "name": "Updated English Club Name",
        "admins": [
            {
                "email": "admin@example.com", 
                "permissions": ["manage:events", "manage:members"]
            }
        ]
    }
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def patch(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)
        
        data = request.data.copy()
        
            
        serializer = ClubWithAdminsEditSerializer(club, data=data, partial=True)
        if serializer.is_valid():
            club = serializer.save()
            return success_response(
                message="Club updated successfully with admins saved",
                data={
                    "club_id": str(club.id),
                    "name": club.name,
                    "admins": [
                        {
                            **UserListSerializer(ur.user, context={"request": request}).data,
                            "permissions": list(
                                ur.custom_permissions.values_list("permission__code", flat=True)
                            )
                        }
                        for ur in club.user_roles.filter(role__code="club_admin")
                    ]
                }
            )
        return error_response(serializer.errors, http_status=status.HTTP_400_BAD_REQUEST)
    
class ClubDeleteWithAdminCleanupView(APIView):
    """
    DELETE /api/clubs/delete-with-admins/{club_id}/
    Role: Super Admin
    Deletes the club and cleans up admin roles accordingly.
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def delete(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)

        # Fetch club admins (user roles scoped to this club)
        club_admin_roles = club.user_roles.filter(role__code="club_admin")

        for user_role in club_admin_roles:
            user = user_role.user
            # Delete this club-specific admin role
            user_role.delete()

            # Check if user has any other club_admin roles left
            still_admin = UserRole.objects.filter(user=user, role__code="club_admin").exists()

            if not still_admin:
                # Demote to normal user if not super_admin
                if not UserRole.objects.filter(user=user, role__code="super_admin").exists():
                    user.user_type = "user"
                    user.save(update_fields=["user_type"])

        club.delete()
        return Response(
            {"message": f"Club and associated admin assignments deleted successfully."},
            status=status.HTTP_200_OK
        )
    
class ClubsByAdminView(APIView):
    """
    GET /api/clubs/by-admin/?searchTerm=abc&sort=name&order=asc&limit=10&page=2
    - Super Admin: All clubs
    - Club Admin: Only clubs they are admins of
    - Supports pagination, sorting, search
    - If limit=-1, return all clubs
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        # Step 1: Base queryset
        if user.user_type == "super_admin":
            qs = Club.objects.all()
        else:
            qs = Club.objects.filter(
                user_roles__user=user, 
                user_roles__role__code="club_admin"
            )
        qs = qs.annotate(total_members=Count("members", filter=Q(members__status="approved")))
        # Step 2: Search
        search = request.query_params.get("searchTerm")
        if search:
            qs = qs.filter(
                Q(name__icontains=search) |
                Q(contact_email__icontains=search) |
                Q(description__icontains=search)
            )

        # Step 3: Sorting
        sort_field = request.query_params.get("sort", "created_at")
        order = request.query_params.get("order", "desc")
        if order == "desc":
            sort_field = f"-{sort_field}"
        qs = qs.order_by(sort_field)

        # Step 4: Pagination
        limit_param = request.query_params.get("limit")
        try:
            limit = int(limit_param) if limit_param is not None else 10
        except ValueError:
            limit = 10  # fallback default

        # Case: limit = -1 → return all without pagination (ignore page param too)
        if limit == -1:
            clubs = qs
            clubs_data = [
                {
                    "club_id": str(club.id),
                    "club_name": club.name,
                    "club_logo": club.logo.url if club.logo else None,
                    "club_address": club.address if club.address else None,
                    "member_count": getattr(club, "total_members", 0),
                    "visibility": club.visibility,
                    "api_key" : club.api_key
                }
                for club in clubs
            ]
            return Response({
                "message": "Clubs fetched successfully",
                "count": qs.count(),
                "data": clubs_data
            }, status=status.HTTP_200_OK)

        # Otherwise → normal pagination
        paginator = CustomPagination()
        paginator.page_size = limit
        result_page = paginator.paginate_queryset(qs, request)


        clubs_data = [
            {
                "club_id": str(club.id),
                "club_name": club.name,
                "club_logo": club.logo.url if club.logo else None,
                "club_address": club.address if club.address else None,
                "member_count": getattr(club, "total_members", 0),
                "visibility": club.visibility,
                "api_key" : club.api_key
            }
            for club in result_page
        ]

        paginated_response = paginator.get_paginated_response(clubs_data)
        paginated_response.data["message"] = "Clubs fetched successfully"
        return paginated_response

    
import logging
logger = logging.getLogger(__name__)


class ClubAdminPermissionsView(APIView):
    """
    GET /api/clubs/perms-by-club/<club_id>/
    Get the permissions for the logged-in user for the given club.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, club_id):
        user = request.user

        try:
            # If Super Admin logs in, return all permissions for the club
            if user.user_type == "super_admin":
                logger.debug("Super Admin logged in. Fetching all permissions for the club.")
                club_permissions = Permission.objects.all()  # Fetch all permissions
                # Serialize permissions for Super Admin (convert to a list of strings or objects)
                permissions_data = [{"permission_name": perm.code} for perm in club_permissions]
            else:
                # Club Admin: Get only permissions assigned to this club admin for the specific club
                club_admin_role = UserRole.objects.filter(user=user, club_id=club_id, role__code="club_admin").first()

                if not club_admin_role:
                    return Response(
                        {"message": "User is not an admin for this club"},
                        status=status.HTTP_403_FORBIDDEN
                    )

                # Fetch permissions for this club admin role via UserRolePermission
                club_permissions = UserRolePermission.objects.filter(user_role=club_admin_role).values_list("permission__code", flat=True)

                # Return the permissions (simplified to just name and id)
                permissions_data = [{"permission_name": perm} for perm in club_permissions]

            return Response({
                "message": "Permissions fetched successfully",
                "data": permissions_data
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"message": "Unexpected error", "error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        

class ClubDetailWithMembershipView(APIView):
    """
    GET /api/clubs/detail-with-membership/<club_id>/
    Returns club details along with the authenticated user's membership status.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, club_id):
        try:
            club = get_object_or_404(Club, id=club_id)

            # Restrict access based on visibility
            if club.visibility == "private" and request.user.user_type != "super_admin":
                # Allow if the user is a club admin of this club
                is_club_admin = club.user_roles.filter(
                    user=request.user, role__code="club_admin"
                ).exists()

                if not is_club_admin:
                    return Response({
                        "status": status.HTTP_403_FORBIDDEN,
                        "message": "You are not authorized to view this private club.",
                        "status_message": False
                    }, status=status.HTTP_403_FORBIDDEN)

            # Proceed with existing logic
            if not club.is_active:
                return Response({
                    "status": status.HTTP_404_NOT_FOUND,
                    "message": "Club not found or inactive.",
                    "status_message": False
                }, status=status.HTTP_404_NOT_FOUND)

            serializer = ClubDetailWithUserMembershipSerializer(
                club, context={'request': request}
            )

            return Response({
                "status": status.HTTP_200_OK,
                "message": "Club details fetched successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "message": "An error occurred while fetching club details",
                "status_message": False,
                "error": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        

class SearchMemberView(ListAPIView):
    """
    GET /api/members/search/?searchTerm=<query>&page=1&limit=10
    Returns paginated member list with club details
    """
    permission_classes = [IsAuthenticated]
    serializer_class = MemberWithClubSerializer
    pagination_class = CustomPagination

    def get_queryset(self):
        user = self.request.user

        # Base queryset: only approved members
        qs = Member.objects.select_related("user", "club").filter(status="approved")

        # 🔹 Club filter (if provided)
        club_id = self.request.query_params.get("clubId")

        if club_id:
        # If clubId is provided → only return if that club's member visibility = True
            club = Club.objects.filter(id=club_id).first()
            
            # If club does not exist OR visibility is OFF → return empty
            if not club or not club.member_visibility:
                return Member.objects.none()
            
            # Otherwise filter normally
            qs = qs.filter(club_id=club_id)
        
        else:
        # If no clubId → exclude all clubs where member visibility = False
            hidden_clubs = Club.objects.filter(member_visibility=False).values_list("id", flat=True)
            qs = qs.exclude(club_id__in=hidden_clubs)

        # 🔍 Apply search filter
        search = self.request.query_params.get("searchTerm", "").strip()
        if search:
            qs = qs.filter(
                Q(user__full_name__icontains=search) |
                Q(user__email__icontains=search) |
                Q(club__name__icontains=search)
            )

        # ❌ Do NOT show profiles with visibility = nobody
        qs = qs.exclude(user__profile__profile_visibility="nobody")

        # Handle shared_club visibility
        shared_club_user_ids = []
        if user.is_authenticated:
            # Clubs the current user has joined
            user_clubs = Member.objects.filter(
                user=user, status="approved"
            ).values_list("club_id", flat=True)

            if user_clubs:
                shared_club_user_ids = Member.objects.filter(
                    club_id__in=user_clubs,
                    status="approved"
                ).values_list("user_id", flat=True)

        # Final visibility filter
        qs = qs.filter(
            Q(user__profile__profile_visibility="all") |
            Q(user__profile__profile_visibility="shared_club", user_id__in=shared_club_user_ids)
        )

        return qs.order_by("-join_date")
    
class AppManageGetView(APIView):

    def get(self, request):
        """Fetch the global app settings"""
        app_settings = AppManagement.objects.first()
        print(app_settings.login_screen_header)
        if not app_settings:
            return Response({
                "status": status.HTTP_404_NOT_FOUND,
                "message": "No app settings found",
                "status_message": False
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = AppManageSerializer(app_settings,context={"request": request})
        return Response({
            "status": status.HTTP_200_OK,
            "message": "App settings retrieved successfully",
            "status_message": True,
            "data": serializer.data
        }, status=status.HTTP_200_OK)
    

class AppManageView(APIView):
    permission_classes = [IsAuthenticated,IsSuperAdmin]  # Only super admins manage

    def get(self, request):
        """Fetch the global app settings"""
        app_settings = AppManagement.objects.first()
        if not app_settings:
            return Response({
                "status": status.HTTP_404_NOT_FOUND,
                "message": "No app settings found",
                "status_message": False
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = AppManagementSerializer(app_settings,context={"request": request})
        return Response({
            "status": status.HTTP_200_OK,
            "message": "App settings retrieved successfully",
            "status_message": True,
            "data": serializer.data
        }, status=status.HTTP_200_OK)

    def post(self, request):
        """Create global app settings (only once)"""
        if AppManagement.objects.exists():
            return Response({
                "status": status.HTTP_400_BAD_REQUEST,
                "message": "App settings already exist. Use PUT to update.",
                "status_message": False
            }, status=status.HTTP_400_BAD_REQUEST)

        serializer = AppManagementSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response({
                "status": status.HTTP_201_CREATED,
                "message": "App settings created successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_201_CREATED)

        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": serializer.errors,
            "status_message": False
        }, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request):
        """Update the global app settings"""
        app_settings = get_object_or_404(AppManagement, id=request.data.get("id"))
        # Preprocess the data to handle banner_image string URLs
        data = request.data.copy()
        
        # If banner_image is a string (existing URL), remove it from update data
        if 'login_screen_header' in data and isinstance(data['login_screen_header'], str):
            # Check if it's an existing URL path (not a new file)
            if data['login_screen_header'].startswith('/media/') or data['login_screen_header'].startswith('http'):
                data.pop('login_screen_header')  # Don't update the image field

        if 'dashboard_header' in data and isinstance(data['dashboard_header'], str):
            # Check if it's an existing URL path (not a new file)
            if data['dashboard_header'].startswith('/media/') or data['dashboard_header'].startswith('http'):
                data.pop('dashboard_header')  # Don't update the image field     

        if 'splash_screen' in data and isinstance(data['splash_screen'], str):
            # Check if it's an existing URL path (not a new file)
            if data['splash_screen'].startswith('/media/') or data['splash_screen'].startswith('http'):
                data.pop('splash_screen')  # Don't update the image field   

        serializer = AppManagementSerializer(app_settings, data=data, partial=True)

        if serializer.is_valid():
            serializer.save()
            return Response({
                "status": status.HTTP_200_OK,
                "message": "App settings updated successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)
        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": serializer.errors,
            "status_message": False
        }, status=status.HTTP_400_BAD_REQUEST)
    
class AddClubAdminView(APIView):
    """
    POST /api/clubs/add-admin/<club_id>/
    Adds a user (by email) as a club admin for that club with given permissions.
    Role: Super Admin OR Club Admin with manage:access
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:access"

    @swagger_auto_schema(request_body=AddClubAdminSerializer)
    def post(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)

        serializer = AddClubAdminSerializer(data=request.data, context={"club": club})
        serializer.is_valid(raise_exception=True)
        club = serializer.save()

        # Build response with new admin details
        email = serializer.validated_data["email"]
        user = get_object_or_404(User, email=email)

        user_role = UserRole.objects.filter(user=user, club=club, role__code="club_admin").first()
        permissions = list(
            UserRolePermission.objects.filter(user_role=user_role).values_list("permission__code", flat=True)
        ) if user_role else []

        return success_response(
            message="Admin assigned successfully for this club.",
            data={
                "club_id": str(club.id),
                "club_name": club.name,
                "admin": {
                    **UserListSerializer(user, context={"request": request}).data,
                    "permissions": permissions,
                },
            },
        )
    
class ClubAdminDetailView(APIView):
    """
    GET /api/clubs/admin-detail/<club_id>/<user_id>/
    Returns details of a specific admin of a club.
    Role: Super Admin OR Club Admin with manage:access
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:access"

    def get(self, request, club_id, user_id):
        club = get_object_or_404(Club, id=club_id)

        # Find the specific admin user role
        ur = get_object_or_404(
            UserRole,
            club=club,
            user_id=user_id,
            role__code="club_admin"
        )

        data = {
            **UserListSerializer(ur.user, context={"request": request}).data,
            "permissions": list(
                ur.custom_permissions.values_list("permission__code", flat=True)
            )
        }

        return success_response(
            message="Admin details fetched successfully.",
            data=data,
        )
    
class ClubAdminPermissionUpdateView(APIView):
    """
    PUT /api/clubs/admin-detail/<club_id>/<user_id>/
    Updates the permissions for a specific club admin.
    Role: Super Admin OR Club Admin with manage:access
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:access"

    def put(self, request, club_id, user_id):
        club = get_object_or_404(Club, id=club_id)
        user = get_object_or_404(User, id=user_id)

        new_permissions = request.data.get("permissions")
        if not isinstance(new_permissions, list) or not new_permissions:
            return Response(
                {"message": "A non-empty list of permissions is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Find user role (must be a club_admin role)
        user_role = UserRole.objects.filter(
            user=user, club=club, role__code="club_admin"
        ).first()
        if not user_role:
            return Response(
                {"message": "This user is not an admin of the specified club."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Wipe old permissions and assign new ones
        UserRolePermission.objects.filter(user_role=user_role).delete()
        for perm_code in new_permissions:
            try:
                perm = Permission.objects.get(code=perm_code)
                UserRolePermission.objects.create(user_role=user_role, permission=perm)
            except Permission.DoesNotExist:
                return Response(
                    {"message": f"Invalid permission code: {perm_code}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return success_response(
            message="Admin permissions updated successfully.",
            data={
                **UserListSerializer(user, context={"request": request}).data,
                "permissions": new_permissions,
            },
        )
    
class ClubAdminDeleteView(APIView):
    """
    DELETE /api/clubs/admin-detail/<club_id>/<user_id>/
    Removes an admin from a specific club.
    
    Logic:
    1. If user is also an admin in other clubs → only remove for this club.
    2. If user is ONLY an admin in this club → demote them to a normal user.
    
    Role: Super Admin OR Club Admin with manage:access
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:access"

    def delete(self, request, club_id, user_id):
        club = get_object_or_404(Club, id=club_id)
        user = get_object_or_404(User, id=user_id)

        # Find the user role for this club
        user_role = UserRole.objects.filter(user=user, club=club, role__code="club_admin").first()
        if not user_role:
            return Response(
                {"message": "This user is not an admin of the specified club."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Delete the admin role for this club
        user_role.delete()

        # Check if the user is still an admin in any other club
        still_admin = UserRole.objects.filter(user=user, role__code="club_admin").exists()

        if not still_admin:
            # If they are not a super_admin → demote to normal user
            is_super_admin = UserRole.objects.filter(user=user, role__code="super_admin").exists()
            if not is_super_admin:
                user.user_type = "user"
                user.save(update_fields=["user_type"])

        return success_response(
            message=f"User {user.full_name} removed as admin from club '{club.name}'.",
            data={
                "user_id": str(user.id),
                "club_id": str(club.id),
                "demoted_to_user": not still_admin,
            },
        )
    
class ClubAdminsListView(APIView):
    """
    GET /api/clubs/get-club-admins/<club_id>/
    Returns all admins of a given club (paginated).
    Role: Super Admin OR Club Admin with manage:access
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:access"
    pagination_class = CustomPagination  # NEW

    def get(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)
        user_roles = club.user_roles.filter(role__code="club_admin").select_related("user")

        # Convert queryset to list of dicts (user info + permissions)
        admins = [
            {
                **UserListSerializer(ur.user, context={"request": request}).data,
                "permissions": list(
                    ur.custom_permissions.values_list("permission__code", flat=True)
                ),
            }
            for ur in user_roles
        ]

        # Apply pagination
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(admins, request, view=self)
        return paginator.get_paginated_response(page)
    
class UserClubMembershipsView(APIView):
    """
    GET /api/clubs/my-memberships/
    Returns all clubs where the authenticated user is an approved member.
    """
    permission_classes = [IsAuthenticated]
    pagination_class = CustomPagination

    def get(self, request):
        try:
            memberships = Member.objects.filter(
                user=request.user,
                status='approved'
            ).select_related('club').order_by('-join_date')

            # Exclude private clubs unless Super Admin or Club Admin
            if request.user.user_type != "super_admin":
                memberships = memberships.filter(
                    Q(club__visibility="public") |
                    Q(club__user_roles__user=request.user, club__user_roles__role__code="club_admin")
                ).distinct()

            # Apply search filter if provided
            search_term = request.query_params.get('searchTerm', '').strip()
            if search_term:
                memberships = memberships.filter(
                    Q(club__name__icontains=search_term) |
                    Q(club__description__icontains=search_term)
                )

            paginator = self.pagination_class()
            paginated_memberships = paginator.paginate_queryset(memberships, request, view=self)
            serializer = UserClubMembershipSerializer(paginated_memberships, many=True, context={"request": request})

            return paginator.get_paginated_response(serializer.data)

        except Exception as e:
            return Response({
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "message": "An error occurred while fetching your club memberships",
                "status_message": False,
                "error": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class DashboardMemberAnalyticsView(APIView):
    """
    GET /api/clubs/dashboard/member-analytics/?clubId=<uuid>&periodFrom=<month>&periodTo=<month>&year=<year>
    Returns member count analytics data for dashboard charts.

    Query params:
    - clubId (optional): Filter by specific club
    - periodFrom (optional): Starting month (1-12 or month name like 'jan')
    - periodTo (optional): Ending month (1-12 or month name like 'sep')  
    - year (optional): Year to analyze (default: current year)

    Returns:
    - Monthly member counts for chart visualization
    - Only includes approved members
    """
    permission_classes = [IsAuthenticated, IsClubOrSuperAdmin]
    required_permission = "manage:members"

    def get(self, request):
        try:
            current_year = datetime.now().year
            year = int(request.query_params.get("year", current_year))

            # Base queryset (approved members only)
            qs = Member.objects.filter(status="approved")

            # Filter by club if provided
            club_id = request.query_params.get("clubId")
            if club_id:
                try:
                    uuid.UUID(str(club_id))  # Validate UUID
                    qs = qs.filter(club_id=club_id)
                except ValueError:
                    return error_response("Invalid Club ID format.", http_status=status.HTTP_400_BAD_REQUEST)

            # Helper: month name → number
            def month_name_to_number(month_input):
                if not month_input:
                    return None
                if month_input.isdigit():
                    month_num = int(month_input)
                    return month_num if 1 <= month_num <= 12 else None
                month_mapping = {
                    'jan': 1, 'january': 1,
                    'feb': 2, 'february': 2,
                    'mar': 3, 'march': 3,
                    'apr': 4, 'april': 4,
                    'may': 5,
                    'jun': 6, 'june': 6,
                    'jul': 7, 'july': 7,
                    'aug': 8, 'august': 8,
                    'sep': 9, 'september': 9,
                    'oct': 10, 'october': 10,
                    'nov': 11, 'november': 11,
                    'dec': 12, 'december': 12
                }
                return month_mapping.get(month_input.lower())

            # Parse filters
            start_month = month_name_to_number(request.query_params.get("periodFrom")) or 1
            end_month = month_name_to_number(request.query_params.get("periodTo")) or 12

            if not (1 <= start_month <= 12):
                return error_response("Invalid start month.", http_status=status.HTTP_400_BAD_REQUEST)
            if not (1 <= end_month <= 12):
                return error_response("Invalid end month.", http_status=status.HTTP_400_BAD_REQUEST)

            # --- Build month/year range ---
            months, years = [], []
            if start_month > end_month:
                # cross year (Nov–Dec previous year + Jan–Sep current year)
                months = list(range(start_month, 13)) + list(range(1, end_month + 1))
                years = [year - 1] * (13 - start_month) + [year] * end_month
            else:
                months = list(range(start_month, end_month + 1))
                years = [year] * len(months)

            # --- Build chart data ---
            chart_data = []
            for m, y in zip(months, years):
                count = qs.filter(join_date__year=y, join_date__month=m).count()
                chart_data.append({
                    "month": f"{y}-{m:02d}",
                    "count": count
                })

            return success_response(
                message="Member analytics data retrieved successfully for dashboard.",
                data=chart_data
            )

        except Exception as e:
            logger.error(f"Error in DashboardMemberAnalyticsView: {str(e)}")
            return error_response(
                "An unexpected error occurred while fetching member analytics.",
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class ClubVisibilityUpdateView(APIView):
    """
    PATCH /api/clubs/visibility/?clubId=<uuid>
    Body: { "visibility": "public" } or { "visibility": "private" }

    Role: Super Admin or Club Admin
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]  # optionally add IsSuperAdmin | IsClubAdmin if you want

    def patch(self, request):
        club_id = request.query_params.get("clubId")
        if not club_id:
            return error_response("clubId query parameter is required.", http_status=status.HTTP_400_BAD_REQUEST)

        club = get_object_or_404(Club, id=club_id)
        new_visibility = request.data.get("visibility")

        # Validate visibility value
        valid_choices = dict(Club.VISIBILITY_CHOICES).keys()
        if new_visibility not in valid_choices:
            return error_response(
                f"Invalid visibility option. ",
                http_status=status.HTTP_400_BAD_REQUEST,
            )

        # Update visibility
        club.visibility = new_visibility
        club.save(update_fields=["visibility"])

        return success_response(
            message=f"Club visibility updated successfully.",
            data={"club_id": str(club.id), "visibility": club.visibility},
        )
        



class AddClubMemberView(APIView):
    """
    API View to add a member to a club.
    Steps:
    1. Verify the logged-in user is a club admin for that club.
    2. Check if the given email exists in the UserDetails table.
    3. If user exists and not already a member, add them to the club.
    """

    permission_classes = [permissions.IsAuthenticated]
    
    
    def generate_strong_password(self, length=8):
        """Generate a password with at least one uppercase, one lowercase, one digit, and always one '@'."""
        if length < 8:
            length = 8  # enforce minimum length

        lowercase = string.ascii_lowercase
        uppercase = string.ascii_uppercase
        digits = string.digits

        # Ensure one of each required type
        password_chars = [
            random.choice(lowercase),
            random.choice(uppercase),
            random.choice(digits),
        ]

        # Fill remaining with random mix of letters and digits (no special yet)
        all_chars = lowercase + uppercase + digits
        remaining_length = length - len(password_chars) - 1  # reserve one slot for '@'
        password_chars += random.choices(all_chars, k=remaining_length)

        # Randomly insert '@' into the password
        insert_position = random.randint(0, len(password_chars))
        password_chars.insert(insert_position, "@")

        return ''.join(password_chars)


    def post(self, request):
        try:
            # --- Extract payload ---
            club_id = request.data.get("club_id")
            name = request.data.get("name")
            email = request.data.get("email")
            company = request.data.get("company", "")

            # --- Basic validation ---
            if not club_id or not name or not email:
                return Response({
                    "status": 400,
                    "success": False,
                    "message": "Missing required fields: club_id, name, or email."
                }, status=status.HTTP_400_BAD_REQUEST)

            club = get_object_or_404(Club, id=club_id)
            
            # is_super_admin = UserRole.objects.filter(
            #      user=request.user,
            #      role__code="super_admin"
            #  ).exists()
            is_super_admin = False
            if request.user.user_type=="super_admin":
                is_super_admin= True
            
            # --- STEP 1: Verify if logged-in user is club admin ---
            admin_exists = ClubAdminProfile.objects.filter(
                user=request.user, club=club, is_active=True
            ).exists()

            if not (is_super_admin or admin_exists):
                return Response({
                    "status": 403,
                    "success": False,
                    "message": "You are not authorized to add members to this club."
                }, status=status.HTTP_403_FORBIDDEN)

            # --- STEP 2: Check if user exists by email ---
            user = UserDetails.objects.filter(email=email.lower()).first()
            if not user:
                # --- Auto-create user ---
                password = self.generate_strong_password(10)
                user = UserDetails.objects.create_user(
                    email=email.lower(),
                    full_name=name,
                    password=password
                )

                # --- Send credentials via email ---
                subject = f"Your Bizzapp Account Details"
                message = (
                    f"Hello {name},\n\n"
                    f"An account has been created for you in the {club.name} club.\n\n"
                    f"Login credentials:\n"
                    f"Email: {email}\n"
                    f"Password: {password}\n\n"
                    f"Please log in and change your password after your first login.\n\n"
                    f"Thank you\n"
                    
                )

                try:
                    send_mail(
                        subject,
                        message,
                        settings.DEFAULT_FROM_EMAIL,
                        [email],
                        fail_silently=False,
                    )
                except Exception as mail_error:
                    return Response({
                        "status": 500,
                        "success": False,
                        "message": f"User created but failed to send email."
                    }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


            # --- STEP 3: Check if already a member ---
            existing_member = Member.objects.filter(user=user, club=club).first()
            if existing_member:
                return Response({
                    "status": 409,
                    "success": False,
                    "message": f"User is already a member of club.",
                    "member_status": existing_member.status
                }, status=status.HTTP_409_CONFLICT)

            # --- STEP 4: Add new member ---
            member = Member.objects.create(
                id=uuid.uuid4(),
                user=user,
                club=club,
                status="approved"
            )
                        # --- STEP 5: If company provided, update ProfileSummary ---
            if company:
                profile, created = ProfileSummary.objects.get_or_create(
                    company=company,
                    defaults={"name": name, "email": email}
                )
                # Link this user to the company
                profile.user.add(user)
                profile.save()

            return Response({
                "status": 200,
                "success": True,
                "message": f"User has been successfully added to club.",
                "data": {
                    "member_id": str(member.id),
                    "user_email": user.email,
                    "user_name": user.full_name,
                    "club_name": club.name,
                    "company": company or None
                }
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({
                "status": 500,
                "success": False,
                "message": f"An unexpected error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _is_super_admin(user) -> bool:
    return UserRole.objects.filter(user=user, role__code="super_admin", club__isnull=True).exists()

def _ensure_role(code: str, name: str = None) -> Role:
    role, _ = Role.objects.get_or_create(code=code, defaults={"name": name or code})
    return role

def _ensure_permission(code: str, description: str = "") -> Permission:
    perm, _ = Permission.objects.get_or_create(code=code, defaults={"description": description})
    return perm

def _generate_password() -> str:
    special_chars = "@#$%^&+=!.,?_*"
    length = 10  # you can increase if needed

    while True:
        pw = (
            random.choice(string.ascii_uppercase) +
            random.choice(string.digits) +
            random.choice(special_chars) +
            ''.join(random.choices(string.ascii_letters + string.digits + special_chars, k=length - 3))
        )
        pw = ''.join(random.sample(pw, len(pw)))  # shuffle

        # validation
        if (
            any(c.isupper() for c in pw) and
            any(c.isdigit() for c in pw) and
            any(c in special_chars for c in pw) and
            len(pw) >= 8
        ):
            return pw

def _send_credentials_email(to_email: str, temp_password: str, club_name: str):
    subject = f"Your {club_name} admin account"
    body = (
        f"Hello,\n\n"
        f"An admin account has been created for you for the club \"{club_name}\".\n\n"
        f"Email: {to_email}\n"
        f"Temporary password: {temp_password}\n\n"
        f"Please log in and change your password.\n"
        f"If you did not expect this, contact support.\n"
    )
    send_mail(subject, body, getattr(settings, "DEFAULT_FROM_EMAIL", None), [to_email], fail_silently=False)

class AddOrInviteClubAdminView(APIView):
    """
    POST /api/clubs/add-or-invite-admin/<club_id>/

    - Existing user: assign club_admin (idempotent) + set requested permissions.
    - Non-existing user: ONLY super_admin can create user (no extra profile fields), email creds, then assign club_admin.
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:access"

    def post(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)
        serializer = AddOrInviteClubAdminSerializer(data=request.data, context={"club": club})
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        email = payload["email"].lower()
        requested_permissions = list({str(p).strip() for p in payload.get("permissions", []) if str(p).strip()})
        provided_password = (payload.get("password") or "").strip()

        # find or create
        try:
            user = User.objects.get(email=email)
            user_created = False
            temp_password = None
        except User.DoesNotExist:
            if not _is_super_admin(request.user):
                return Response(
                    {
                        "status": 403,
                        "status_message": False,
                        "message": "Only super admins can create a new user by email from this endpoint.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            user_created = True
            temp_password = provided_password or _generate_password()

        with transaction.atomic():
            if user_created:
                # minimal new user; derive name from email
                full_name_guess = email.split("@")[0].replace(".", " ").title()
                user = User.objects.create_user(
                    email=email,
                    password=temp_password,
                    full_name=full_name_guess or "New Admin",
                )

            # guard: cannot assign super_admin to club_admin
            if UserRole.objects.filter(user=user, role__code="super_admin").exists():
                return Response(
                    {
                        "status": 400,
                        "status_message": False,
                        "message": "Een Super Admin kan niet worden aangesteld als Club Admin.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            club_admin_role = _ensure_role("club_admin", "Club Admin")

            user_role, _ = UserRole.objects.get_or_create(
                user=user, role=club_admin_role, club=club, defaults={"scope": "club"}
            )

            if requested_permissions:
                UserRolePermission.objects.filter(user_role=user_role).delete()
                for code in requested_permissions:
                    perm = _ensure_permission(code)
                    UserRolePermission.objects.create(user_role=user_role, permission=perm)

            if user_created:
                _send_credentials_email(email, temp_password, club.name)

        permissions_now = list(
            UserRolePermission.objects.filter(user_role__user=user, user_role__club=club)
            .values_list("permission__code", flat=True)
        )

        return Response(
            {
                "status": 200,
                "status_message": True,
                "message": ("User created and assigned as club admin." if user_created else "Existing user assigned as club admin."),
                "data": {
                    "club_id": str(club.id),
                    "club_name": club.name,
                    "admin": {
                        **UserListSerializer(user, context={"request": request}).data,
                        "permissions": permissions_now,
                        "was_new_user_created": user_created,
                    },
                },
            },
            status=status.HTTP_200_OK,
        )





class ClubWithAdminsCreateViewnew(APIView):
    """
    POST /api/clubs/create-with-admins/
    Payload:
    {
      "name": "English Club Name",
      "admins": [
        {"email": "admin@example.com", "permissions": ["manage:events", "manage:members"]}
      ]
    }
    Behavior:
      - Creates the club first (name only).
      - For each admin email:
          * If user exists -> (re)assign club_admin and replace permissions.
          * If user missing -> create user (policy-compliant password), email credentials, assign role+permissions.
      - Prevent assigning an existing super_admin as a club_admin.
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]  # only super admins create clubs

    def post(self, request):
        data = request.data.copy()
        serializer = ClubWithAdminsCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        admins = serializer.validated_data["admins"]

        created_user_emails_with_pw = []  # [(email, temp_pw)]
        try:
            with transaction.atomic():
                # 1) Create the club first
                club = Club.objects.create(name=serializer.validated_data["name"])

                # 2) Prepare role
                club_admin_role = _ensure_role("club_admin", "Club Admin")

                # 3) Preload existing users
                emails = [a["email"].lower() for a in admins]
                existing_by_email = {u.email.lower(): u for u in User.objects.filter(email__in=emails)}

                # 4) Create missing users (since only SuperAdmin can call this view)
                for a in admins:
                    email = a["email"].lower()
                    if email not in existing_by_email:
                        temp_pw = _generate_password()
                        full_name_guess = email.split("@")[0].replace(".", " ").title()
                        user = User.objects.create_user(
                            email=email,
                            password=temp_pw,
                            full_name=full_name_guess or "New Admin",
                        )
                        existing_by_email[email] = user
                        created_user_emails_with_pw.append((email, temp_pw))

                # 5) Assign role + replace permissions for everyone
                for a in admins:
                    email = a["email"].lower()
                    perms = a.get("permissions", [])
                    user = existing_by_email[email]

                    # Safety: do not assign global super_admin as club_admin
                    if UserRole.objects.filter(user=user, role__code="super_admin", club__isnull=True).exists():
                        raise serializer.ValidationError(
                            f"Een Super Admin kan niet worden aangesteld als Club Admin"
                        )

                    user_role, _ = UserRole.objects.get_or_create(
                        user=user, role=club_admin_role, club=club, defaults={"scope": "club"}
                    )
                    # replace custom permissions
                    UserRolePermission.objects.filter(user_role=user_role).delete()
                    for code in perms:
                        perm = _ensure_permission(code)
                        UserRolePermission.objects.create(user_role=user_role, permission=perm)

        except serializer.ValidationError as ve:
            return Response({
                "status": 400,
                "status_message": False,
                "message": ve.detail if isinstance(ve.detail, str) else "Validation failed",
                "data": getattr(ve, "detail", None)
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                "status": 500,
                "status_message": False,
                "message": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 6) Send credentials emails AFTER commit (so club and roles exist)
        for email, temp_pw in created_user_emails_with_pw:
            _send_credentials_email(email, temp_pw, club.name)

        # 7) Build response with current admins list
        admin_details = []
        for ur in club.user_roles.filter(role__code="club_admin").select_related("user"):
            perms_now = list(ur.custom_permissions.values_list("permission__code", flat=True))
            admin_details.append({
                **UserListSerializer(ur.user, context={"request": request}).data,
                "permissions": perms_now,
                "was_new_user_created": any(email == ur.user.email for email, _ in created_user_emails_with_pw),
            })

        return Response({
            "status": 201,
            "status_message": True,
            "message": "Club created successfully with admins assigned",
            "data": {
                "club_id": str(club.id),
                "name": club.name,
                "admins": admin_details
            }
        }, status=status.HTTP_201_CREATED)
    

class ClubEditWithAdminsViewnew(APIView):
    """
    PATCH /api/clubs/edit-with-admins/<uuid:club_id>/

    Payload:
    {
      "name": "Books fair",                 # optional
      "admins": [
        {
          "email": "helly@yopmail.com",
          "permissions": ["manage:app","manage:events","manage:access","manage:members","manage:news"]
        },
        {
          "email": "japogad691@fantastu.com",
          "permissions": ["manage:app","manage:events","manage:access","manage:members","manage:news"]
        }
      ]
    }

    - Ignores any extra keys per admin (id, full_name, profile_picture, etc.).
    - Creates missing users (SuperAdmin-only view), emails credentials, assigns club_admin.
    - Replaces permissions for listed admins.
    - Removes any current club_admins not present in payload.
    """
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def patch(self, request, club_id):
        club = get_object_or_404(Club, id=club_id)
        serializer = ClubAdminsEditSerializernew(data=request.data)
        serializer.is_valid(raise_exception=True)

        name = serializer.validated_data.get("name")
        admins = serializer.validated_data["admins"]

        created_users = []
        creds_to_email = []

        try:
            with transaction.atomic():
                # 1) Update club name if provided
                if name and name != club.name:
                    # uniqueness check excluding current club
                    if Club.objects.filter(name=name).exclude(id=club.id).exists():
                        return Response({
                            "status": 400,
                            "status_message": False,
                            "message": "A club with this name already exists."
                        }, status=status.HTTP_400_BAD_REQUEST)
                    club.name = name
                    club.save(update_fields=["name"])

                # 2) Ensure role
                club_admin_role = _ensure_role("club_admin", "Club Admin")

                # 3) Preload existing users by email
                emails = [a["email"].lower() for a in admins]
                existing_by_email = {u.email.lower(): u for u in User.objects.filter(email__in=emails)}

                # 4) Create any missing users (SuperAdmin-only endpoint)
                for a in admins:
                    email = a["email"].lower()
                    if email not in existing_by_email:
                        temp_pw = (a.get("password") or "").strip() or _generate_password()
                        full_name_guess = email.split("@")[0].replace(".", " ").title()
                        user = User.objects.create_user(
                            email=email,
                            password=temp_pw,
                            full_name=full_name_guess or "New Admin",
                        )
                        existing_by_email[email] = user
                        created_users.append(email)
                        creds_to_email.append((email, temp_pw))

                # 5) Remove admins not in incoming list
                incoming_set = set(emails)
                current_admin_urs = list(club.user_roles.filter(role__code="club_admin").select_related("user"))
                for ur in current_admin_urs:
                    if ur.user.email.lower() not in incoming_set:
                        ur.delete()

                # 6) Add/Update admins & replace permissions
                for a in admins:
                    email = a["email"].lower()
                    permissions = list({str(p).strip() for p in a.get("permissions", []) if str(p).strip()})
                    user = existing_by_email[email]

                    # Safety: don't assign global super_admin as club_admin
                    if UserRole.objects.filter(user=user, role__code="super_admin", club__isnull=True).exists():
                        return Response({
                            "status": 400,
                            "status_message": False,
                            "message": f"Een Super Admin kan niet worden aangesteld als Club Admin"
                        }, status=status.HTTP_400_BAD_REQUEST)

                    ur, _ = UserRole.objects.get_or_create(
                        user=user, role=club_admin_role, club=club, defaults={"scope": "club"}
                    )

                    # Replace custom permissions for this user in this club
                    UserRolePermission.objects.filter(user_role=ur).delete()
                    for code in permissions:
                        perm = _ensure_permission(code)
                        UserRolePermission.objects.create(user_role=ur, permission=perm)

        except Exception as e:
            return Response({
                "status": 500,
                "status_message": False,
                "message": str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 7) Email credentials (only for new users) AFTER commit
        for email, temp_pw in creds_to_email:
            _send_credentials_email(email, temp_pw, club.name)

        # 8) Build response
        admins_out = []
        for ur in club.user_roles.filter(role__code="club_admin").select_related("user"):
            perms_now = list(ur.custom_permissions.values_list("permission__code", flat=True))
            admins_out.append({
                **UserListSerializer(ur.user, context={"request": request}).data,
                "permissions": perms_now,
                "was_new_user_created": (ur.user.email.lower() in created_users),
            })

        return Response({
            "status": 200,
            "status_message": True,
            "message": "Club updated successfully with admins saved",
            "data": {
                "club_id": str(club.id),
                "name": club.name,
                "admins": admins_out
            }
        }, status=status.HTTP_200_OK)

def _iso_date_or_none(value):
    if value is None:
        return None
    try:
        return value.isoformat()
    except Exception:
        try:
            return str(value)
        except Exception:
            return None
class AllClubsAggregateView(APIView):
    """
    GET /api/v1/clubs/aggregate-all/
    Returns: an array where each item contains club meta, members (all), companies (all), events (all), news (all)

    Auth: SimpleAPIKeyAuthentication
    Permission: HasScope("read:all")
    """
    # permission_classes = [HasScope("read:all")]
    authentication_classes = []   # avoids DRF global JWT authentication
    permission_classes = []       # we check the key manually in get()

    def get(self, request):
        # 1) find club from token (raises AuthenticationFailed -> 401)
        try:
            club = get_club_from_bearer(request)
        except Exception as e:
            return Response({"detail": str(e)}, status=status.HTTP_401_UNAUTHORIZED)

        # 2) resolve models (adjust app_label/model names if different)
        Event = apps.get_model("events", "Event")
        NewsArticle = apps.get_model("news", "NewsArticle")
        try:
            ProfileSummary = apps.get_model("ai_assistant", "ProfileSummary")
        except Exception:
            ProfileSummary = None

        # 3) build club_meta
        club_meta = {
            "id": str(club.id),
            "name": club.name,
            "description": club.description or "",
            "logo": (request.build_absolute_uri(club.logo.url) if getattr(club, "logo", None) and getattr(club.logo, "url", None) else ""),
            "banner_image": (request.build_absolute_uri(club.banner_image.url) if getattr(club, "banner_image", None) and getattr(club.banner_image, "url", None) else ""),
            "website": club.website or "",
            "contact_email": club.contact_email or "",
            "contact_phone": club.contact_phone or "",
            "address": club.address or "",
            "social_media": {
                "facebook": club.facebook or "",
                "instagram": club.instagram or "",
                "linkedin": club.linkedin or "",
                "tiktok": club.tiktok or "",
            }
        }

        # 4) members for this club
        members_qs = User.objects.filter(club_memberships__club=club).distinct().select_related("profile")
        members_list = []
        for u in members_qs:
            profile = getattr(u, "profile", None)
            members_list.append({
                "id": str(getattr(u, "id")),
                "name": getattr(u, "full_name", "") or "",
                "email": getattr(u, "email", "") or "",
                "job_title": getattr(profile, "job_title", "") if profile else None,
                "company": getattr(profile, "title", None) if profile else None,
                "profile_picture": (request.build_absolute_uri(profile.profile_picture.url) if profile and getattr(profile, "profile_picture", None) and getattr(profile.profile_picture, "url", None) else ""),
                "join_date": _iso_date_or_none(getattr(u, "date_joined", None) or getattr(u, "created_at", None)),
            })

        # 5) events for this club
        events_list = []
        if Event:
            try:
                ev_qs = Event.objects.filter(club=club).order_by("-event_date", "-event_start_time")
            except Exception:
                ev_qs = Event.objects.filter(club_id=club.id).order_by("-event_date", "-event_start_time")
            for ev in ev_qs:
                try:
                    reg_count = ev.registrations.count()
                except Exception:
                    reg_count = 0
                events_list.append({
                    "id": str(getattr(ev, "id", "")),
                    "title": getattr(ev, "title", "") or "",
                    "description": getattr(ev, "description", "") or "",
                    "event_date": _iso_date_or_none(getattr(ev, "event_date", None)),
                    "start_time": (getattr(ev, "event_start_time").isoformat() if getattr(ev, "event_start_time", None) else None),
                    "end_time": (getattr(ev, "event_end_time").isoformat() if getattr(ev, "event_end_time", None) else None),
                    "location": getattr(ev, "location", "") or "",
                    "banner_image": (request.build_absolute_uri(ev.banner_image.url) if getattr(ev, "banner_image", None) and getattr(ev.banner_image, "url", None) else ""),
                    "registration_count": reg_count,
                    "views_count": getattr(ev, "views_count", 0) or 0,
                })

        # 6) news for this club
        news_list = []
        if NewsArticle:
            try:
                news_qs = NewsArticle.objects.filter(club=club).order_by("-publication_date", "-publication_time", "-created_at")
            except Exception:
                news_qs = NewsArticle.objects.filter(club_id=club.id).order_by("-publication_date", "-publication_time", "-created_at")
            for n in news_qs:
                pub_date = getattr(n, "publication_date", None)
                news_list.append({
                    "id": str(getattr(n, "id", "")),
                    "title": getattr(n, "title", "") or "",
                    "content": getattr(n, "content", "") or "",
                    "publication_date": _iso_date_or_none(pub_date),
                    "banner_image": (request.build_absolute_uri(n.banner_image.url) if getattr(n, "banner_image", None) and getattr(n.banner_image, "url", None) else ""),
                    "view_count": getattr(n, "views_count", 0) or 0,
                })

        # 7) global companies (ProfileSummary) - if you want club-specific companies change filter
        companies_list = []
        if ProfileSummary:
            ps_qs = ProfileSummary.objects.all().distinct()
            print(ps_qs)
            for ps in ps_qs:
                name = getattr(ps, "name", None) or getattr(ps, "company", None) or ""
                if name:
                    companies_list.append(name)

        response_data = {
            "club": club_meta,
            "members": {"count": len(members_list), "data": members_list},
            "events": {"count": len(events_list), "data": events_list},
            "news": {"count": len(news_list), "data": news_list},
            "companies": {"count": len(companies_list), "data": companies_list},
        }

        return Response(response_data, status=status.HTTP_200_OK)