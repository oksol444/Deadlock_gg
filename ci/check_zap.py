"""Ocena raportu OWASP ZAP wedlug progow z procesu CI/CD.

  * wysokie ryzyko (High)   -> blokuje zmiane,
  * srednie ryzyko (Medium) -> nie blokuje automatycznie, decyduja obaj recenzenci,
  * niskie / informacyjne    -> tylko w raporcie.

Wyjatki (falszywe alarmy) sa w pliku ci/zap-wyjatki.txt. Kazda zmiana tego pliku przechodzi
przeglad dwoch osob, wiec wyjatek tez wymaga zgody obu recenzentow.

Uzycie: python ci/check_zap.py reports/zap.json
"""
import json
import os
import sys
from pathlib import Path

RISK = {'3': 'Wysokie', '2': 'Średnie', '1': 'Niskie', '0': 'Informacyjne'}
EXCEPTIONS_FILE = Path(__file__).with_name('zap-wyjatki.txt')


def load_exceptions():
    ids = set()
    if EXCEPTIONS_FILE.exists():
        for line in EXCEPTIONS_FILE.read_text(encoding='utf-8').splitlines():
            line = line.split('#', 1)[0].strip()
            if line:
                ids.add(line)
    return ids


def main(path):
    report = json.loads(Path(path).read_text(encoding='utf-8'))
    exceptions = load_exceptions()
    rows, blocking = [], []
    for site in report.get('site', []):
        for alert in site.get('alerts', []):
            risk = str(alert.get('riskcode', '0'))
            plugin = str(alert.get('pluginid', ''))
            excepted = plugin in exceptions
            rows.append((risk, plugin, alert.get('name', '?'), alert.get('count', '?'), excepted))
            if risk == '3' and not excepted:
                blocking.append(alert.get('name', plugin))

    rows.sort(key=lambda r: r[0], reverse=True)
    lines = ['### Raport OWASP ZAP', '', '| Ryzyko | ID | Alert | Wystąpienia | Status |', '|---|---|---|---|---|']
    for risk, plugin, name, count, excepted in rows:
        status = 'wyjątek zatwierdzony' if excepted else ('**blokuje**' if risk == '3'
                                                           else 'decyzja recenzentów' if risk == '2' else 'informacja')
        lines.append(f'| {RISK.get(risk, risk)} | {plugin} | {name} | {count} | {status} |')
    if not rows:
        lines.append('| – | – | Brak alertów | – | – |')
    text = '\n'.join(lines) + '\n'
    print(text)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(text)

    if blocking:
        print(f'BLOKADA: alerty wysokiego ryzyka: {", ".join(blocking)}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
