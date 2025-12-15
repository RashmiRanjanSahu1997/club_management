# clubs/signals.py
import secrets
import datetime
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Club

def _generate_api_key():
    # urlsafe token; length ~43 by default. Truncate if you prefer shorter.
    return secrets.token_urlsafe(32)

@receiver(post_save, sender=Club)
def create_api_key_for_new_club(sender, instance: Club, created, **kwargs):
    if not created:
        return
    # only set when not present
    if not instance.api_key:
        token = _generate_api_key()
        instance.api_key = token
        instance.api_key_is_active = True
        instance.api_key_created_at = datetime.datetime.utcnow()
        instance.save(update_fields=["api_key", "api_key_is_active", "api_key_created_at"])
        # Optional: email token to club.contact_email here
