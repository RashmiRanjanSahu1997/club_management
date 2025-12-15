from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
import pytz
from notifications.models import PushNotification
from notifications.firebase_config import send_push_notification

NL_TZ = pytz.timezone("Europe/Amsterdam")


class Command(BaseCommand):
    help = 'Send scheduled push notifications that are due'

    def add_arguments(self, parser):
        parser.add_argument(
            '--notification-id',
            type=str,
            help='Send a specific notification by ID',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be sent without actually sending',
        )

    def handle(self, *args, **options):
        # Handle specific notification
        if options['notification_id']:
            self.send_specific_notification(options['notification_id'], options['dry_run'])
            return
        
        # Handle scheduled notifications
        now_nl = timezone.now().astimezone(NL_TZ)
        time_window_start = now_nl - timedelta(minutes=5)
        
        due_notifications = PushNotification.objects.filter(
            is_sent=False,
            publication_date__lte=now_nl.date(),
        )
        
        sent_count = 0
        for notification in due_notifications:
            notification_dt = notification.publication_datetime
            
            if notification_dt <= now_nl and notification_dt >= time_window_start:
                if options['dry_run']:
                    self.stdout.write(
                        self.style.WARNING(
                            f'[DRY RUN] Would send: {notification.title} to {notification.users.count()} users'
                        )
                    )
                else:
                    self.send_notification(notification)
                    notification.is_sent = True
                    notification.save(update_fields=['is_sent'])
                    sent_count += 1
                    self.stdout.write(
                        self.style.SUCCESS(
                            f'Sent notification: {notification.title} to {notification.users.count()} users'
                        )
                    )
        
        if sent_count == 0:
            self.stdout.write(self.style.WARNING('No notifications due to send'))
        else:
            self.stdout.write(
                self.style.SUCCESS(f'Successfully sent {sent_count} notification(s)')
            )

    def send_specific_notification(self, notification_id, dry_run=False):
        """Send a specific notification by ID"""
        try:
            notification = PushNotification.objects.get(id=notification_id)
            
            if dry_run:
                self.stdout.write(
                    self.style.WARNING(
                        f'[DRY RUN] Would send: {notification.title} to {notification.users.count()} users'
                    )
                )
            else:
                self.send_notification(notification)
                self.stdout.write(
                    self.style.SUCCESS(f'Sent notification: {notification.title}')
                )
        except PushNotification.DoesNotExist:
            self.stdout.write(
                self.style.ERROR(f'Notification with ID {notification_id} not found')
            )

    def send_notification(self, notification):
        """Send push notification to all users with language support"""
        users_with_tokens = notification.users.select_related('profile').exclude(
            profile__fcm_token__isnull=True
        ).exclude(profile__fcm_token='')
        
        if not users_with_tokens.exists():
            self.stdout.write(
                self.style.WARNING(
                    f'No valid FCM tokens found for notification: {notification.title}'
                )
            )
            return
        
        # Group by language
        english_tokens = []
        dutch_tokens = []
        
        for user in users_with_tokens:
            try:
                if hasattr(user, 'profile') and user.profile.fcm_token:
                    token = user.profile.fcm_token
                    language = getattr(user.profile, 'language', 'en')
                    
                    if language == 'nl':
                        dutch_tokens.append(token)
                    else:
                        english_tokens.append(token)
            except Exception as e:
                self.stdout.write(
                    self.style.WARNING(f'Error getting token for user {user.id}: {str(e)}')
                )
        
        total_sent = 0
        total_tokens = len(english_tokens) + len(dutch_tokens)
        
        # Send English notifications
        if english_tokens:
            try:
                success_count = send_push_notification(
                    english_tokens, 
                    notification.title, 
                    notification.description,
                    data={
                        'notification_id': str(notification.id),
                        'notification_type': notification.notification_type,
                    }
                )
                total_sent += success_count
                self.stdout.write(
                    self.style.SUCCESS(
                        f'Sent {success_count}/{len(english_tokens)} English notifications'
                    )
                )
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f'Error sending English notifications: {str(e)}')
                )
        
        # Send Dutch notifications
        if dutch_tokens:
            try:
                success_count = send_push_notification(
                    dutch_tokens, 
                    notification.title_dutch, 
                    notification.description_dutch,
                    data={
                        'notification_id': str(notification.id),
                        'notification_type': notification.notification_type,
                    }
                )
                total_sent += success_count
                self.stdout.write(
                    self.style.SUCCESS(
                        f'Sent {success_count}/{len(dutch_tokens)} Dutch notifications'
                    )
                )
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f'Error sending Dutch notifications: {str(e)}')
                )
        
        self.stdout.write(
            self.style.SUCCESS(
                f'Total: Successfully sent to {total_sent}/{total_tokens} devices'
            )
        )