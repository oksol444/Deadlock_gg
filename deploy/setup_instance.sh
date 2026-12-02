#!/usr/bin/env bash
# Przygotowanie instancji EC2 pod "golden AMI" (Ubuntu Server 24.04 LTS).
# Uruchom jako root na świeżej instancji:
#   curl -fsSL https://raw.githubusercontent.com/Endu-12/Deadlock_gg/main/deploy/setup_instance.sh | sudo bash
# albo z innej gałęzi/repozytorium:
#   sudo REPO_URL=https://github.com/... BRANCH=aws-wdrozenie bash setup_instance.sh
set -euo pipefail

REPO_URL=${REPO_URL:-https://github.com/Endu-12/Deadlock_gg.git}
BRANCH=${BRANCH:-main}
BASE=/opt/deadlock

echo "==> Pakiety systemowe"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get upgrade -y
apt-get install -y python3 python3-venv python3-pip git

echo "==> Użytkownik systemowy 'deadlock' (aplikacja nie działa jako root)"
id deadlock >/dev/null 2>&1 || useradd --system --home-dir "$BASE" --shell /usr/sbin/nologin deadlock
mkdir -p "$BASE"

echo "==> Kod aplikacji ($REPO_URL, gałąź $BRANCH)"
rm -rf "$BASE/app"
git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$BASE/app"
rm -f "$BASE/app/db.sqlite3"            # na serwerze baza to RDS PostgreSQL

echo "==> Środowisko Pythona i zależności"
python3 -m venv "$BASE/venv"
"$BASE/venv/bin/pip" install --upgrade pip
"$BASE/venv/bin/pip" install -r "$BASE/app/requirements.txt"

echo "==> Pliki statyczne (WhiteNoise)"
cd "$BASE/app"
DJANGO_ENV=production DJANGO_SECRET_KEY=build-time-only-not-used-at-runtime \
    "$BASE/venv/bin/python" manage.py collectstatic --noinput

chmod +x "$BASE/app/deploy/run.sh"
chown -R deadlock:deadlock "$BASE"

echo "==> Usługi systemd"
cp "$BASE/app/deploy/systemd/"deadlock*.service "$BASE/app/deploy/systemd/"deadlock*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable deadlock.service deadlock-sync.timer

echo
echo "Gotowe. Usługa startuje automatycznie przy uruchomieniu instancji."
echo "Test teraz:   sudo systemctl start deadlock && curl -s localhost:8000/health/"
echo "Logi:         sudo journalctl -u deadlock -f"
