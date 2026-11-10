# Konfiguracja Gunicorna (serwer aplikacji na instancjach EC2).
import multiprocessing
import os

bind = "0.0.0.0:8000"                     # ruch przychodzi tylko z ALB (Security Group)
workers = int(os.environ.get("GUNICORN_WORKERS", multiprocessing.cpu_count() * 2 + 1))
timeout = 60
graceful_timeout = 30                     # przy wyłączaniu instancji przez ASG kończy bieżące żądania
keepalive = 75                            # dłużej niż idle timeout ALB (60 s)
accesslog = "-"
errorlog = "-"
forwarded_allow_ips = "*"                 # ufamy nagłówkom X-Forwarded-* (dostęp tylko z ALB)
