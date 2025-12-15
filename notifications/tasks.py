from celery import shared_task
from django.utils import timezone
from datetime import timedelta
import pytz
import logging

from users.models import UserDetails
from .models import PushNotification
from .firebase_config import send_push_notification
from django.conf import settings

logger = logging.getLogger(__name__)
NL_TZ = pytz.timezone("Europe/Amsterdam")


@shared_task
def send_scheduled_notifications():
    """Celery task to send scheduled notifications"""
    now_nl = timezone.now().astimezone(NL_TZ)
    time_window_start = now_nl - timedelta(minutes=5)
    
    due_notifications = PushNotification.objects.filter(
        is_sent=False,
        publication_date__lte=now_nl.date(),
    )
    
    sent_count = 0
    for notification in due_notifications:
        notification_dt = notification.publication_datetime
        
        # Check if notification is due to be sent
        if notification_dt <= now_nl and notification_dt >= time_window_start:
            try:
                success = send_notification_to_users(notification)
                if success:
                    notification.is_sent = True
                    notification.save(update_fields=['is_sent'])
                    sent_count += 1
                    logger.info(f"Sent notification: {notification.title} (ID: {notification.id})")
            except Exception as e:
                logger.error(f"Failed to send notification {notification.id}: {str(e)}")
    
    logger.info(f"Scheduled notification task completed. Sent: {sent_count}")
    return sent_count


def send_notification_to_users(notification):
    """
    Send push notification to users with language support
    Returns True if at least one notification was sent successfully
    """
    # Get all users for this notification
    all_users = notification.users.all()
    
    if not all_users.exists():
        logger.warning(f"No users assigned to notification {notification.id}")
        return False
    
    # Filter users with FCM tokens - accessing from UserDetails model
    users_with_tokens = []
    for user in all_users:
        try:
            # FCM token is in UserDetails model
            if hasattr(user, 'fcm_token') and user.fcm_token:
                if user.fcm_token.strip():
                    users_with_tokens.append(user)
                    
        except Exception as e:
            logger.warning(f"Error checking FCM token for user {user.id}: {str(e)}")
    
    if not users_with_tokens:
        logger.warning(f"No users with FCM tokens for notification {notification.id}")
        return False
    user_ids = [u.id for u in users_with_tokens]
    # UserDetails.objects.filter(id__in=user_ids).update(new_notification=True)
    from clubs.models import UserClubNotificationStatus  # adjust path if needed
    club = notification.club  
    if club:
        for user in users_with_tokens:
            UserClubNotificationStatus.objects.update_or_create(
                user=user,
                club=club,
                defaults={"has_unread": True}
            )
    logger.info(f"Found {len(users_with_tokens)} users with FCM tokens")
    
    # Group users by language preference
    english_tokens = []
    dutch_tokens = []
    
    for user in users_with_tokens:
        try:
            # Get FCM token from UserDetails
            token = user.fcm_token
            
            if not token:
                continue
            
            # Get language preference from UserDetails (not profile)
            language = getattr(user, 'language', 'en') or 'en'
            
            if language == 'nl':
                dutch_tokens.append(token)
            else:
                english_tokens.append(token)
                
        except Exception as e:
            logger.warning(f"Error processing user {user.id}: {str(e)}")
    
    total_success = 0
    
    # Build base payload depending on notification type
    def build_notification_data(lang="en"):
        data = {
            "notification_id": str(notification.id),
            "notification_type": notification.notification_type,
        }
        if notification.club:
            data["club_id"] = str(notification.club.id)
            data["club_name"] = notification.club.name

        # Only include club data for club-based notifications
        if notification.notification_type in ["event_reminder", "new_event", "news", "new_member"] and notification.club:
            club = notification.club
            try:
                if club.logo and hasattr(club.logo, "url"):
                    logo_url = club.logo.url
                    if not logo_url.startswith("http"):
                        backend_url = getattr(settings, "BACKEND_URL", "").rstrip("/")
                        logo_url = f"{backend_url}{logo_url}"
                    # Ensure HTTPS
                    logo_url = logo_url.replace("http://", "https://")
                    data["club_logo"] = logo_url
                else:
                    data["club_logo"] = ""
            except Exception as e:
                logger.warning(f"Error generating club logo URL: {str(e)}")
                data["club_logo"] = ""

            # Add primary color
            data["primary_color"] = club.primary_color or "#000000"
            data["secondary_color"] = club.secondary_color or "#000000"

        return data

    # English notifications
    if english_tokens:
        try:
            notification_data = build_notification_data(lang="en")
            success_count = send_push_notification(
                english_tokens,
                notification.title,
                notification.description,
                data=notification_data,
            )
            total_success += success_count
            logger.info(f"Sent {success_count}/{len(english_tokens)} English notifications")
        except Exception as e:
            logger.error(f"Error sending English notifications: {str(e)}")

    # Dutch notifications
    if dutch_tokens:
        try:
            notification_data = build_notification_data(lang="nl")
            success_count = send_push_notification(
                dutch_tokens,
                notification.title_dutch,
                notification.description_dutch,
                data=notification_data,
            )
            total_success += success_count
            logger.info(f"Sent {success_count}/{len(dutch_tokens)} Dutch notifications")
        except Exception as e:
            logger.error(f"Error sending Dutch notifications: {str(e)}")

    return total_success > 0


@shared_task
def send_immediate_notification(notification_id):
    """
    Send a notification immediately (useful for testing or manual triggers)
    """
    try:
        notification = PushNotification.objects.get(id=notification_id)
        success = send_notification_to_users(notification)
        
        if success:
            notification.is_sent = True
            notification.save(update_fields=['is_sent'])
            logger.info(f"Immediately sent notification {notification_id}")
            return True
        return False
        
    except PushNotification.DoesNotExist:
        logger.error(f"Notification {notification_id} not found")
        return False
    except Exception as e:
        logger.error(f"Error sending immediate notification {notification_id}: {str(e)}")
        return False
    
@shared_task
def send_new_member_notification(member_id):
    """
    Send notification to club members when a new member is approved
    Only sends to users who have "new_member_joined": True in their settings
    """
    try:
        from clubs.models import Member
        
        # Get the newly approved member
        new_member = Member.objects.select_related('user', 'club').get(id=member_id)
        
        if new_member.status != 'approved':
            logger.warning(f"Member {member_id} is not approved, skipping notification")
            return 0
        
        club = new_member.club

        # Get all approved members of the same club (excluding the new member)
        club_members = Member.objects.filter(
            club=new_member.club,
            status='approved'
        ).exclude(id=new_member.id).select_related('user')
        
        if not club_members.exists():
            logger.info(f"No existing members in club {new_member.club.name} to notify")
            return 0
        
        # Filter members who:
        # 1. Have FCM tokens (from UserDetails)
        # 2. Have "new_member_joined" enabled in their notification settings (from UserProfile)
        users_to_notify = []
        for member in club_members:
            user = member.user
            
            # Check if user has FCM token in UserDetails
            if not hasattr(user, 'fcm_token') or not user.fcm_token or not user.fcm_token.strip():
                continue
            
            token = user.fcm_token
            
            # Check notification settings from UserProfile (not UserDetails)
            try:
                if not hasattr(user, 'profile') or not user.profile:
                    continue
                    
                settings = getattr(user.profile, 'push_notification_settings', {})
                if not settings:
                    settings = {}
                
                # Check if new_member_joined is enabled (default to True if not set)
                if settings.get('new_member_joined', True):
                    users_to_notify.append({
                        'user': user,
                        'token': token,
                        'language': getattr(user, 'language', 'en') or 'en'  # Language from UserDetails
                    })
            except Exception as e:
                logger.warning(f"Error checking notification settings for user {user.id}: {str(e)}")
        
        if not users_to_notify:
            logger.info(f"No users with enabled notifications for new member in {new_member.club.name}")
            return 0
        from clubs.models import UserClubNotificationStatus  # adjust path if different
        for u in users_to_notify:
            user = u["user"]
            UserClubNotificationStatus.objects.update_or_create(
                user=user,
                club=club,   # event.club OR new_member.club OR notification.club
                defaults={"has_unread": True}
            )
        
        logger.info(f"Found {len(users_to_notify)} users to notify about new member")
        
        # Group by language
        english_tokens = []
        dutch_tokens = []
        
        for user_data in users_to_notify:
            language = user_data['language']
            token = user_data['token']
            
            if language == 'nl':
                dutch_tokens.append(token)
            else:
                english_tokens.append(token)
        
        # Construct club metadata for payload
        def build_club_data():
            data = {
                'notification_type': 'new_member',
                'club_id': str(club.id),
                'member_id': str(new_member.id),
                'member_name': new_member.user.full_name
            }
            try:
                if club.logo and hasattr(club.logo, "url"):
                    logo_url = club.logo.url
                    if not logo_url.startswith("http"):
                        backend_url = getattr(settings, "BACKEND_URL", "").rstrip("/")
                        logo_url = f"{backend_url}{logo_url}"
                    data["club_logo"] = logo_url.replace("http://", "https://")
                else:
                    data["club_logo"] = ""
            except Exception as e:
                logger.warning(f"Error building club logo URL for {club.name}: {str(e)}")
                data["club_logo"] = ""

            data["primary_color"] = club.primary_color or "#000000"
            data["secondary_color"] = club.secondary_color or "#000000"
            return data

        total_success = 0
        new_member_name = new_member.user.full_name
        club_name = club.name

        # English notifications
        if english_tokens:
            title_en = f"New Member in {club_name}"
            body_en = f"{new_member_name} has joined {club_name}!"
            try:
                success_count = send_push_notification(
                    english_tokens, title_en, body_en, data=build_club_data()
                )
                total_success += success_count
                logger.info(f"Sent {success_count}/{len(english_tokens)} English new member notifications")
            except Exception as e:
                logger.error(f"Error sending English new member notifications: {str(e)}")

        # Dutch notifications
        if dutch_tokens:
            title_nl = f"Nieuw lid in {club_name}"
            body_nl = f"{new_member_name} is lid geworden van {club_name}!"
            try:
                success_count = send_push_notification(
                    dutch_tokens, title_nl, body_nl, data=build_club_data()
                )
                total_success += success_count
                logger.info(f"Sent {success_count}/{len(dutch_tokens)} Dutch new member notifications")
            except Exception as e:
                logger.error(f"Error sending Dutch new member notifications: {str(e)}")

        logger.info(f"Total new member notifications sent: {total_success}")


        return total_success

    except Member.DoesNotExist:
        logger.error(f"Member {member_id} not found")
        return 0
    except Exception as e:
        logger.error(f"Error sending new member notification for {member_id}: {str(e)}")
        return 0
    
