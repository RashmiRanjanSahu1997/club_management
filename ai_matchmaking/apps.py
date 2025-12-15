from django.apps import AppConfig
import sys

class AiMatchmakingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "ai_matchmaking"
    
    def ready(self):
        if any(cmd in sys.argv for cmd in ["makemigrations", "migrate", "collectstatic", "shell"]):
            return
        # Importing the signals to ensure they're registered when the app is loaded
        from . import signals  # noqa
