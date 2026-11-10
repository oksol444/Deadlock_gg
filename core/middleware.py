from django.db import connection
from django.http import HttpResponse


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
