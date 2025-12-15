from django.apps import AppConfig


class ClubsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'clubs'

    def ready(self):
        # import the signals module so receiver is registered
        import clubs.signals
