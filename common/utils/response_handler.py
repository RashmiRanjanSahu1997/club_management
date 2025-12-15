from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import exception_handler

from users.utils.i18n import resolve_language
from users.utils.response import get_message

def format_serializer_errors(errors):
    """
    Extracts readable messages from DRF serializer errors.
    """
    error_messages = []
    for field, field_errors in errors.items():
        if isinstance(field_errors, list):
            error_messages.extend([str(e) for e in field_errors])
        else:
            error_messages.append(str(field_errors))
    return " ".join(error_messages) if error_messages else "Invalid data."


def success_response(message, data=None, http_status=status.HTTP_200_OK):
    return Response({
        "status": http_status,
        "message": message,
        "status_message": True,
        "data": data or {}
    }, status=http_status)


def error_response(errors, http_status=status.HTTP_400_BAD_REQUEST):
    message = format_serializer_errors(errors) if isinstance(errors, dict) else str(errors)
    return Response({
        "status": http_status,
        "message": message,
        "status_message": False,
        "data": {}
    }, status=http_status)


def custom_exception_handler(exc, context):
    """
    Uses DRF's exception_handler but ensures response shape and tries to
    translate fallback messages using resolved language.
    """
    response = exception_handler(exc, context)

    # Try to resolve language from request context
    request = context.get("request")
    lang = None
    if request is not None:
        try:
            lang = resolve_language(request)
        except Exception:
            lang = None

    if response is not None:
        errors = response.data

        def extract_message(errs):
            if isinstance(errs, dict):
                for v in errs.values():
                    msg = extract_message(v)
                    if msg:
                        return msg
            elif isinstance(errs, list):
                for v in errs:
                    msg = extract_message(v)
                    if msg:
                        return msg
            elif isinstance(errs, str):
                return errs
            return None

        message = extract_message(errors) or get_message("INVALID_DATA", lang)

        return Response(
            {
                "status": response.status_code,
                "status_message": False,
                "message": message,
            },
            status=response.status_code,
        )

    # Fallback unexpected error
    return Response(
        {
            "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
            "status_message": False,
            "message": get_message("INVALID_DATA", lang),
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )