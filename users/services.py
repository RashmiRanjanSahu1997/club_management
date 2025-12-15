from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from users.models import Role, UserRole, Permission, UserRolePermission

User = get_user_model()

def assign_club_admin_by_email(email: str, club, permission_codes: list[str]):
    """
    Promote a user to club_admin for a specific club and assign subset permissions.
    """
    # Lookup the user by email
    try:
        user = User.objects.get(email=email)
    except User.DoesNotExist:
        raise ValidationError(f"User not found: {email}")

    # Lookup the role (club_admin)
    try:
        role = Role.objects.get(code="club_admin")
    except Role.DoesNotExist:
        raise ValidationError("Role 'club_admin' not found")

    # Prevent duplicate UserRole for the same user and club
    ur, created = UserRole.objects.get_or_create(user=user, role=role, club=club)

    # Validate provided permissions against valid codes
    valid_codes = set(Permission.objects.values_list("code", flat=True))
    provided_codes = set(permission_codes or [])
    invalid = provided_codes - valid_codes
    if invalid:
        raise ValidationError({"permissions": [f"Invalid permission code(s): {list(invalid)}"]})

    # Get the existing permissions for this user in this club
    existing = set(ur.custom_permissions.values_list("permission__code", flat=True))

    to_add = provided_codes - existing
    to_remove = existing - provided_codes

    # Add new permissions
    if to_add:
        perms = Permission.objects.filter(code__in=to_add)
        UserRolePermission.objects.bulk_create(
            [UserRolePermission(user_role=ur, permission=p) for p in perms],
            ignore_conflicts=True
        )

    # Remove the old permissions
    if to_remove:
        UserRolePermission.objects.filter(
            user_role=ur, permission__code__in=to_remove
        ).delete()

    return ur