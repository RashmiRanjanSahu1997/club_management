from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from clubs.models import Club
from users.pagination import CustomPagination
from users.utils.i18n import resolve_language
from users.utils.response import get_message
from .models import NewsArticle, NewsView
from .serializers import NewsArticleSerializer
from django.db import models
from users.permissions import IsClubAdmin, IsSuperAdmin, IsClubOrSuperAdmin
from rest_framework.generics import ListAPIView
from django.db.models import Q
from datetime import datetime, time
import logging
from common.utils.response_handler import success_response, error_response
logger = logging.getLogger(__name__)
import pytz
import uuid
from notifications.models import PushNotification
NL_TZ = pytz.timezone("Europe/Amsterdam")

def get_published_articles():
    """
    Helper function to get all published articles in Amsterdam time
    """
    now = timezone.now().astimezone(NL_TZ)
    published_articles = []
    
    try:
        # Get all articles
        all_articles = NewsArticle.objects.select_related('author', 'club').all()
        
        for article in all_articles:
            try:
                if article.is_published:
                    published_articles.append(article.id)
            except Exception as e:
                logger.error(f"Error checking publication status for article {article.id}: {e}")
                continue
        
        return NewsArticle.objects.filter(id__in=published_articles).select_related('author', 'club')
    
    except Exception as e:
        logger.error(f"Error in get_published_articles: {e}")
        return NewsArticle.objects.none()


class NewsListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        """List all published news"""
        try:
            # Get published articles using QuerySet
            qs = get_published_articles().order_by('-created_at')
            
            serializer = NewsArticleSerializer(qs, many=True, context={'request': request})
            return Response({
                "status": status.HTTP_200_OK,
                "message": "News list retrieved successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error in NewsListView: {e}")
            return Response({
                "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "message": "Internal server error",
                "status_message": False
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class NewsListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin | IsClubAdmin]
    required_permission = "manage:news"
    
    def post(self, request):
        """Create news (club admin only)."""
        try:
            data = request.data.copy()
            notifications = data.get("notifications")
            notifications_data=[]
            import json
            if isinstance(notifications, str):
                try:
                    notifications_data = json.loads(notifications)
                except json.JSONDecodeError:
                    return Response(
                        {"error": "Invalid notifications JSON"},
                        status=status.HTTP_400_BAD_REQUEST
                    )
            
            serializer = NewsArticleSerializer(data=request.data, context={'request': request})
            if serializer.is_valid():
                news=serializer.save(author=request.user)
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

                        approved_members = news.club.members.filter(status="approved")

                        # ✅ Filter based on push_notification_settings
                        eligible_user_ids = []
                        for member in approved_members.select_related("user__profile"):
                            user_profile = getattr(member.user, "profile", None)
                            if user_profile:
                                settings = user_profile.push_notification_settings or {}
                                if settings.get("news", True):  # Default True if missing
                                    eligible_user_ids.append(member.user.id)
                        notification = PushNotification.objects.create(
                            title=notif.get("title") or "",
                            title_dutch=notif.get("title_dutch") or "",
                            description=notif.get("description") or "",
                            description_dutch=notif.get("description_dutch") or "",
                            publication_date=pub_date,
                            publication_time=pub_time,
                            notification_type=notif.get("notification_type", "news"),
                            club=news.club,
                            created_by=request.user,
                        )
                        if eligible_user_ids:
                            notification.users.add(*eligible_user_ids)
                        news.notification.add(notification)
                        created_notifications.append(notification)
                    except Exception as e:
                        logger.error(f"Error creating notification: {str(e)}")
                        # Optionally rollback the event creation or continue
                        print(f"Notification creation error: {str(e)}")
                return success_response(
                    message="Event created successfully.",
                    data={
                        **NewsArticleSerializer(news, context={"request": request}).data,

                    },
                    http_status=status.HTTP_201_CREATED,
                )

            return error_response(serializer.errors, http_status=status.HTTP_400_BAD_REQUEST)
            
        except Exception as e:
            logger.error(f"Error in NewsListCreateView: {e}")
            return error_response("Internal server error",
                status.HTTP_500_INTERNAL_SERVER_ERROR
                )


class NewsDetailGetView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        news = get_object_or_404(NewsArticle, pk=pk)


        # Increment views_count
        NewsArticle.objects.filter(pk=pk).update(views_count=models.F("views_count") + 1)
        if not NewsView.objects.filter(news=news, user=request.user).exists():
            NewsView.objects.create(news=news, user=request.user)
        news.refresh_from_db()

        serializer = NewsArticleSerializer(news, context={'request': request})
        return Response({
            "status": status.HTTP_200_OK,
            "message": "News retrieved successfully",
            "status_message": True,
            "data": serializer.data
        }, status=status.HTTP_200_OK)
        

class NewsDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request, pk):
        """Edit news (author/club admin only)."""
    
        news = get_object_or_404(NewsArticle, pk=pk)
        data = request.data.copy()

        # Handle banner image (skip if it’s an existing URL)
        if 'banner_image' in data and isinstance(data['banner_image'], str):
            if data['banner_image'].startswith('/media/') or data['banner_image'].startswith('http'):
                data.pop('banner_image')

        # Handle notifications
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
        elif isinstance(notifications, list):
            notifications_data = notifications

        serializer = NewsArticleSerializer(news, data=data, partial=True)
        if serializer.is_valid():
            news = serializer.save()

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
                        notification_type=notif.get("notification_type", "news"),
                        club=news.club,
                        created_by=request.user,
                    )

                    approved_members = news.club.members.filter(status="approved")

                        # ✅ Filter based on push_notification_settings
                    eligible_user_ids = []
                    for member in approved_members.select_related("user__profile"):
                        user_profile = getattr(member.user, "profile", None)
                        if user_profile:
                            settings = user_profile.push_notification_settings or {}
                            if settings.get("news", True):  # Default True if missing
                                eligible_user_ids.append(member.user.id)
                    if eligible_user_ids:
                        notification.users.add(*eligible_user_ids)
                    news.notification.add(notification)

                existing_ids.append(str(notification.id))

            # Optionally remove notifications not in request
            news.notification.exclude(id__in=existing_ids).delete()

            return Response({
                "status": status.HTTP_200_OK,
                "message": "News updated successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        return error_response(serializer.errors, status.HTTP_400_BAD_REQUEST)
            
        

    def delete(self, request, pk):
        """Delete news (author/club admin with manage:news permission only)."""
        try:
            news = get_object_or_404(NewsArticle.objects.select_related("club"), pk=pk)
            user = request.user

            # ✅ Super admin check
            if user.user_roles.filter(role__code="super_admin").exists():
                pass
            else:
                # ✅ Club admin check
                try:
                    from users.models import UserRole
                    user_role = UserRole.objects.get(
                        user=user,
                        role__code="club_admin",
                        club_id=news.club.id
                    )

                    # Collect permissions
                    role_perms = set(user_role.role.role_permissions.values_list("permission__code", flat=True))
                    custom_perms = set(user_role.custom_permissions.values_list("permission__code", flat=True))
                    permissions_for_check = custom_perms if custom_perms else role_perms

                    if "manage:news" not in permissions_for_check:
                        return error_response(
                            "You do not have permission to delete news.",
                            http_status=status.HTTP_403_FORBIDDEN
                        )

                except UserRole.DoesNotExist:
                    return error_response(
                        "You do not have permission to delete this news article.",
                        http_status=status.HTTP_403_FORBIDDEN
                    )

            # ✅ Store title for response
            news_title = news.title
            news.delete()

            return success_response(
                message=f"News deleted successfully.",
                data=None,
                http_status=status.HTTP_200_OK
            )

        except Exception as e:
            logger.error(f"Error in NewsDetailView.delete: {str(e)}")
            return error_response(
                "An unexpected error occurred.",
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class ClubNewsListView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = CustomPagination

    def get(self, request, club_id):
        """List all news for a specific club (published + unpublished) with optional search"""

        # ✅ Fetch all articles for the club
        qs = NewsArticle.objects.filter(club_id=club_id)

        # 🔒 Hide members-only if user is not staff/admin
        # if not request.user.is_staff:
        #     qs = qs.filter(audience="public")

        # 🔍 Apply search filter if provided
        search_term = request.query_params.get("searchTerm", "").strip()
        if search_term:
            qs = qs.filter(
                Q(title__icontains=search_term) |
                Q(title_dutch__icontains=search_term) |          # NEW
                Q(content__icontains=search_term) |
                Q(content_dutch__icontains=search_term) |        # NEW
                Q(tags__icontains=search_term) |
                Q(author__full_name__icontains=search_term)
            )

        # 🕒 Order by creation date
        qs = qs.order_by('-created_at')

        # 📄 Apply custom pagination
        paginator = self.pagination_class()
        paginated_qs = paginator.paginate_queryset(qs, request, view=self)

        # serializer = NewsArticleSerializer(paginated_qs, many=True)
        serializer = NewsArticleSerializer(paginated_qs, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)
            


class NewsSearchView(APIView):
    """
    News search with manual pagination
    """
    permission_classes = [IsAuthenticated]
    pagination_class = CustomPagination
    
    def get(self, request):
        try:
            lang = resolve_language(request)
            search_term = request.query_params.get("searchTerm", "").strip()
            club_id = request.query_params.get("clubId")

            # Base queryset
            qs = get_published_articles()

            # Ensure queryset
            if not hasattr(qs, "filter"):
                return error_response("Invalid article source", status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Filter by club + visibility
            if club_id:
                club = Club.objects.filter(id=club_id).first()
                if not club or not club.news_visibility:
                    qs = qs.none()
                else:
                    qs = qs.filter(club_id=club_id)
            else:
                hidden_clubs = Club.objects.filter(news_visibility=False).values_list("id", flat=True)
                qs = qs.exclude(club_id__in=hidden_clubs)

            # Search
            if search_term:
                qs = qs.filter(
                    Q(title__icontains=search_term) |
                    Q(title_dutch__icontains=search_term) |
                    Q(content__icontains=search_term) |
                    Q(content_dutch__icontains=search_term) |
                    Q(tags__icontains=search_term) |
                    Q(author__full_name__icontains=search_term)
                )

            qs = qs.order_by("-created_at")

            # PAGINATION ✔
            paginator = self.pagination_class()
            paginated_qs = paginator.paginate_queryset(qs, request, view=self)

            serializer = NewsArticleSerializer(
                paginated_qs,
                many=True,
                context={"request": request, "lang": lang},
            )

            return paginator.get_paginated_response(serializer.data)

        except Exception as e:
            logger.exception("News list error: %s", e)
            return error_response("Internal server error", status.HTTP_500_INTERNAL_SERVER_ERROR)
        
class DashboardLatestNewsView(APIView):
    """
    GET /api/news/dashboard/latest/?clubId=<uuid>
    Returns the latest 2 news articles for dashboard display.
    
    Query params:
    - clubId (optional): Filter by specific club
    
    Returns:
    - News title, banner image, publication date, publication time, club name, club logo
    - Shows latest created news regardless of publication status
    - Maximum 2 news articles ordered by created_at descending (most recent first)
    """
    permission_classes = [permissions.IsAuthenticated, IsClubOrSuperAdmin]

    def get(self, request):
        try:
            # Base queryset - get all news regardless of publication status
            qs = NewsArticle.objects.select_related("club", "author").all()

            # Filter by club if clubId provided
            club_id = request.query_params.get("clubId")
            if club_id:
                try:
                    uuid.UUID(str(club_id))  # Validate UUID format
                    qs = qs.filter(club_id=club_id)
                except ValueError:
                    return error_response("Invalid Club ID format.", http_status=status.HTTP_400_BAD_REQUEST)

            # Order by creation date (most recent first) and limit to 2
            latest_news = qs.order_by("-created_at")[:2]

            # Build response data
            news_data = []
            for news in latest_news:
                # Helper function to build absolute HTTPS URLs
                def build_https_url(file_field):
                    if file_field:
                        url = file_field.url
                        if request:
                            abs_url = request.build_absolute_uri(url)
                            return abs_url.replace("http://", "https://")
                        return url.replace("http://", "https://")
                    return None

                # Format publication date and time
                pub_date = None
                pub_time = None
                
                if news.publication_date:
                    pub_date = news.publication_date.isoformat()
                    
                if news.publication_time:
                    pub_time = news.publication_time.strftime("%H:%M")

                # Format news data
                news_item = {
                    "id": str(news.id),
                    "title": news.title,
                    "banner_image": build_https_url(news.banner_image),
                    "publication_date": pub_date,
                    "publication_time": pub_time,
                    "created_at": news.created_at.isoformat(),
                    "is_published": news.is_published,
                    "club": {
                        "id": str(news.club.id),
                        "name": news.club.name,
                        "logo": build_https_url(news.club.logo)
                    }
                }
                news_data.append(news_item)

            return success_response(
                message="Latest news retrieved successfully for dashboard.",
                data=news_data
            )

        except Exception as e:
            logger.error(f"Error in DashboardLatestNewsView: {str(e)}")
            return error_response(
                "An unexpected error occurred while fetching latest news.",
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )