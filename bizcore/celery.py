import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env BEFORE setting Django settings module
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(os.path.join(BASE_DIR, '.env'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bizcore.settings')  # Make sure to use your correct settings module
# import django
# django.setup()
from celery import Celery
from celery.schedules import crontab

app = Celery('bizcore')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

app.conf.task_routes = {
    # Route scraping tasks to "scraping" queue
    "ai_assistant.tasks.*": {"queue": "scraping"},

    # Route ai_matchmaking tasks explicitly to default (optional, default is already celery)
    "ai_matchmaking.tasks.*": {"queue": "celery"},

    # Route notification tasks to default queue
    "notifications.tasks.*": {"queue": "celery"},
}

app.conf.beat_schedule = {
    'send-scheduled-notifications': {
        'task': 'notifications.tasks.send_scheduled_notifications',
        'schedule': crontab(minute='*/1'),  # Every minute
    },
    'send-event-reminders': {
        'task': 'notifications.tasks.send_event_reminder_notifications',
        'schedule': crontab(minute='*/15'),  # Every 15 minutes
    }
}