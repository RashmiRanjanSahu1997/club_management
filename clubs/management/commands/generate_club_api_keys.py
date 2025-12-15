# clubs/management/commands/generate_club_api_keys.py
from django.core.management.base import BaseCommand
import secrets, datetime
from clubs.models import Club

def _generate_api_key():
    return secrets.token_urlsafe(32)

class Command(BaseCommand):
    help = "Generate api_key for clubs missing one."

    def handle(self, *args, **options):
        created = 0
        for club in Club.objects.all():
            if club.api_key and club.api_key_is_active:
                continue
            token = _generate_api_key()
            club.api_key = token
            club.api_key_is_active = True
            club.api_key_created_at = datetime.datetime.utcnow()
            club.save(update_fields=["api_key", "api_key_is_active", "api_key_created_at"])
            # IMPORTANT: collect these tokens securely and give to club admins (printed here)
            self.stdout.write(self.style.SUCCESS(f"Club {club.id} -> token: {token}"))
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Created {created} tokens."))
