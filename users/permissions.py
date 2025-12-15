from rest_framework import permissions
from .models import UserRole, UserRolePermission

def user_has_global_role(user, code: str) -> bool:
    return UserRole.objects.filter(user=user, role__code=code, club__isnull=True).exists()

def user_is_club_admin(user, club_id) -> bool:
    return UserRole.objects.filter(user=user, role__code="club_admin", club_id=club_id).exists()

class IsSuperAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and user_has_global_role(u, "super_admin"))

class IsClubAdminOfParam(permissions.BasePermission):
    """Use on views with URL kwarg 'club_id'."""
    club_kwarg = "club_id"
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        club_id = getattr(view, "kwargs", {}).get(self.club_kwarg) or \
                  request.parser_context.get("kwargs", {}).get(self.club_kwarg)
        if not club_id:
            return False
        if user_has_global_role(u, "super_admin"):
            return True
        return user_is_club_admin(u, club_id)

class HasPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False

        # Super admin bypass check
        if user.user_roles.filter(role__code="super_admin").exists():
            return True

        # Get the required permission for this view
        required = getattr(view, "required_permission", None)
        if not required:
            return True  # Allow if no permission is specified (default behavior)

        # Determine the club context from the request
        club_id = None
        if "club" in request.data:
            club_id = request.data.get("club")
        elif "club_id" in request.query_params:
            club_id = request.query_params.get("club_id")

        if club_id:
            # Filter roles specific to the club
            user_roles = user.user_roles.filter(club_id=club_id)
        else:
            # Default behavior: check if user has club_admin role across all clubs
            user_roles = user.user_roles.filter(role__code="club_admin")

        # Permissions assigned to this user for the specific club
        role_perms = set(
            user_roles.values_list(
                "role__role_permissions__permission__code", flat=True
            )
        )

        custom_perms = set(
            UserRolePermission.objects.filter(user_role__in=user_roles)
            .values_list("permission__code", flat=True)
        )

        all_perms = role_perms.union(custom_perms)

        return required in all_perms

class IsClubOrSuperAdmin(permissions.BasePermission):
    """
    Allow access to:
      - users whose `user_type` is 'club_admin' or 'super_admin'
      - OR users who have a UserRole with role.code == 'club_admin' (scoped or global)
      - OR users who have a global super_admin role (via helper).
    This is intentionally permissive for admin self-editing (no club_id required).
    """
    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False

        # Quick check via user_type field if you set it
        if getattr(u, "user_type", None) in ("club_admin", "super_admin"):
            return True

        # Global super admin (helper)
        if user_has_global_role(u, "super_admin"):
            return True

        # Any UserRole with role code 'club_admin' (scoped or global)
        try:
            return UserRole.objects.filter(user=u, role__code="club_admin").exists()
        except Exception:
            return False

class IsClubAdmin(permissions.BasePermission):
    """
    Check if the user is a club_admin for the specified club
    AND has the required permission for that club.
    
    Usage:
        permission_classes = [IsSuperAdmin | IsClubAdmin]
    
    The view must define `required_permission`, e.g.:
        required_permission = "manage:events"
        required_permission = "manage:app"
    
    Club ID is retrieved in this priority order:
        1. URL path parameter: kwargs['club_id'] 
        2. Request data: request.data['club'] (for POST/PUT)
        3. Query parameters: request.query_params['club_id'] (for GET)
    """
    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False

        # Super admin bypass
        if user.user_roles.filter(role__code="super_admin").exists():
            return True

        # The permission required for this view
        required_permission = getattr(view, "required_permission", None)
        if not required_permission:
            # If the view does not define a required_permission, just check if user is a club_admin
            required_permission = None

        # Get the club ID from multiple sources (priority order)
        club_id = None
        
        # 1. First check URL path parameters (kwargs) - Most common case
        if hasattr(view, 'kwargs') and view.kwargs:
            club_id = view.kwargs.get('club_id')
        
        # 2. If not found, check request data (for POST/PUT)
        if not club_id and hasattr(request, 'data'):
            club_id = request.data.get('club')
        
        # 3. Finally check query parameters (for GET)
        if not club_id:
            club_id = request.query_params.get('club_id')

        if not club_id:
            # Cannot check without a club ID
            return False

        # Check if the user is a club_admin for this club
        try:
            user_role = UserRole.objects.get(user=user, role__code="club_admin", club_id=club_id)
        except UserRole.DoesNotExist:
            return False

        # Gather permissions for this user_role
        # Role-wide permissions for this club
        role_perms = set(user_role.role.role_permissions.values_list("permission__code", flat=True))
        # Custom per-user permissions for this user_role
        custom_perms = set(user_role.custom_permissions.values_list("permission__code", flat=True))
        
        # Merge permissions (custom permissions override role defaults if set)
        if custom_perms:
            permissions_for_check = custom_perms
        else:
            permissions_for_check = role_perms

        # If no required permission is set on the view, allow access (user is a club_admin)
        if not required_permission:
            return True

        # Return True only if the user has the required permission for this club
        return required_permission in permissions_for_check