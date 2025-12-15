from rest_framework import generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from clubs.models import Club
from events.models import Event, EventRegistration,EventView
from users.pagination import CustomPagination
from users.utils.response import get_message
from .serializers import EventSerializer, EventRegistrationSerializer
from django.db.models import Q
import uuid
from common.utils.response_handler import success_response, error_response
from users.permissions import IsClubOrSuperAdmin, HasPermission, IsSuperAdmin, IsClubAdmin
from django.utils import timezone
import pytz
from datetime import time
from notifications.models import PushNotification
from datetime import datetime, date, time
from django.shortcuts import get_object_or_404
from django.db import models
NL_TZ = pytz.timezone("Europe/Amsterdam")

 
class EventListView(generics.ListAPIView):
    serializer_class = EventSerializer
    pagination_class = CustomPagination
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Event.objects.select_related("club").all().order_by("-event_date")
        qs = [e for e in qs if e.club.event_visibility]

        # Show only published events
        qs = [e for e in qs if e.is_published]

        # Filter by club
        club_id = self.request.query_params.get("clubId")
        if club_id:
            qs = [e for e in qs if str(e.club_id) == club_id]

        # Enhanced search including Dutch fields
        search = self.request.query_params.get("searchTerm", "").strip()
        if search:
            search_lower = search.lower()
            qs = [e for e in qs if (
                search_lower in (e.title or "").lower() or
                search_lower in (e.title_dutch or "").lower() or
                search_lower in (e.description or "").lower() or
                search_lower in (e.description_dutch or "").lower() or
                search_lower in (e.location or "").lower() or
                search_lower in (e.club.name or "").lower()
            )]

        return qs

# class EventDetailView(APIView):
#     """
#     GET /api/event-details/<event_id>/
#     Returns event details by event_id in path.
#     """
#     permission_classes = [permissions.IsAuthenticated]

#     def get(self, request, event_id):
#         try:
#             uuid.UUID(str(event_id))  # validate uuid
#         except Exception:
#             return error_response("Invalid Event ID.",  http_status=status.HTTP_400_BAD_REQUEST)

#         try:
#             event = Event.objects.get(id=event_id)
#         except Event.DoesNotExist:
#             return error_response("Event not found.",http_status=status.HTTP_404_NOT_FOUND)
        
#         Event.objects.filter(id=event_id).update(views_count=models.F('views_count') + 1)
#         event.refresh_from_db()  # Refresh updated count

#         serializer = EventSerializer(event, context={'request': request})
#         return success_response("Event details retrieved successfully.", serializer.data)
class EventDetailView(APIView):
    """
    GET /api/event-details/<event_id>/
    Returns event details by event_id in path.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, event_id):
        try:
            uuid.UUID(str(event_id))  # Validate UUID
        except Exception:
            return error_response("Invalid Event ID.", http_status=status.HTTP_400_BAD_REQUEST)

        try:
            event = Event.objects.get(id=event_id)
        except Event.DoesNotExist:
            return error_response("Event not found.", http_status=status.HTTP_404_NOT_FOUND)

        # Increment view count every time the event is viewed
        event.views_count += 1
        event.save()

        # Check if the user has already viewed the event to track unique visitors
        if not EventView.objects.filter(event=event, user=request.user).exists():
            EventView.objects.create(event=event, user=request.user)

        event.refresh_from_db()  # Refresh to get updated view count

        serializer = EventSerializer(event, context={'request': request})
        return success_response("Event details retrieved successfully.", serializer.data)

class ClubEventListView(APIView):
    """
    GET /api/list-club-events/<club_id>/?page=1&limit=10&searchTerm=<str>&lang=en|nl
    Lists all events of a given club with pagination and language support.
    """
    serializer_class = EventSerializer
    pagination_class = CustomPagination
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, club_id):
        # Validate club_id
        try:
            uuid.UUID(str(club_id))
        except Exception:
            return error_response("Invalid Club ID.", http_status=status.HTTP_400_BAD_REQUEST)

        # Check if club exists
        if not Club.objects.filter(id=club_id).exists():
            return error_response("Club not found.", http_status=status.HTTP_404_NOT_FOUND)

        # Base queryset
        qs = Event.objects.filter(club_id=club_id).order_by("-created_at")

        # Enhanced search including Dutch fields
        search = request.query_params.get("searchTerm")
        if search:
            qs = qs.filter(
                Q(title__icontains=search) |
                Q(title_dutch__icontains=search) |
                Q(description__icontains=search) |
                Q(description_dutch__icontains=search) |
                Q(location__icontains=search)
            )

        # Pagination with context
        paginator = CustomPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = EventSerializer(page, many=True, context={'request': request})

        return paginator.get_paginated_response(serializer.data)

class EventRegistrationCreateView(APIView):
    """
    POST { "event": "<event_uuid>", "member": "<member_uuid>", "attendees_count": <int> }
    Creates a new registration for an event.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        lang = request.user.language or "en"
        serializer = EventRegistrationSerializer(data=request.data,context={"request": request, "lang": lang})
        if serializer.is_valid():
            serializer.save()
            return success_response(
                message=get_message("EVENT_REG_CREATED_SUCCESS", lang),
                data=serializer.data,
                http_status=status.HTTP_201_CREATED
            )
        return error_response(serializer.errors, http_status=status.HTTP_400_BAD_REQUEST)

