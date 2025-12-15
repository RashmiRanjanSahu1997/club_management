from django.core.management.base import BaseCommand
from users.models import UserRole, Role

class Command(BaseCommand):
    help = "Cleanup invalid global club_admin roles (club=None) and warn about legacy users."

    def handle(self, *args, **options):
        try:
            role = Role.objects.get(code="club_admin")
        except Role.DoesNotExist:
            self.stdout.write(self.style.ERROR("Role 'club_admin' does not exist."))
            return

        # Find invalid user roles
        invalid_roles = UserRole.objects.filter(role=role, club__isnull=True)
        count = invalid_roles.count()

        if count > 0:
            self.stdout.write(self.style.WARNING(
                f"Found {count} invalid global club_admin role(s). Deleting..."
            ))
            invalid_roles.delete()
            self.stdout.write(self.style.SUCCESS(
                f"Deleted {count} invalid global club_admin role(s)."
            ))
        else:
            self.stdout.write(self.style.SUCCESS("No invalid global club_admin roles found."))

        # Optional: warn about legacy user_type usage
        from django.contrib.auth import get_user_model
        User = get_user_model()
        legacy_club_admins = User.objects.filter(user_type="club_admin")
        if legacy_club_admins.exists():
            self.stdout.write(self.style.WARNING(
                f"⚠️ {legacy_club_admins.count()} users still have user_type='club_admin'. "
                "They need to be assigned to a specific club manually."
            ))
        else:
            self.stdout.write(self.style.SUCCESS("No legacy user_type='club_admin' users found."))
