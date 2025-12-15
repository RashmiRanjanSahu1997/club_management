from rest_framework import serializers
from .models import NewsArticle
from django.utils import timezone
from datetime import timedelta
import logging
logger = logging.getLogger(__name__)
from notifications.models import PushNotification
class PushNotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PushNotification
        fields = [
            "id",
            "title",
            "title_dutch",
            "description",
            "description_dutch",
            "publication_date",
            "publication_time",
            "notification_type",
            "club",
            "is_sent",
        ]
class NewsArticleSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    publish_at = serializers.SerializerMethodField()
    is_published = serializers.ReadOnlyField()
    club_name = serializers.CharField(source="club.name", read_only=True)
    notifications = PushNotificationSerializer(source="notification", many=True, read_only=True)
    club_logo = serializers.SerializerMethodField()
    unique_visitors_count = serializers.SerializerMethodField()
    
    class Meta:
        model = NewsArticle
        fields = [
            "id", "club", "author", "author_name",
            "title", "content", "tags", "banner_image","title_dutch", "content_dutch",
            "audience", "publish_at", "is_published",
            "created_at", "updated_at", "views_count", 
            "publication_date", "publication_time","club_logo","club_name","notifications","unique_visitors_count",
        ]
        read_only_fields = ["author", "created_at", "updated_at", "views_count"]

    def get_unique_visitors_count(self, obj):
        """
        Return unique visitors in the last 30 days.
        This method does not require any change in views.
        """
        try:
            cutoff = timezone.now() - timedelta(days=30)
            # Use related_name 'news_views' on NewsView to filter
            qs = obj.news_views.filter(viewed_at__gte=cutoff)
            count = qs.values("user").distinct().count()
            return count
        except Exception:
            # safe fallback to total unique visitors (existing property)
            try:
                return obj.unique_visitors_count
            except Exception:
                return 0


    def get_author_name(self, obj):
        """Safely get author name"""
        if obj.author and hasattr(obj.author, 'full_name'):
            return obj.author.full_name
        elif obj.author:
            return str(obj.author)
        return "Unknown Author"

    def get_publish_at(self, obj):
        """Get publication datetime as ISO string"""
        pub_dt = obj.publication_datetime
        if pub_dt:
            return pub_dt.isoformat()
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
    
    def to_representation(self, instance):
        """
        Return title/content localized to request.user.language while keeping the keys
        'title' and 'content'. Also convert banner_image to https absolute URL.
        """
        request = self.context.get("request")
        rep = super().to_representation(instance)

        # Localize title/content by user language; request.user has 'language'
        try:
            user_lang = "en"
            if request and getattr(request, "user", None) and request.user.is_authenticated:
                user_lang = getattr(request.user, "language", "en") or "en"

            if user_lang == "nl":
                rep["title"] = instance.title_dutch or instance.title
                rep["content"] = instance.content_dutch or instance.content
            else:
                rep["title"] = instance.title
                rep["content"] = instance.content
        except Exception as e:
            logger.error(f"[NewsArticleSerializer] language handling failed: {e}")
            # safe fallback
            rep["title"] = instance.title
            rep["content"] = instance.content

        #  Banner image absolute https
        try:
            if instance.banner_image:
                url = instance.banner_image.url
                if request:
                    url = request.build_absolute_uri(url)
                rep["banner_image"] = url.replace("http://", "https://")
            else:
                rep["banner_image"] = None
        except Exception as e:
            logger.error(f"[NewsArticleSerializer] banner handling failed: {e}")

        return rep