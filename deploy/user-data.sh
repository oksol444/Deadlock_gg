#!/bin/bash
# User data dla Launch Template - wykonywane raz, przy pierwszym starcie kazdego serwera.
# Obraz AMI ma juz aplikacje i wlaczone uslugi; tu tylko start z aktualna konfiguracja z SSM.
systemctl restart deadlock.service

# Gdy aplikacja odpowiada (migracje wykonane), pobierz dane z API Deadlocka, jesli baza jest
# pusta lub dane sa stare. Blokada w bazie sprawia, ze robi to tylko jeden serwer naraz.
for _ in $(seq 1 60); do
  if curl -fs -o /dev/null http://localhost:8000/health/; then
    systemctl start --no-block deadlock-sync.service
    break
  fi
  sleep 5
done
