from rest_framework.permissions import BasePermission

class IsAppSideUser(BasePermission):
    """
    allow: user, club_admin
    deny: super_admin
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.user_type in ("user", "club_admin")
