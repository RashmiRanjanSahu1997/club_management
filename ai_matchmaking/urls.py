from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import ClubAISettingAPIView, MatchPostViewSet

router = DefaultRouter()
router.register(r"posts", MatchPostViewSet, basename="matchpost")

# urlpatterns = router.urls
urlpatterns = list(router.urls) + [
    path("club_ai_settings/", ClubAISettingAPIView.as_view(), name="club-ai-settings"),
]