@shared_task
def send_event_reminder_notifications():
    """
    Check for events starting in 2 hours and send reminders to registered members
    Only sends to users who have "event_reminder": True in their settings
    Runs every 15 minutes via Celery Beat
    """
    try:
        from events.models import Event, EventRegistration
        from datetime import datetime, timedelta
        
        # Get current time in Amsterdam timezone
        now_nl = timezone.now().astimezone(NL_TZ)
        
        # Calculate the 2-hour window: events starting between now+1h45m and now+2h15m
        # This gives a 30-minute window to catch events (since task runs every 15 minutes)
        reminder_start = now_nl + timedelta(hours=1, minutes=45)
        reminder_end = now_nl + timedelta(hours=2, minutes=15)
        
        logger.info(f"Checking for event reminders between {reminder_start} and {reminder_end}")
        
        # Find events that:
        # 1. Start within the 2-hour window
        # 2. Are published
        # 3. Haven't been reminded yet (we'll track this)
        upcoming_events = Event.objects.filter(
            event_date=reminder_start.date(),
            event_start_time__gte=reminder_start.time(),
            event_start_time__lte=reminder_end.time()
        ).select_related('club')
        
        # Also check if event is tomorrow but within our time window
        if reminder_end.date() > reminder_start.date():
            tomorrow_events = Event.objects.filter(
                event_date=reminder_end.date(),
                event_start_time__lte=reminder_end.time()
            ).select_related('club')
            upcoming_events = list(upcoming_events) + list(tomorrow_events)
        else:
            upcoming_events = list(upcoming_events)
        
        # Filter for published events only
        upcoming_events = [e for e in upcoming_events if e.is_published]
        
        logger.info(f"Found {len(upcoming_events)} events to send reminders for")
        
        total_sent = 0
        for event in upcoming_events:
            sent_count = send_event_reminder_for_event(event)
            total_sent += sent_count
        
        logger.info(f"Event reminder task completed. Total notifications sent: {total_sent}")
        return total_sent
        
    except Exception as e:
        logger.error(f"Error in send_event_reminder_notifications: {str(e)}")
        return 0

