#!/usr/bin/env bash
# run.sh web | sync | manage <polecenie>
# Konfiguracja z SSM Parameter Store trafia tylko do pamięci procesu.
set -euo pipefail

APP_DIR=/opt/deadlock/app
VENV=/opt/deadlock/venv
cd "$APP_DIR"

ENV_LINES="$("$VENV/bin/python" deploy/load_ssm_env.py)"
set -a; eval "$ENV_LINES"; set +a
unset ENV_LINES
export DJANGO_ENV=production
# certyfikat RDS z obrazu: pełna weryfikacja serwera bazy
if [ -f /opt/deadlock/rds-ca.pem ]; then
  export DB_SSLMODE=verify-full PGSSLROOTCERT=/opt/deadlock/rds-ca.pem
fi

case "${1:-web}" in
  web)
    "$VENV/bin/python" manage.py migrate_safe --verbosity 1
    exec "$VENV/bin/gunicorn" opgg_project.wsgi:application -c deploy/gunicorn.conf.py
    ;;
  sync)
    exec "$VENV/bin/python" manage.py sync_deadlock --max-age-hours 20
    ;;
  manage)
    shift
    exec "$VENV/bin/python" manage.py "$@"
    ;;
  *)
    echo "Użycie: $0 web | sync | manage <polecenie>" >&2
    exit 2
    ;;
esac