class EventRegistrationUpdateView(APIView):
    """
    PATCH { "id": "<registration_uuid>", "status": "registered", "attendees_count": 2 }
    Updates an existing event registration.
    """

    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request):
        registration_id = request.data.get("registration_id")

        if not registration_id:
            return error_response("Registration ID is required.", status.HTTP_400_BAD_REQUEST)

        # Validate UUID format
        try:
            uuid.UUID(str(registration_id))
        except ValueError:
            return error_response("Invalid registration ID format.", status.HTTP_400_BAD_REQUEST)

        try:
            registration = EventRegistration.objects.get(id=registration_id)
        except EventRegistration.DoesNotExist:
            return error_response("Event registration not found.", status.HTTP_404_NOT_FOUND)

        # Ensure only the user who created the registration can update it
        if registration.member.user != request.user:
            return error_response("You do not have permission to update this registration.", status.HTTP_403_FORBIDDEN)

        serializer = EventRegistrationSerializer(
            registration, data=request.data, partial=True
        )

        if serializer.is_valid():
            serializer.save()
            return success_response("Event registration updated successfully.", serializer.data)

        return error_response(serializer.errors, status.HTTP_400_BAD_REQUEST)

class EventCancelRegistrationView(APIView):
    """
    PATCH { "registration_id": "<uuid>" }
    Cancels an existing event registration (status -> "cancelled").
    """
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request):
        registration_id = request.data.get("registration_id")

        if not registration_id:
            return error_response("Registration ID is required.", status.HTTP_400_BAD_REQUEST)

        # Validate UUID
        try:
            uuid.UUID(str(registration_id))
        except ValueError:
            return error_response("Invalid registration ID format.", status.HTTP_400_BAD_REQUEST)

        try:
            registration = EventRegistration.objects.get(id=registration_id)
        except EventRegistration.DoesNotExist:
            return error_response("Event registration not found.", status.HTTP_404_NOT_FOUND)

        # Ensure only the user who created the registration can cancel it
        if registration.member.user != request.user:
            return error_response("You do not have permission to cancel this registration.", status.HTTP_403_FORBIDDEN)

        # Update status to cancelled
        registration.status = "cancelled"
        registration.save(update_fields=["status"])

        serializer = EventRegistrationSerializer(registration)
        return success_response("Event registration cancelled successfully.", serializer.data)

