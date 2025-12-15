# # bizapp/celery.py
# from django.apps import apps


# apps.conf.task_routes = {
#     'ai_assistant.tasks.scrape_and_summarize': {'queue': 'scraping'},
# }


# bizapp/celery.py
import os
from celery import Celery
import platform

# Set default Django settings
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "bizapp.settings")

# Create Celery app
app = Celery("bizapp")

# Load settings from Django config, with CELERY_ prefix
app.config_from_object("django.conf:settings", namespace="CELERY")

# Auto-discover tasks from all installed apps
app.autodiscover_tasks()

# Route specific tasks
app.conf.task_routes = {
    "ai_assistant.tasks.process_profile_bio": {"queue": "scraping"},
}

if platform.system().lower().startswith("win"):
    app.conf.worker_pool = "solo"