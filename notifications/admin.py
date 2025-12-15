from django.contrib import admin
from .models import PushNotification

@admin.register(PushNotification)
class PushNotificationAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "notification_type",
        "publication_date",
        "publication_time",
        "is_sent",
        "created_by",
    )
    list_filter = ("notification_type", "is_sent", "publication_date")
    search_fields = ("title", "description", "created_by__email")
    ordering = ("-publication_date", "-publication_time")