def send_event_reminder_for_event(event):
    """
    Send reminder notifications for a specific event
    Returns the number of notifications sent
    """
    try:
        # Check if reminder already sent
        if event.reminder_sent:
            logger.info(f"Reminder already sent for event {event.title}")
            return 0

        from events.models import EventRegistration
        
        # Get all registered members for this event (excluding cancelled)
        registrations = EventRegistration.objects.filter(
            event=event,
            status='registered'
        ).select_related('member__user', 'member__user__profile')
        
        if not registrations.exists():
            logger.info(f"No registered members for event {event.title}")
            return 0
        
        logger.info(f"Processing {registrations.count()} registrations for event {event.title}")
        
        # Filter members who:
        # 1. Have FCM tokens (from UserDetails)
        # 2. Have "event_reminder" enabled in notification settings (from UserProfile)
        # 3. Are approved members
        users_to_notify = []
        for registration in registrations:
            member = registration.member
            user = member.user
            
            # Check if member is approved
            if member.status != 'approved':
                logger.debug(f"Skipping non-approved member: {user.email}")
                continue
            
            # Check if user has FCM token in UserDetails
            if not hasattr(user, 'fcm_token') or not user.fcm_token or not user.fcm_token.strip():
                logger.debug(f"User {user.email} has no FCM token")
                continue
            
            token = user.fcm_token
            
            # Check notification settings from UserProfile (not UserDetails)
            try:
                if not hasattr(user, 'profile') or not user.profile:
                    logger.debug(f"User {user.email} has no profile")
                    continue
                    
                settings = getattr(user.profile, 'push_notification_settings', {})
                if not settings:
                    settings = {}
                
                # Check if event_reminder is enabled (default to True if not set)
                if settings.get('event_reminder', True):
                    users_to_notify.append({
                        'user': user,
                        'token': token,
                        'language': getattr(user, 'language', 'en') or 'en',  # Language from UserDetails
                        'attendees_count': registration.attendees_count
                    })
                else:
                    logger.debug(f"User {user.email} has event_reminder disabled")
            except Exception as e:
                logger.warning(f"Error checking notification settings for user {user.id}: {str(e)}")
        
        if not users_to_notify:
            logger.info(f"No users with enabled event reminders for {event.title}")
            return 0

        logger.info(f"Found {len(users_to_notify)} users to notify for event {event.title}")

        # ✅ FIXED: Use update_or_create instead of bulk_create to avoid integrity errors
        from clubs.models import UserClubNotificationStatus
        for user_data in users_to_notify:
            try:
                UserClubNotificationStatus.objects.update_or_create(
                    user=user_data['user'],
                    club=event.club,
                    defaults={"has_unread": True}
                )
            except Exception as e:
                logger.error(f"Error creating notification status for user {user_data['user'].id}: {str(e)}")

        now_nl = timezone.now().astimezone(NL_TZ)
        
        # ✅ FIXED: Get or create a system user for created_by field
        try:
            # Try to get a super admin user
            system_user = UserDetails.objects.filter(user_type='super_admin').first()
            if not system_user:
                # Fallback: get the first user
                system_user = UserDetails.objects.first()
            
            if not system_user:
                logger.error("No users found in the system to set as created_by")
                return 0
                
        except Exception as e:
            logger.error(f"Error getting system user: {str(e)}")
            return 0

        # Create notification record
        try:
            notification = PushNotification.objects.create(
                title=f"Reminder: {event.title}",
                title_dutch=f"Herinnering: {event.title_dutch or event.title}",
                description=f"Your event '{event.title}' starts in 2 hours at {event.event_start_time.strftime('%H:%M') if event.event_start_time else ''}. Location: {event.location or 'TBD'}",
                description_dutch=f"Uw evenement '{event.title_dutch or event.title}' begint over 2 uur om {event.event_start_time.strftime('%H:%M') if event.event_start_time else ''}. Locatie: {event.location or 'TBD'}",
                publication_date=now_nl.date(),
                publication_time=now_nl.time(),
                notification_type='event_reminder',
                club=event.club,
                created_by=system_user,  # ✅ FIXED: Added created_by field
                is_sent=False  # Will be marked as sent after successful push
            )
            
            # Attach users to notification
            notification.users.add(*[u['user'] for u in users_to_notify])
            logger.info(f"Created notification {notification.id} for event {event.title}")
            
        except Exception as e:
            logger.error(f"Error creating notification record: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            return 0
        
        # Group by language
        english_tokens = []
        dutch_tokens = []
        
        for user_data in users_to_notify:
            language = user_data['language']
            token = user_data['token']
            
            if language == 'nl':
                dutch_tokens.append(token)
            else:
                english_tokens.append(token)
        
        def build_club_data():
            data = {
                'notification_id': str(notification.id),  # ✅ Added notification_id
                'notification_type': 'event_reminder',
                'event_id': str(event.id),
                'event_title': event.title,
                'event_date': event.event_date.strftime('%Y-%m-%d') if event.event_date else '',
                'event_time': event.event_start_time.strftime('%H:%M') if event.event_start_time else '',
                'location': event.location or 'TBD',
                'club_id': str(event.club.id),
                'club_name': event.club.name,
            }
            try:
                club = event.club
                if club.logo and hasattr(club.logo, "url"):
                    logo_url = club.logo.url
                    if not logo_url.startswith("http"):
                        backend_url = getattr(settings, "BACKEND_URL", "").rstrip("/")
                        logo_url = f"{backend_url}{logo_url}"
                    data["club_logo"] = logo_url.replace("http://", "https://")
                else:
                    data["club_logo"] = ""  # ✅ Changed from None to empty string
            except Exception as e:
                logger.warning(f"Error building logo URL for {event.club.name}: {str(e)}")
                data["club_logo"] = ""

            data["primary_color"] = event.club.primary_color or "#000000"
            data["secondary_color"] = event.club.secondary_color or "#000000"
            return data

        total_success = 0
        event_time = event.event_start_time.strftime('%H:%M') if event.event_start_time else ''
        location = event.location or 'TBD'

        # Send English notifications
        if english_tokens:
            title_en = f"Reminder: {event.title}"
            body_en = f"Your event '{event.title}' starts in 2 hours at {event_time}. Location: {location}"
            try:
                logger.info(f"Sending {len(english_tokens)} English notifications")
                success_count = send_push_notification(
                    english_tokens, title_en, body_en, data=build_club_data()
                )
                total_success += success_count
                logger.info(f"Sent {success_count}/{len(english_tokens)} English event reminders")
            except Exception as e:
                logger.error(f"Error sending English reminders: {str(e)}")
                import traceback
                logger.error(traceback.format_exc())

        # Send Dutch notifications
        if dutch_tokens:
            title_nl = f"Herinnering: {event.title_dutch or event.title}"
            body_nl = f"Uw evenement '{event.title_dutch or event.title}' begint over 2 uur om {event_time}. Locatie: {location}"
            try:
                logger.info(f"Sending {len(dutch_tokens)} Dutch notifications")
                success_count = send_push_notification(
                    dutch_tokens, title_nl, body_nl, data=build_club_data()
                )
                total_success += success_count
                logger.info(f"Sent {success_count}/{len(dutch_tokens)} Dutch event reminders")
            except Exception as e:
                logger.error(f"Error sending Dutch reminders: {str(e)}")
                import traceback
                logger.error(traceback.format_exc())

        # Mark as sent if at least one notification was successful
        if total_success > 0:
            try:
                event.reminder_sent = True
                event.save(update_fields=['reminder_sent'])
                notification.is_sent = True
                notification.save(update_fields=['is_sent'])
                logger.info(f"Marked event {event.title} and notification as sent")
            except Exception as e:
                logger.error(f"Error updating sent status: {str(e)}")

        logger.info(f"Total event reminders sent for {event.title}: {total_success}")
        return total_success

    except Exception as e:
        logger.error(f"Error sending event reminder for event {event.id}: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return 0

