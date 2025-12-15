from django.core.management.base import BaseCommand
from users.models import Role, Permission, RolePermission

class Command(BaseCommand):
    help = "Seed baseline roles & permissions"

    def handle(self, *args, **opts):
        roles = {
            "user": "User",
            "club_admin": "Club Admin",
            "super_admin": "Super Admin",
        }
        perms = {
            "view:user_panel": "Access user dashboard",
            "manage:club": "Manage a specific club (scoped)",
            "manage:clubs": "Manage clubs platform-wide",
            "manage:roles": "Assign roles to users",
            "manage:app": "Appbeheer (app settings for a club)",
            "manage:events": "Eventbeheer (create/edit events)",
            "manage:access": "Toegangsbeheer (assign roles & access)",
            "manage:members": "Ledenadministratie (members module)",
            "manage:news": "Nieuwsbeheer (news module)",
        }

        for code, name in roles.items():
            Role.objects.get_or_create(code=code, defaults={"name": name})

        for code, desc in perms.items():
            Permission.objects.get_or_create(code=code, defaults={"description": desc})

        matrix = {
            "user": ["view:user_panel"],
            "club_admin": [
                "view:user_panel",
                "manage:club",
                "manage:app",
                "manage:events",
                "manage:access",
                "manage:members",
                "manage:news",
            ],
            "super_admin": [
                "view:user_panel",
                "manage:club",
                "manage:clubs",
                "manage:roles",
                "manage:app",
                "manage:events",
                "manage:access",
                "manage:members",
                "manage:news",
            ],
}
        for rcode, pcodes in matrix.items():
            role = Role.objects.get(code=rcode)
            for pcode in pcodes:
                perm = Permission.objects.get(code=pcode)
                RolePermission.objects.get_or_create(role=role, permission=perm)

        self.stdout.write(self.style.SUCCESS("RBAC roles & permissions seeded."))