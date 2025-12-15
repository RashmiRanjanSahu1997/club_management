from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from django.utils.timezone import now
from django.conf import settings

from clubs.models import UserClubNotificationStatus
from .serializers import PushNotificationSerializer
from users.pagination import CustomPagination
# from .firebase_config import send_push_notification
from users.models import UserDetails, UserProfile
# notifications/views.py
from .models import PushNotification
from django.shortcuts import get_object_or_404
from rest_framework.pagination import PageNumberPagination
from django.db.models import Q
from django.db import models


class PushNotificationCreateAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if request.user.user_type != "super_admin":
            return Response({"message": "Permission denied.","status_message": False,"status": status.HTTP_400_BAD_REQUEST}, status=status.HTTP_400_BAD_REQUEST)

        serializer = PushNotificationSerializer(data=request.data)
        if serializer.is_valid():
            notification = serializer.save(created_by=request.user)

            # Get all users
            users = UserDetails.objects.filter(user_type="user")
            for user in users:
                
                notification.users.add(user)

                    # 🔔 (Optional) Send push here

            return Response({
                "status": status.HTTP_201_CREATED,
                "message": "Notification Created successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": "Errors",
            "status_message": False,
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


class ClubAdminPushNotificationCreateAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, club_id):
        try:
            club_admin_profile = request.user.club_admin_profile
        except:
            return Response({"message": "You are not a club admin.","status_message": False,"status": status.HTTP_400_BAD_REQUEST}, status=status.HTTP_400_BAD_REQUEST)

        if club_admin_profile.club.id != club_id:
            return Response({"message": "You are not an admin of this club.","status": status.HTTP_400_BAD_REQUEST,"status_message": False}, status=status.HTTP_400_BAD_REQUEST)
    
        serializer = PushNotificationSerializer(data=request.data)
        if serializer.is_valid():
            notification = serializer.save(
                created_by=request.user,
                club=club_admin_profile.club
            )
            
            # Add approved members automatically
            members = club_admin_profile.club.members.filter(status="approved").select_related("user")
            for member in members:
                user = member.user
                try:
                    profile = user.profile
                except UserProfile.DoesNotExist:
                    continue

                if profile.push_notification_settings.get(notification.notification_type, False):
                    notification.users.add(user)

                    # 🔔 (Optional) Send push here

            return Response({
                "status": status.HTTP_201_CREATED,
                "message": "Notification Created successfully",
                "status_message": True,
                "data": serializer.data
            }, status=status.HTTP_200_OK)

        return Response({
            "status": status.HTTP_400_BAD_REQUEST,
            "message": "Error",
            "status_message": False,
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)
    

class CompanyUserPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "limit"
    page_query_param = "page"
    max_page_size = 100

    def get_paginated_response(self, data):
        total = self.page.paginator.count
        page_num = self.page.number
        total_pages = self.page.paginator.num_pages
        current_limit = self.get_page_size(self.request) or self.page.paginator.per_page
        next_page = page_num + 1 if self.page.has_next() else None
        previous_page = page_num - 1 if self.page.has_previous() else None

        return Response({
            "status": 200,
            "message": "Companies retrieved successfully",
            "status_message": True,
            "data": data,
            "pagination": {
                "total": total,
                "page": page_num,
                "limit": current_limit,
                "totalPages": total_pages,
                "nextPage": next_page,
                "previousPage": previous_page,
            }
        })
class UserNotificationsListAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    # pagination_class=CustomPagination

    def get(self, request):
        club_id = request.query_params.get("club")  # get club ID from query params
        notifications = request.user.user_notifications.filter(is_sent=True)

        if club_id:
            # Filter for notifications belonging to this club OR general ones
            notifications = notifications.filter(
                models.Q(club_id=club_id) | models.Q(notification_type="general")
            )

        notifications = notifications.order_by("-publication_date", "-publication_time")
        if club_id:
            from clubs.models import UserClubNotificationStatus
            
            UserClubNotificationStatus.objects.filter(
                user=request.user,
                club_id=club_id
            ).update(has_unread=False)
        serializer = PushNotificationSerializer(notifications, many=True, context={"request": request})
        # request.user.new_notification = False
        # request.user.save(update_fields=["new_notification"])
        return Response({
            "status": status.HTTP_200_OK,
            "message": "Fetched successfully",
            "status_message": True,
            "data": serializer.data
        }, status=status.HTTP_200_OK)


class GeneralNotificationsListAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]


    def get(self, request):


        sent_qs = PushNotification.objects.filter(is_sent=True,notification_type="general").order_by("-publication_date", "-publication_time")


        paginator = CompanyUserPagination()

        # ✅ Paginate sent notifications
        sent_page = paginator.paginate_queryset(sent_qs, request)
        serializer_sent = PushNotificationSerializer(sent_page, many=True)
        sent_paginated = paginator.get_paginated_response(serializer_sent.data).data



        return Response(sent_paginated, status=status.HTTP_200_OK)
    


class GeneralNotificationsFutureListAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        future_qs = PushNotification.objects.filter(is_sent=False,notification_type="general").order_by("-publication_date", "-publication_time")


        future_paginator = CompanyUserPagination()
        future_page = future_paginator.paginate_queryset(future_qs, request)
        serializer_future = PushNotificationSerializer(future_page, many=True)
        future_paginated = future_paginator.get_paginated_response(serializer_future.data).data

        return Response(
             future_paginated, status=status.HTTP_200_OK)
    
class GeneralNotificationDetailAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self, pk):
        return get_object_or_404(PushNotification, pk=pk)
    
    def get(self, request, pk):
        # if request.user.user_type != "super_admin":
        #     return Response(
        #         {
        #             "message": "Permission denied.",
        #             "status_message": False,
        #             "status": status.HTTP_400_BAD_REQUEST
        #         },
        #         status=status.HTTP_400_BAD_REQUEST
        #     )

        notification = self.get_object(pk)
        serializer = PushNotificationSerializer(notification)
        return Response(
            {
                "status": status.HTTP_200_OK,
                "message": "Notification fetched successfully.",
                "status_message": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )


    def patch(self, request, pk):
        if request.user.user_type != "super_admin":
            return Response({"message": "Permission denied.","status_message": False,"status": status.HTTP_400_BAD_REQUEST}, status=status.HTTP_400_BAD_REQUEST)


        notification = self.get_object(pk)
        serializer = PushNotificationSerializer(notification, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            
            return Response(
                {
                    "status": status.HTTP_200_OK,
                    "message": "notification updated  successfully.",
                    "status_message": True,
                    "data": serializer.data
                },
                status=status.HTTP_200_OK
            )
        return Response(
            {
                "status": status.HTTP_400_BAD_REQUEST,
                "message": serializer.errors,
                "status_message": False,
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    def delete(self, request, pk):
        if request.user.user_type != "super_admin":
            return Response({"message": "Permission denied.","status_message": False,"status": status.HTTP_400_BAD_REQUEST}, status=status.HTTP_400_BAD_REQUEST)

        notification = self.get_object(pk)
        notification.delete()
        return Response({"message": "Notification deleted successfully","status_message": True,"status":status.HTTP_200_OK}, status=status.HTTP_200_OK)
    

class ClubUnreadNotificationStatusAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        club_id = request.query_params.get("club")

        if not club_id:
            return Response({
                "status": 400,
                "status_message": False,
                "message": "club parameter is required"
            }, status=status.HTTP_400_BAD_REQUEST)

        unread = UserClubNotificationStatus.objects.filter(
            user=request.user, club_id=club_id, has_unread=True
        ).exists()

        return Response({
            "status": 200,
            "status_message": True,
            "message": "Success",
            "data": {
                "club_id": club_id,
                "has_unread": unread
            }
        }, status=status.HTTP_200_OK)
