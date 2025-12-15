# utils/i18n.py
from translations.messages import DEFAULT_LANG, VALID_LANGS

def resolve_language(request, default=None):
    """
    Decide which language to use for this request.
    Priority:
      1. request.data['language'] (if present and valid)
      2. request.GET['lang']
      3. request.LANGUAGE_CODE (if middleware set it)
      4. request.user.language (if authenticated)
      5. explicit default param
      6. DEFAULT_LANG
    """
    default = default or DEFAULT_LANG

    # 1) body (safe in view context)
    try:
        lang = request.data.get("language")
        if lang and lang in VALID_LANGS:
            return lang
    except Exception:
        lang = None

    # 2) query param
    lang = request.GET.get("lang")
    if lang and lang in VALID_LANGS:
        return lang

    # 3) request.LANGUAGE_CODE (maybe set by middleware)
    lang = getattr(request, "LANGUAGE_CODE", None)
    if lang and lang in VALID_LANGS:
        return lang

    # 4) authenticated user's setting
    user = getattr(request, "user", None)
    if user and getattr(user, "is_authenticated", False):
        user_lang = getattr(user, "language", None)
        if user_lang and user_lang in VALID_LANGS:
            return user_lang

    # fallback
    return default
