from django.contrib.messages import get_messages
from django.middleware.csrf import get_token
from django.templatetags.static import static
from django.urls import reverse


def flask_compat(request):
    match = getattr(request, 'resolver_match', None)
    request.endpoint = match.url_name if match else None
    flashed_messages = None

    def url_for(endpoint, **values):
        if endpoint == 'static':
            return static(values.get('filename', ''))
        return reverse(endpoint, kwargs=values or None)

    def get_flashed_messages(with_categories=False):
        nonlocal flashed_messages
        if flashed_messages is None:
            flashed_messages = [(message.tags, str(message)) for message in get_messages(request)]
        if with_categories:
            return flashed_messages
        return [message for _, message in flashed_messages]

    return {
        'url_for': url_for,
        'csrf_token': lambda: get_token(request),
        'get_flashed_messages': get_flashed_messages,
    }
