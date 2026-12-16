#!/usr/bin/env bash
# Benchmarki CIS i DISA STIG systemu Ubuntu 24.04 (OpenSCAP + SCAP Security Guide).
# Uruchamiać jako root na TYMCZASOWEJ instancji z obrazu aplikacji, nie na serwerze produkcyjnym.
# benchmark_os.sh <katalog na wyniki> [plik ssg-ubuntu2404-ds.xml]
set -euo pipefail

OUT=${1:?podaj katalog na wyniki}
DS=${2:-}
SSG_VERSION=0.1.83
SSG_SHA256=9537dee6d6a8e64d4869a5d6b3acb2ed0a2748230ac671c9800bc9304621fd03

mkdir -p "$OUT"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq openscap-scanner unzip >/dev/null

if [ -z "$DS" ]; then
  tmp=$(mktemp -d)
  curl -fsSL -o "$tmp/ssg.zip" \
    "https://github.com/ComplianceAsCode/content/releases/download/v${SSG_VERSION}/scap-security-guide-${SSG_VERSION}.zip"
  echo "$SSG_SHA256  $tmp/ssg.zip" | sha256sum -c -
  unzip -q -j "$tmp/ssg.zip" "scap-security-guide-${SSG_VERSION}/ssg-ubuntu2404-ds.xml" -d "$tmp"
  DS="$tmp/ssg-ubuntu2404-ds.xml"
fi

for profile in cis_level1_server cis_level2_server stig; do
  echo "==> $profile"
  rc=0
  oscap xccdf eval \
    --profile "xccdf_org.ssgproject.content_profile_$profile" \
    --results "$OUT/$profile.xml" --report "$OUT/$profile.html" \
    "$DS" >"$OUT/$profile.txt" 2>"$OUT/$profile.err" || rc=$?
  # 0 = wszystko zgodne, 2 = są niezgodności; inne kody to błąd skanera
  [ "$rc" = 0 ] || [ "$rc" = 2 ] || { echo "oscap: kod $rc"; tail -5 "$OUT/$profile.err"; exit 1; }
  for r in pass fail notapplicable notchecked error unknown; do
    printf '  %-14s %s\n' "$r" "$(grep -cP "^Result\r?\t$r\$" "$OUT/$profile.txt" || true)"
  done
done
