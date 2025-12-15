from django.db.models.signals import post_save
from django.dispatch import receiver
from users.models import UserProfile
from .tasks import upsert_user_embedding

@receiver(post_save, sender=UserProfile)
def refresh_embedding_on_profile_change(sender, instance, **kwargs):
    upsert_user_embedding.delay(str(instance.user_id))
