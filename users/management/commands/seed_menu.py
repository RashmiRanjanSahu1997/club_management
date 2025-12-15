from django.core.management.base import BaseCommand
from users.models import MenuItem

class Command(BaseCommand):
    help = "Seed role-filtered navigation menu items"

    def handle(self, *args, **kwargs):
        items = [
            dict(code="dashboard",   label="Dashboard", icon="home",    route="/",            required_permission="",             order=1),
            dict(code="club_admin",  label="My Club",   icon="users",   route="/club",        required_permission="manage:club",  order=2),
            dict(code="admin_clubs", label="Clubs",     icon="building",route="/admin/clubs", required_permission="manage:clubs", order=3),
            dict(code="roles",       label="Roles",     icon="shield",  route="/admin/roles", required_permission="manage:roles", order=4),
            dict(code="events", label="Events", icon="calendar", route="/club/events", required_permission="manage:events", order=5),
            dict(code="members", label="Members", icon="users", route="/club/members", required_permission="manage:members", order=6),
            dict(code="news", label="News", icon="newspaper", route="/club/news", required_permission="manage:news", order=7),
        ]
        for it in items:
            MenuItem.objects.update_or_create(code=it["code"], defaults=it)
        self.stdout.write(self.style.SUCCESS("Menu seeded."))