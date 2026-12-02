from django.conf import settings
from django.db import connection
from django.http import HttpResponse


class SecurityHeadersMiddleware:
    """Nagłówki z settings.SECURITY_HEADERS, także dla plików statycznych."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.headers = getattr(settings, 'SECURITY_HEADERS', {})

    def __call__(self, request):
        response = self.get_response(request)
        for name, value in self.headers.items():
            response.headers.setdefault(name, value)
        return response


class HealthCheckMiddleware:
    """/health/ dla ALB - przed kontrolą ALLOWED_HOSTS; 503, gdy brak połączenia z bazą."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == '/health/':
            try:
                with connection.cursor() as cursor:
                    cursor.execute('SELECT 1')
                    cursor.fetchone()
            except Exception:
                return HttpResponse('database unavailable', status=503, content_type='text/plain')
            return HttpResponse('ok', content_type='text/plain')
        return self.get_response(request)
