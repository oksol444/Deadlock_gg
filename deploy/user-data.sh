#!/bin/bash
# Pierwszy start serwera: uruchomienie aplikacji z aktualna konfiguracja z SSM.
systemctl restart deadlock.service

# Po starcie aplikacji synchronizacja z API (tylko jeden serwer naraz).
for _ in $(seq 1 60); do
  if curl -fs -o /dev/null http://localhost:8000/health/; then
    systemctl start --no-block deadlock-sync.service
    break
  fi
  sleep 5
done
