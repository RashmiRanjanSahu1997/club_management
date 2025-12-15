# clubs/auth.py
from rest_framework import exceptions
from .models import Club
from django.utils import timezone

def get_club_from_bearer(request):
    """
    Read `Authorization: Bearer <token>` header, find club with that api_key and return Club.
    Raises AuthenticationFailed on error (DRF exceptions).
    """
    auth = request.headers.get("Authorization") or request.META.get("HTTP_AUTHORIZATION")
    if not auth:
        raise exceptions.AuthenticationFailed("Authorization header missing.")
    parts = auth.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise exceptions.AuthenticationFailed("Invalid Authorization header. Use: Bearer <token>")
    token = parts[1].strip()
    if not token:
        raise exceptions.AuthenticationFailed("Empty token.")
    club = Club.objects.filter(api_key=token, api_key_is_active=True).first()
    if not club:
        raise exceptions.AuthenticationFailed("Invalid or inactive API key.")
    # Optional expire check: if you later add expires field, check it here.
    # Update last used time optionally (cheap write)
    try:
        club.api_key_created_at = club.api_key_created_at or timezone.now()
        club.save(update_fields=["api_key_created_at"])
    except Exception:
        pass
    return club
