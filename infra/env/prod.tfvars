# Konfiguracja srodowiska produkcyjnego (PROD). Bez sekretow - plik jest w repozytorium,
# a jego zmiana przechodzi przez caly proces CI/CD (przeglad dwoch osob).
#
# Wersje aplikacji (app_version) i galaz (app_branch) ustawia pipeline przy wdrozeniu:
#   -var app_version=<skrot commita> -var app_branch=main

domain_name  = "aaa.lashdiff.me"
enable_https = true

budget_alert_email = ""
budget_limit_usd   = 20

# lashdiff.me i www -> przekierowanie 301 na https://aaa.lashdiff.me
redirect_domains = ["lashdiff.me", "www.lashdiff.me"]
redirect_https   = true
