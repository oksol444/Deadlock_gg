#!/usr/bin/env bash
# Uruchamia aplikację lub zadanie na instancji EC2.
#   run.sh web             - migracje (pod blokadą) + Gunicorn      (usługa deadlock.service)
#   run.sh sync            - synchronizacja z api.deadlock-api.com  (timer deadlock-sync.timer)
#   run.sh manage <polec.> - dowolne polecenie manage.py, np.:
#       sudo -u deadlock /opt/deadlock/app/deploy/run.sh manage createsuperuser
#
# Konfiguracja i sekrety są pobierane z AWS SSM Parameter Store (rola IAM instancji)
# i trafiają wyłącznie do pamięci procesu - nie są zapisywane na dysku.
set -euo pipefail

APP_DIR=/opt/deadlock/app
VENV=/opt/deadlock/venv
cd "$APP_DIR"

ENV_LINES="$("$VENV/bin/python" deploy/load_ssm_env.py)"   # przy błędzie skrypt kończy się tutaj
set -a; eval "$ENV_LINES"; set +a
unset ENV_LINES
export DJANGO_ENV=production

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
