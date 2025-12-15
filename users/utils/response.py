# utils/response.py
from rest_framework.response import Response
from rest_framework import status as http_status
from translations.messages import MESSAGES, DEFAULT_LANG, VALID_LANGS

def get_message(key: str, lang: str = None) -> str:
    """Return localized message string for key and lang. Fallback order: lang -> default -> key."""
    if not lang or lang not in VALID_LANGS:
        lang = DEFAULT_LANG
    return MESSAGES.get(lang, {}).get(key) or MESSAGES.get(DEFAULT_LANG, {}).get(key) or key

def localized_response(code: int, message_key: str, data: dict = None, lang: str = None, status_message: bool = True):
    """
    Standardized JSON response:
    {
      "status": <http status code int>,
      "message": <localized message string>,
      "status_message": <bool>,
      "data": <object>
    }
    """
    return Response({
        "status": code,
        "message": get_message(message_key, lang),
        "status_message": status_message,
        "data": data or {}
    }, status=code)

def format_serializer_errors(errors, lang: str = None):
    """
    Builds a readable single message from serializer errors.
    If individual field errors are string already localized, keep them;
    otherwise fallback to FIELD_REQUIRED or INVALID_DATA.
    """
    error_messages = []
    if isinstance(errors, dict):
        for field, field_errors in errors.items():
            if isinstance(field_errors, (list, tuple)):
                for e in field_errors:
                    # if e is dict (nested), stringify
                    error_messages.append(str(e))
            else:
                error_messages.append(str(field_errors))
    elif isinstance(errors, (list, tuple)):
        for e in errors:
            error_messages.append(str(e))
    else:
        error_messages.append(str(errors))

    # join; if nothing meaningful -> generic invalid data localized
    joined = " ".join(error_messages).strip()
    return joined or get_message("INVALID_DATA", lang)

def success_response(message_key: str, data=None, http_status=http_status.HTTP_200_OK, lang: str = None):
    return localized_response(http_status, message_key, data=data, lang=lang, status_message=True)

def error_response(errors, http_status=http_status.HTTP_400_BAD_REQUEST, lang: str = None):
    message = format_serializer_errors(errors, lang)
    return Response({
        "status": http_status,
        "message": message,
        "status_message": False,
        "data": {}
    }, status=http_status)