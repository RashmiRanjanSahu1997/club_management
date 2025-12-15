from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from users.models import Role, UserRole
 
User = get_user_model()
 
class Command(BaseCommand):
    help = "Map existing user_type values to UserRole records (global scope)."
 
    def handle(self, *args, **opts):
        mapping = {"super_admin": "super_admin"}  # only handle super_admins globally
        for ut, rcode in mapping.items():
            role = Role.objects.get(code=rcode)
            for u in User.objects.filter(user_type=ut):
                UserRole.objects.get_or_create(user=u, role=role, club=None)

        # Club admins are skipped because they must always be tied to a club
        skipped = User.objects.filter(user_type="club_admin").count()
        if skipped:
            self.stdout.write(
                self.style.WARNING(
                    f"Skipped {skipped} club_admin users (must be assigned to a club manually)."
                )
            )

        self.stdout.write(self.style.SUCCESS("Synced user_type -> UserRole (super_admin only)"))