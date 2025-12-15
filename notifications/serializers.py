from rest_framework import serializers
from .models import PushNotification
import logging

logger = logging.getLogger(__name__)

class PushNotificationSerializer(serializers.ModelSerializer):
    club_name = serializers.CharField(source="club.name", read_only=True)
    club_logo = serializers.ImageField(source="club.logo", read_only=True)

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
            "club_name",
            "club_logo"
        ]

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        request = self.context.get("request")

        # Default: English
        rep["title"] = instance.title
        rep["description"] = instance.description

        try:
            user_language = "en"
            if request and request.user.is_authenticated:
                user_language = getattr(request.user, "language", "en") or "en"

            if user_language == "nl":
                rep["title"] = instance.title_dutch or instance.title
                rep["description"] = instance.description_dutch or instance.description
        except Exception as e:
            logger.error(f"[PushNotificationSerializer] Language switch failed: {e}")

        return rep