class EventCreateView(APIView):
    """
    POST /api/events/create/
    Create a new Event with both English and Dutch fields
    
    Expected payload:
    {
        "club": "<club_uuid>",
        "title": "English Title",
        "title_dutch": "Nederlandse Titel", 
        "description": "English description",
        "description_dutch": "Nederlandse beschrijving",
        ...other fields
    }
    
    Allowed for: club_admin (with manage:events), super_admin
    """

    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:events"

    def post(self, request):
        data = request.data.copy()
        
        # Ensure Dutch fields are included (can be empty)
        if 'title_dutch' not in data:
            data['title_dutch'] = ''
        if 'description_dutch' not in data:
            data['description_dutch'] = ''

        notifications = data.get("notifications")
        notifications_data = []
        import json
        if isinstance(notifications, str):
            try:
                notifications_data = json.loads(notifications)
            except json.JSONDecodeError:
                return Response(
                    {"error": "Invalid notifications JSON"},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        # notifications_data = data.pop("notifications", [])
        serializer = EventSerializer(data=data, context={'request': request})
        if serializer.is_valid():
            event = serializer.save()
            # ✅ create multiple notifications
            created_notifications = []
            for notif in notifications_data:


                try:
                    pub_date_str = notif.get("publication_date")
                    pub_time_str = notif.get("publication_time")
                    
                    # Parse date string to date object
                    if isinstance(pub_date_str, str):
                        pub_date = datetime.strptime(pub_date_str, "%Y-%m-%d").date()
                    else:
                        pub_date = pub_date_str
                    
                    # Parse time string to time object
                    if isinstance(pub_time_str, str):
                        pub_time = datetime.strptime(pub_time_str, "%H:%M").time()
                    else:
                        pub_time = pub_time_str
                    notification = PushNotification.objects.create(
                        title=notif.get("title") or "",
                        title_dutch=notif.get("title_dutch") or "",
                        description=notif.get("description") or "",
                        description_dutch=notif.get("description_dutch") or "",
                        publication_date=pub_date,
                        publication_time=pub_time,
                        notification_type=notif.get("notification_type", "new_event"),
                        club=event.club,
                        created_by=request.user,
                    )
                    approved_members = event.club.members.filter(status="approved")

                    # Filter based on user profile notification settings
                    eligible_user_ids = []
                    for member in approved_members.select_related("user__profile"):
                        user_profile = getattr(member.user, "profile", None)
                        if user_profile:
                            settings = user_profile.push_notification_settings or {}
                            if settings.get("new_events", True):  # Default True if not set
                                eligible_user_ids.append(member.user.id)

                    if eligible_user_ids:
                        notification.users.add(*eligible_user_ids)
                    event.notification.add(notification)
                    created_notifications.append(notification)
                except Exception as e:
                    logger.error(f"Error creating notification: {str(e)}")
                    # Optionally rollback the event creation or continue
                    print(f"Notification creation error: {str(e)}")
            return success_response(
                message="Event created successfully.",
                data={
                    **EventSerializer(event, context={"request": request}).data,
                },
                http_status=status.HTTP_201_CREATED,
            )

        return error_response(serializer.errors, http_status=status.HTTP_400_BAD_REQUEST)


class EventUpdateView(APIView):
    """
    PATCH /api/update-event/<event_id>/
    Updates an existing event with support for both English and Dutch fields
    
    Expected payload (partial update supported):
    {
        "title": "Updated English Title",
        "title_dutch": "Bijgewerkte Nederlandse Titel",
        "description": "Updated English description", 
        "description_dutch": "Bijgewerkte Nederlandse beschrijving",
        ...other fields
    }
    
    Only allowed for super admins and club admins with 'manage:events' permission
    """
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, event_id):
        try:
            uuid.UUID(str(event_id))  # validate uuid
        except Exception:
            return error_response("Invalid event ID.", http_status=status.HTTP_400_BAD_REQUEST)

        try:
            event = Event.objects.get(id=event_id)
        except Event.DoesNotExist:
            return error_response("Event not found.", http_status=status.HTTP_404_NOT_FOUND)

        data = request.data.copy()

        # Handle banner image (skip if existing URL)
        if 'banner_image' in data and isinstance(data['banner_image'], str):
            if data['banner_image'].startswith('/media/') or data['banner_image'].startswith('http'):
                data.pop('banner_image')

        # --- Handle notifications ---
        notifications = data.get("notifications")
        notifications_data = []
        import json
        if isinstance(notifications, str):
            try:
                notifications_data = json.loads(notifications)
            except json.JSONDecodeError:
                return error_response("Invalid notifications JSON.", http_status=status.HTTP_400_BAD_REQUEST)
        elif isinstance(notifications, list):
            notifications_data = notifications

        # Serialize event update
        serializer = EventSerializer(event, data=data, partial=True, context={'request': request})
        if serializer.is_valid():
            event = serializer.save()

            # --- Manage Notifications ---
            existing_ids = []
            for notif in notifications_data:
                notif_id = notif.get("id")
                pub_date_str = notif.get("publication_date")
                pub_time_str = notif.get("publication_time")

                # Parse date and time safely
                pub_date = None
                pub_time = None
                if pub_date_str:
                    pub_date = datetime.strptime(pub_date_str, "%Y-%m-%d").date()
                if pub_time_str:
                    try:
                        pub_time = datetime.strptime(pub_time_str, "%H:%M:%S").time()
                    except ValueError:
                        pub_time = datetime.strptime(pub_time_str, "%H:%M").time()

                if notif_id:
                    # Update existing notification
                    notification = get_object_or_404(PushNotification, pk=notif_id)
                    notification.title = notif.get("title", notification.title)
                    notification.title_dutch = notif.get("title_dutch", notification.title_dutch)
                    notification.description = notif.get("description", notification.description)
                    notification.description_dutch = notif.get("description_dutch", notification.description_dutch)
                    notification.publication_date = pub_date or notification.publication_date
                    notification.publication_time = pub_time or notification.publication_time
                    notification.notification_type = notif.get("notification_type", notification.notification_type)
                    notification.save()
                else:
                    # Create new notification
                    notification = PushNotification.objects.create(
                        title=notif.get("title", ""),
                        title_dutch=notif.get("title_dutch", ""),
                        description=notif.get("description", ""),
                        description_dutch=notif.get("description_dutch", ""),
                        publication_date=pub_date,
                        publication_time=pub_time,
                        notification_type=notif.get("notification_type", "event"),
                        club=event.club,
                        created_by=request.user,
                    )
                    approved_members = event.club.members.filter(status="approved")

                    # Filter based on user profile notification settings
                    eligible_user_ids = []
                    for member in approved_members.select_related("user__profile"):
                        user_profile = getattr(member.user, "profile", None)
                        if user_profile:
                            settings = user_profile.push_notification_settings or {}
                            if settings.get("new_events", True):  # Default True if not set
                                eligible_user_ids.append(member.user.id)

                    if eligible_user_ids:
                        notification.users.add(*eligible_user_ids)
                    event.notification.add(notification)

                existing_ids.append(str(notification.id))

            # Optionally remove notifications not in request
            event.notification.exclude(id__in=existing_ids).delete()

            return success_response(
                message="Event updated successfully.",
                data=EventSerializer(event, context={'request': request}).data,
                http_status=status.HTTP_200_OK
            )

        return error_response(serializer.errors, http_status=status.HTTP_400_BAD_REQUEST)
    

