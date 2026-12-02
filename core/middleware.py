from django.conf import settings
from django.db import connection
from django.http import HttpResponse


class SecurityHeadersMiddleware:
    """Dodaje nagłówki bezpieczeństwa do każdej odpowiedzi (także plików statycznych WhiteNoise).

    Wartości są w settings.SECURITY_HEADERS. Nagłówek ustawiony już przez widok nie jest nadpisywany.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.headers = getattr(settings, 'SECURITY_HEADERS', {})

    def __call__(self, request):
        response = self.get_response(request)
        for name, value in self.headers.items():
            response.headers.setdefault(name, value)
        return response


class HealthCheckMiddleware:
    """Odpowiada na /health/ zanim Django sprawdzi ALLOWED_HOSTS.

    Load balancer (ALB) wysyła health checki na prywatny adres IP instancji, którego nie ma
    w ALLOWED_HOSTS - zwykły widok zwróciłby 400 i ALB uznałby instancję za niesprawną.
    Odpowiedź 200 oznacza: aplikacja działa i ma połączenie z bazą danych. 503 = wyłącz z ruchu.
    """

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
