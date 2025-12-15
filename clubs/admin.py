# # clubs/admin.py
# from django.contrib import admin
# from .models import Club

# @admin.register(Club)
# class ClubAdmin(admin.ModelAdmin):
#     list_display = ("name", "code", "status", "created_at")
#     search_fields = ("name", "code")
#     list_filter = ("status",)

from django.contrib import admin
from .models import Club, ClubAdminProfile, Member, NotificationTemplate, Notification,AppManagement, UserClubNotificationStatus
from events.models import Event, EventRegistration, EventDateException

@admin.register(Club)
class ClubAdmin(admin.ModelAdmin):
    list_display = ('name', 'visibility', 'contact_email', 'created_at')
    list_filter = ('visibility', 'created_at')
    search_fields = ('name', 'contact_email', 'tags')

# register other models as needed
admin.site.register(ClubAdminProfile)
admin.site.register(Member)
# admin.site.register(EventRegistration)
admin.site.register(NotificationTemplate)
admin.site.register(Notification)
admin.site.register(AppManagement)
admin.site.register(UserClubNotificationStatus)