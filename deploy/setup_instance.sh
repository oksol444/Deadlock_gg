#!/usr/bin/env bash
# Instalacja aplikacji na Ubuntu 24.04 (obraz AMI). Uruchamiać jako root; REPO_URL i BRANCH opcjonalne.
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
rm -f "$BASE/app/db.sqlite3"  # na serwerze baza to RDS

echo "==> Środowisko Pythona i zależności"
python3 -m venv "$BASE/venv"
"$BASE/venv/bin/pip" install --upgrade pip
"$BASE/venv/bin/pip" install -r "$BASE/app/requirements.txt"

echo "==> Pliki statyczne (WhiteNoise)"
cd "$BASE/app"
DJANGO_ENV=production DJANGO_SECRET_KEY=build-time-only-not-used-at-runtime \
    "$BASE/venv/bin/python" manage.py collectstatic --noinput

echo "==> Certyfikaty RDS (aplikacja sprawdza, czy łączy się z prawdziwą bazą)"
curl -fsS --retry 5 -o "$BASE/rds-ca.pem" https://truststore.pki.rds.amazonaws.com/eu-north-1/eu-north-1-bundle.pem
grep -q 'BEGIN CERTIFICATE' "$BASE/rds-ca.pem"

chmod +x "$BASE/app/deploy/"*.sh
# kod należy do roota: przejęta aplikacja nie podmieni własnych plików
chown -R root:root "$BASE"
chmod -R u=rwX,go=rX "$BASE"

echo "==> Usługi systemd"
cp "$BASE/app/deploy/systemd/"deadlock*.service "$BASE/app/deploy/systemd/"deadlock*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable deadlock.service deadlock-sync.timer

echo "==> Utwardzenie systemu (CIS / DISA STIG)"
bash "$BASE/app/deploy/hardening.sh"

echo
echo "Gotowe. Usługa startuje automatycznie przy uruchomieniu instancji."
echo "Test teraz:   sudo systemctl start deadlock && curl -s localhost:8000/health/"
echo "Logi:         sudo journalctl -u deadlock -f"
