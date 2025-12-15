from rest_framework import serializers
from events.models import Event, EventRegistration
from django.db import models
from datetime import time
from datetime import timedelta
from django.db.models import Q
from users.models import UserDetails
import logging
from django.utils import timezone
from datetime import timedelta
from users.utils.response import get_message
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
class EventSerializer(serializers.ModelSerializer):
    club_name = serializers.CharField(source="club.name", read_only=True)
    total_registrations = serializers.IntegerField(read_only=True)
    club_logo = serializers.SerializerMethodField()
    is_registered = serializers.SerializerMethodField()
    publish_at = serializers.SerializerMethodField()
    notifications = PushNotificationSerializer(source="notification", many=True, read_only=True)
    unique_visitors_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Event
        fields = [
            "id",
            "club",
            "club_name",
            "title",
            "description",
            "title_dutch",
            "description_dutch", 
            "location",
            "banner_image",
            "max_attendees",
            "total_registrations",
            "created_at",
            "updated_at",
            "event_date",        
            "event_start_time",
            "event_end_time",         
            "publication_date",   
            "publication_time",
            "club_logo",
            "is_registered",
            "publish_at",
            "notifications",
            "views_count",
            "unique_visitors_count",
        ]

    def get_unique_visitors_count(self, obj):
        """
        Return number of unique users who viewed this event in the last 30 days.
        Falls back to total unique visitors if any error occurs.
        """
        try:
            cutoff = timezone.now() - timedelta(days=30)
            qs = obj.event_views.filter(viewed_at__gte=cutoff)
            # count distinct users who viewed since cutoff
            count = qs.values("user").distinct().count()
            return count
        except Exception:
            # Fallback to model property (total unique visitors)
            try:
                return obj.unique_visitors_count
            except Exception:
                return 0
            
    def get_publish_at(self, obj):
        """Get publication datetime as ISO string"""
        pub_dt = obj.publish_at
        if pub_dt:
            return pub_dt.isoformat()
        return None
    
    def get_is_registered(self, obj):
        request = self.context.get("request")
        if not request or not getattr(request, "user", None) or not request.user.is_authenticated:
            return False

        return obj.registrations.filter(member__user=request.user).exists()
    
    def get_club_logo(self, obj):
        """
        Return absolute https URL for the club logo if present
        """
        if not obj.club or not getattr(obj.club, "logo", None):
            return None

        request = self.context.get("request")
        url = obj.club.logo.url

        if request:
            abs_url = request.build_absolute_uri(url)
            return abs_url.replace("http://", "https://")
        return url.replace("http://", "https://")
    
    def validate_banner_image(self, value):
        """
        Handle banner_image field validation for updates.
        If a string URL is provided (indicating no change), return None to skip updating.
        """
        if isinstance(value, str):
            return None
        return value

    def validate(self, data):
        pub_date = data.get("publication_date")
        pub_time = data.get("publication_time")
        ev_date = data.get("event_date")
        ev_start_time = data.get("event_start_time")
        ev_end_time = data.get("event_end_time")
        club = data.get("club") or getattr(self.instance, "club", None)
        location = data.get("location") or getattr(self.instance, "location", None)

        # Rule 1: publication before event
        if pub_date and pub_time and ev_date and ev_start_time:
            from datetime import datetime
            pub_dt = datetime.combine(pub_date, pub_time)
            ev_dt = datetime.combine(ev_date, ev_start_time)
            if pub_dt >= ev_dt:
                raise serializers.ValidationError(
                    "Publication date/time must be before event start time."
                )

        # 2. Conflict detection
        if club and ev_date and ev_start_time and ev_end_time and location:
            conflict_qs = Event.objects.filter(
                club=club,
                event_date=ev_date,
                location__iexact=location
            ).exclude(id=getattr(self.instance, "id", None)).filter(
                Q(event_start_time__lt=ev_end_time) &
                Q(event_end_time__gt=ev_start_time)
            )

            if conflict_qs.exists():
                # ---- Check slots for the same day ----
                def get_available_slots(check_date):
                    same_day_events = Event.objects.filter(
                        club=club,
                        event_date=check_date,
                        location__iexact=location
                    ).exclude(id=getattr(self.instance, "id", None)).order_by("event_start_time")

                    day_start = timedelta(hours=0)
                    day_end = timedelta(hours=23, minutes=59)

                    free_slots = []
                    last_end = day_start
                    for e in same_day_events:
                        start_td = timedelta(
                            hours=e.event_start_time.hour, minutes=e.event_start_time.minute
                        )
                        end_td = timedelta(
                            hours=e.event_end_time.hour, minutes=e.event_end_time.minute
                        )
                        if start_td > last_end:
                            free_slots.append((last_end, start_td))
                        last_end = max(last_end, end_td)

                    if last_end < day_end:
                        free_slots.append((last_end, day_end))
                    return free_slots

                # Try current day
                free_slots = get_available_slots(ev_date)
                if free_slots:
                    slot_str = ", ".join(
                        [f"{str(s)[:-3]} - {str(e)[:-3]}" for s, e in free_slots]
                    )
                    conflict_titles = [e.title for e in conflict_qs]
                    raise serializers.ValidationError(
                            f"Conflict gedetecteerd: Een ander evenement ({', '.join(conflict_titles)}) "
                            f"is al gepland op deze locatie tijdens deze tijd. "
                            f"Beschikbare tijdsloten op {ev_date}: {slot_str}."
                        )

                # If fully booked, check the next day until a free slot is found
                next_date = ev_date + timedelta(days=1)
                while True:
                    free_slots = get_available_slots(next_date)
                    if free_slots:
                        slot_str = ", ".join(
                            [f"{str(s)[:-3]} - {str(e)[:-3]}" for s, e in free_slots]
                        )
                        conflict_titles = [e.title for e in conflict_qs]
                        raise serializers.ValidationError(
                            f"Conflict gedetecteerd: Een ander evenement ({', '.join(conflict_titles)}) "
                            f"is al gepland op deze locatie tijdens deze tijd. "
                            f"Volgende beschikbare tijdsloten op {next_date}: {slot_str}."
                        )
                    next_date += timedelta(days=1)

        return data

    def update(self, instance, validated_data):
        """
        Custom update method to handle banner_image properly
        """
        banner_image = validated_data.pop('banner_image', 'keep_current')
        
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        
        if banner_image != 'keep_current' and banner_image is not None:
            instance.banner_image = banner_image
        
        instance.save()
        return instance
    
    def to_representation(self, instance):
        request = self.context.get("request")
        rep = super().to_representation(instance)

        # Default values
        rep["title"] = instance.title
        rep["description"] = instance.description

        try:
            # Default language
            user_language = "en"

            if request and request.user.is_authenticated:
                # request.user itself has "language"
                user_language = getattr(request.user, "language", "en") or "en"

            # Apply language switch
            if user_language == "nl":
                rep["title"] = instance.title_dutch or instance.title
                rep["description"] = instance.description_dutch or instance.description

        except Exception as e:
            logger.error(f"[EventSerializer] Language handling failed: {e}")

        # Fix banner_image URL
        try:
            if rep.get("banner_image"):
                if request:
                    abs_url = request.build_absolute_uri(instance.banner_image.url)
                    rep["banner_image"] = abs_url.replace("http://", "https://")
                else:
                    rep["banner_image"] = instance.banner_image.url.replace("http://", "https://")
        except Exception as e:
            logger.error(f"[EventSerializer] Banner image handling failed: {e}")

        return rep


    
class EventRegistrationSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source="event.title", read_only=True)
    member_email = serializers.CharField(source="member.user.email", read_only=True)

    class Meta:
        model = EventRegistration
        fields = [
            "id",
            "event",
            "event_title",
            "member",
            "member_email",
            "registered_at",
            "status",
            "attendees_count",
        ]

    def validate(self, data):
        event = data.get("event") or (self.instance.event if self.instance else None)
        member = data.get("member") or (self.instance.member if self.instance else None)
        attendees_count = data.get(
            "attendees_count", 
            self.instance.attendees_count if self.instance else 1
        )
        lang = self.context.get("lang")
        # Check member status
        if member and member.status != "approved":
            raise serializers.ValidationError(
                {"member": "Only approved members can register/update events."}
            )

        # Check club alignment
        if event and member and event.club != member.club:
            raise serializers.ValidationError(
                {"member": "Only joined members can register/update events."}
            )

        # Check event capacity
        if event and event.max_attendees:
            existing_attendees = EventRegistration.objects.filter(event=event).exclude(
                id=self.instance.id if self.instance else None
            ).aggregate(total=models.Sum("attendees_count"))["total"] or 0

            if existing_attendees + attendees_count > event.max_attendees:
                remaining = event.max_attendees - existing_attendees
                msg = get_message("NOT_ENOUGH_SPOTS", lang).format(remaining=remaining)
                raise serializers.ValidationError(
                    {"attendees_count": msg}
                )
                # raise serializers.ValidationError(
                #     {"attendees_count": f"Not enough spots available. Only {event.max_attendees - existing_attendees} left."}
                # )

        return data

    def update(self, instance, validated_data):
        """
        Restrict update: Only `status` and `attendees_count` can be updated.
        Raise error if other fields are passed.
        """
        allowed_fields = {"attendees_count"}

        # Check for disallowed fields
        disallowed_fields = set(validated_data.keys()) - allowed_fields
        if disallowed_fields:
            raise serializers.ValidationError(
                {field: f"{field} cannot be updated." for field in disallowed_fields}
            )
        # Update only allowed fields
        for attr, value in validated_data.items():
            if attr in allowed_fields:
                setattr(instance, attr, value)

        instance.save()
        return instance