import logging

logger = logging.getLogger(__name__) 

class EventDeleteView(APIView):
    """
    DELETE /api/delete-event/<event_id>/
    Simplified version without get_permissions override
    """
    permission_classes = [permissions.IsAuthenticated]
    required_permission = "manage:events"

    def delete(self, request, event_id):
        try:
            # Validate UUID format
            try:
                uuid.UUID(str(event_id))
            except (ValueError, TypeError):
                return error_response("Invalid event ID.", http_status=status.HTTP_400_BAD_REQUEST)

            # Get the event
            try:
                event = Event.objects.select_related('club').get(id=event_id)
            except Event.DoesNotExist:
                return error_response("Event not found.", http_status=status.HTTP_404_NOT_FOUND)

            # Manual permission check
            user = request.user
            
            # Super admin check
            if user.user_roles.filter(role__code="super_admin").exists():
                pass  # Super admin has access
            else:
                # Club admin check
                try:
                    from users.models import UserRole  # Import here to avoid circular imports
                    user_role = UserRole.objects.get(
                        user=user, 
                        role__code="club_admin", 
                        club_id=event.club.id
                    )
                    
                    # Check if user has manage:events permission
                    role_perms = set(user_role.role.role_permissions.values_list("permission__code", flat=True))
                    custom_perms = set(user_role.custom_permissions.values_list("permission__code", flat=True))
                    
                    permissions_for_check = custom_perms if custom_perms else role_perms
                    
                    if "manage:events" not in permissions_for_check:
                        return error_response(
                            "You do not have permission to delete events.",
                            http_status=status.HTTP_403_FORBIDDEN
                        )
                        
                except UserRole.DoesNotExist:
                    return error_response(
                        "You do not have permission to delete this event.",
                        http_status=status.HTTP_403_FORBIDDEN
                    )

            # Store event title for response message
            event_title = event.title
            
            # Delete the event
            event.delete()
            
            return success_response(
                message=f"Event deleted successfully.",
                data=None,
                http_status=status.HTTP_200_OK
            )
            
        except Exception as e:
            logger.error(f"Error in EventDeleteViewSimple: {str(e)}")
            return error_response(
                "An unexpected error occurred.",
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class DashboardUpcomingEventsView(APIView):
    """
    GET /api/events/dashboard/upcoming/?clubId=<uuid>
    Returns the latest 2 upcoming events for dashboard display.
    
    Query params:
    - clubId (optional): Filter by specific club
    
    Returns:
    - Event title, banner image, event date, event time, club name, club logo
    - Only shows future events (not past events)
    - Maximum 2 events ordered by event_date ascending (closest upcoming first)
    """
    permission_classes = [permissions.IsAuthenticated, IsClubOrSuperAdmin]

    def get(self, request):
        try:
            # Get current datetime in Netherlands timezone
            now_nl = timezone.now().astimezone(NL_TZ)
            current_date = now_nl.date()
            current_time = now_nl.time()

            # Base queryset for upcoming events only
            qs = Event.objects.select_related("club").filter(
                event_date__gte=current_date
            )
            
            # Further filter to exclude events that are today but already passed
            from django.db.models import Q
            qs = qs.filter(
                Q(event_date__gt=current_date) |  # Future dates
                Q(event_date=current_date, event_start_time__gt=current_time)  # Today but future time
            )

            # Filter by club if clubId provided
            club_id = request.query_params.get("clubId")
            if club_id:
                try:
                    uuid.UUID(str(club_id))  # Validate UUID format
                    qs = qs.filter(club_id=club_id)
                except ValueError:
                    return error_response("Invalid Club ID format.", http_status=status.HTTP_400_BAD_REQUEST)

            # Only show published events
            published_events = []
            for event in qs:
                if event.is_published:
                    published_events.append(event)

            # Sort by event date and time (closest upcoming first) and limit to 2
            published_events.sort(key=lambda x: (x.event_date, x.event_start_time or time.min))
            upcoming_events = published_events[:2]

            # Build response data
            events_data = []
            for event in upcoming_events:
                # Helper function to build absolute HTTPS URLs
                def build_https_url(file_field):
                    if file_field:
                        url = file_field.url
                        if request:
                            abs_url = request.build_absolute_uri(url)
                            return abs_url.replace("http://", "https://")
                        return url.replace("http://", "https://")
                    return None

                # Format event data
                event_data = {
                    "id": str(event.id),
                    "title": event.title,
                    "banner_image": build_https_url(event.banner_image),
                    "event_date": event.event_date.isoformat() if event.event_date else None,
                    "event_start_time": event.event_start_time.strftime("%H:%M") if event.event_start_time else None,
                    "event_end_time": event.event_end_time.strftime("%H:%M") if event.event_end_time else None,
                    "club": {
                        "id": str(event.club.id),
                        "name": event.club.name,
                        "logo": build_https_url(event.club.logo)
                    }
                }
                events_data.append(event_data)

            return success_response(
                message="Upcoming events retrieved successfully for dashboard.",
                data=events_data
            )

        except Exception as e:
            logger.error(f"Error in DashboardUpcomingEventsView: {str(e)}")
            return error_response(
                "An unexpected error occurred while fetching upcoming events.",
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )