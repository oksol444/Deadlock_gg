# Pipeline CI/CD

Proces wdrażania zmian dla trzech osób: **autor** i **dwóch recenzentów**. Autor nigdy nie zatwierdza
własnej zmiany. Na każdym etapie zgodę dają obaj recenzenci. Każdy nowy commit unieważnia
akceptacje, a każdy błąd zwraca zmianę do autora.

## Jak proces jest zrealizowany

| Etap | Środowisko | Realizacja | Gdzie |
|---|---|---|---|
| 1. Statyczna analiza kodu | DEV (GitHub Actions) | Bandit, pip-audit, Gitleaks, `manage.py check --deploy`, Terraform fmt/validate/test, Checkov | `.github/workflows/ci.yml`, job „Etap 1” |
| Akceptacja raportu 1 | – | obaj recenzenci przeglądają raport i zaznaczają listę kontrolną w PR | szablon PR |
| 2. Dynamiczna weryfikacja | DEV tymczasowe: aplikacja + PostgreSQL 17 tylko na czas testów | testy Django na PostgreSQL, start w trybie produkcyjnym, kontrola stron, skan OWASP ZAP | `ci.yml`, job „Etap 2” |
| Akceptacja raportu 2 | – | jak wyżej | szablon PR |
| 3. Akceptacja kodu | – | pull request: 2 akceptacje od osób innych niż autor, w ostatniej wersji kodu | reguła gałęzi `main` + kontrola w `deploy.yml` |
| 4. Wdrożenie | PROD (AWS) | jedna osoba z prawem zapisu (także autor): komentarz `/wdrozenie` pod scalonym PR albo **Actions → Wdrożenie na produkcję → Run workflow**; `terraform apply` przez rolę IAM (OIDC), oczekiwanie na wymianę serwerów, test dymny | `.github/workflows/deploy.yml` |
| Błąd na produkcji | PROD | ASG sam wycofuje nieudaną wymianę serwerów (auto rollback), po nieudanym teście dymnym pipeline wraca do poprzedniej wersji, zgłasza incydent (issue) | `deploy.yml`, `infra/compute.tf` |

**Progi blokowania:**
- **Blokują:** błędy wysokie (Bandit, OWASP ZAP), każda znana podatność w zależnościach, każdy wykryty sekret oraz błąd testów lub Terraform.
- **Nie blokują automatycznie:** zgłoszenia średnie i wyniki Checkov. Decydują o nich obaj recenzenci.
- **Fałszywe alarmy:** wpis w `ci/zap-wyjatki.txt` albo `# nosec` z uzasadnieniem. To zmiana w kodzie, więc wymaga akceptacji obu recenzentów.

**Ograniczenie GitHuba:** nie da się wymusić osobnego „Approve” dla każdego z etapów 1–3. Jedna akceptacja PR od każdego recenzenta oznacza zgodę na etapy 1–3, a lista kontrolna w szablonie PR dokumentuje, co zostało sprawdzone. Wdrożenie (etap 4) uruchamia jedna osoba.

## Jednorazowa konfiguracja

### 1. AWS: bucket na stan i rola dla GitHuba
```powershell
aws login --profile deadlock
cd infra/bootstrap
terraform init
terraform apply
```
Wyniki `AWS_ROLE_ARN` i `TF_STATE_BUCKET` będą potrzebne w kroku 3.

Rola przyjmuje tylko workflow uruchomione z gałęzi `main` repozytorium Endu-12/Deadlock_gg, przez OIDC. W GitHubie nie ma żadnych kluczy AWS.

### 2. Przeniesienie stanu Terraform do S3
Stan produkcji jest teraz w lokalnym pliku `infra/terraform.tfstate`. Przenieś go do S3, żeby korzystał z niego pipeline:
```powershell
cd infra
terraform init -migrate-state -backend-config=env/backend.hcl -backend-config="bucket=<TF_STATE_BUCKET>" -backend-config="profile=deadlock"
terraform plan -var-file=env/prod.tfvars -var app_branch=aws-wdrozenie -var app_version=v3
```
Plan musi pokazać brak zmian w infrastrukturze (dopuszczalna jest drobna zmiana ASG: `auto_rollback`). Dopiero wtedy usuń lokalne `terraform.tfstate*`. Konfigurację produkcji trzyma `infra/env/prod.tfvars`, więc lokalny `terraform.tfvars` nie jest już potrzebny.

### 3. GitHub (administrator repozytorium)
1. **Settings → Collaborators:** trzy osoby z rolą *Write*.
2. **Settings → Secrets and variables → Actions → Variables:** `AWS_ROLE_ARN`, `TF_STATE_BUCKET`. Opcjonalnie `PROD_URL`, domyślnie `https://aaa.lashdiff.me`.
3. **Settings → Branches → reguła dla `main`:**
   - Require a pull request before merging → **Required approvals: 2**
   - **Dismiss stale pull request approvals when new commits are pushed**
   - **Require approval of the most recent reviewable push**
   - Require status checks to pass: **Etap 1: statyczna analiza kodu**, **Etap 2: dynamiczna weryfikacja**
   - Require conversation resolution before merging
   - Do not allow bypassing the above settings; zablokowane force push i usuwanie gałęzi

Reguły gałęzi w repozytorium prywatnym wymagają GitHub Pro lub Team. Pro jest bezpłatny w GitHub Student Developer Pack. Bez nich scalenie nie jest blokowane, ale pipeline i tak **nie wdroży** zmiany bez dwóch akceptacji i dwóch zgód.

## Praca z procesem
1. Autor tworzy gałąź, wprowadza zmianę i otwiera pull request do `main`.
2. Etapy 1 i 2 uruchamiają się automatycznie. Raporty są w zakładce **Actions**: podsumowanie oraz artefakty do pobrania.
3. Obaj recenzenci przeglądają raporty i kod, zaznaczają listę kontrolną i dają **Approve**. Uwagi oznaczają **Request changes**, a autor poprawia kod i proces zaczyna się od etapu 1.
4. Po scaleniu jedna osoba z prawem zapisu (może to być autor) pisze pod PR `/wdrozenie` albo uruchamia **Actions → Wdrożenie na produkcję → Run workflow**. Pipeline wdraża aktualny `main` na AWS (ok. 20–30 minut) i pisze wynik w komentarzu.

## Terraform lokalnie (po przeniesieniu stanu)
```powershell
cd infra
terraform init -backend-config=env/backend.hcl -backend-config="bucket=<TF_STATE_BUCKET>" -backend-config="profile=deadlock"
terraform plan -var-file=env/prod.tfvars -var app_version=<wersja>
```
Zmiany na produkcji wprowadza pipeline. Ręczne `terraform apply` zostaje na awarie i zmiany samego pipeline'u, zawsze po uzgodnieniu z recenzentami.
