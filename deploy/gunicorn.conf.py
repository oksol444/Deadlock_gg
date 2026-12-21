import multiprocessing
import os

bind = "0.0.0.0:8000"  # dostęp tylko z ALB (security group)
workers = int(os.environ.get("GUNICORN_WORKERS", multiprocessing.cpu_count() * 2 + 1))
timeout = 60
graceful_timeout = 30
keepalive = 75  # dłużej niż idle timeout ALB
accesslog = "-"
errorlog = "-"
forwarded_allow_ips = "*"  # za ALB
control_socket_disable = True  # nieużywane; piaskownica nie daje zapisu poza /tmp
