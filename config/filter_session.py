from urllib.parse import urlencode

from django.shortcuts import redirect


def restore_filters(request, filter_keys: list, session_key: str):
    """
    URL-first filter persistence with session fallback.

    - Any filter key present in URL → save full state to session, return None
    - No filter keys in URL + session has saved state → redirect with saved params
    - No filter keys in URL + no session → return None

    Usage:
        response = restore_filters(request, FILTER_KEYS, 'filters:my_list')
        if response:
            return response
    """
    if 'clear' in request.GET:
        request.session.pop(session_key, None)
        return redirect(request.path)

    url_has_filters = any(k in request.GET for k in filter_keys)

    if url_has_filters:
        request.session[session_key] = {
            k: request.GET[k] for k in filter_keys if k in request.GET
        }
        return None

    saved = request.session.get(session_key)
    if saved:
        qs = urlencode({k: v for k, v in saved.items() if v})
        if qs:
            return redirect(f'{request.path}?{qs}')

    return None
