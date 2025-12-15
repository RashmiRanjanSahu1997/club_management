# yourapp/signals.py
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from .models import UserRole, UserDetails

@receiver([post_save, post_delete], sender=UserRole)
def update_user_type(sender, instance, **kwargs):
    user = instance.user
    roles = user.user_roles.all()
    role_codes = [ur.role.code for ur in roles]

    if "super_admin" in role_codes:
        new_type = "super_admin"
    elif "club_admin" in role_codes:
        new_type = "club_admin"
    else:
        new_type = "user"

    if user.user_type != new_type:
        user.user_type = new_type
        user.save(update_fields=["user_type"])
