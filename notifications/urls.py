from django.urls import path
from .views import ClubAdminPushNotificationCreateAPIView, ClubUnreadNotificationStatusAPIView, GeneralNotificationDetailAPIView, GeneralNotificationsFutureListAPIView, PushNotificationCreateAPIView,GeneralNotificationsListAPIView, UserNotificationsListAPIView

urlpatterns = [
    path("superadmin/create/", PushNotificationCreateAPIView.as_view(), name="push-notification-create"),
    path("my-notifications/", UserNotificationsListAPIView.as_view(), name="my-notifications"),
    path("club/<uuid:club_id>/notifications/create/", ClubAdminPushNotificationCreateAPIView.as_view(), name="clubadmin-create-notification"),
    path("superadmin/past/list/", GeneralNotificationsListAPIView.as_view(), name="past-notifications"),
    path("superadmin/notification/<uuid:pk>/", GeneralNotificationDetailAPIView.as_view(), name="general-notification-detail"),
    path("superadmin/future/list/", GeneralNotificationsFutureListAPIView.as_view(), name="future-notifications"),
    # path("notifications/clubadmin/create/", PushNotificationCreateAPIView.as_view(), name="push-notification-create"),
    path('notifications/unread-status/', ClubUnreadNotificationStatusAPIView.as_view(),name="future-notifications"),
]
