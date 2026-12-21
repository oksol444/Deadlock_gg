# Wdrożenie Deadlock.gg na AWS – krok po kroku

Architektura: **ALB (HTTPS, certyfikat ACM)** → **Auto Scaling Group** instancji EC2 z **Launch Template** i własnym
obrazem **AMI** → wspólna baza **RDS PostgreSQL** + pliki w **S3** + sekrety w **SSM Parameter Store**.

```
Użytkownik ─HTTPS─► aaa.domena.pl ─► ALB :443 (ACM) ─HTTP:8000─► EC2 × 2..4 (ASG) ─► RDS PostgreSQL
                                     ALB :80 → 301 na HTTPS          │  /health/
                                                                     └► S3 (media), SSM (sekrety)
```

Region we wszystkich krokach: **eu-north-1 (Sztokholm)**. Certyfikat ACM **musi** być w tym samym regionie co ALB.

## Wariant automatyczny: Terraform (zalecany)

Całe środowisko z tego przewodnika jest opisane jako kod w folderze [`infra/`](../infra/).
Wymagania: aktywne konto AWS, `aws login --profile deadlock`, Terraform ≥ 1.6, kod aplikacji z folderem
`deploy/` na gałęzi podanej w `app_branch`.

```powershell
cd infra/bootstrap; terraform init; terraform apply; cd ..   # jednorazowo: bucket na stan i rola dla CI
terraform init -backend-config=env/backend.hcl -backend-config="bucket=<TF_STATE_BUCKET>" -backend-config="profile=deadlock"
terraform test                                               # testy logiki, bez konta AWS
terraform apply -var-file=env/prod.tfvars                    # etap 1: ok. 25–30 min
```
Ustawienia produkcji są w `infra/env/prod.tfvars`.
**Etap 1** kończy się wypisaniem `dns_records_to_create` – dodaj oba rekordy CNAME w panelu DNS domeny
(walidacja certyfikatu oraz `aaa` → load balancer). Strona działa już po HTTP pod adresem ALB (`site_url`).

**Etap 2** – w `env/prod.tfvars` ustaw `enable_https = true` i ponownie `terraform apply`: Terraform czeka na
wystawienie certyfikatu ACM, dodaje listener HTTPS:443 i przełącza HTTP:80 na przekierowanie 301.

| Zadanie | Polecenie |
|---|---|
| Nowa wersja aplikacji | zmień `app_version` (np. `v2`) → `terraform apply` (nowy AMI, wymiana serwerów bez przerwy) |
| Konto administratora | Session Manager na serwerze → polecenie z outputu `create_admin_command` |
| Usunięcie wszystkiego | `terraform apply` z `-var db_deletion_protection=false`, potem `terraform destroy` |

Plik `terraform.tfstate` zawiera hasło bazy i `SECRET_KEY` – jest w `.gitignore`, nie udostępniaj go.
Poniższe kroki ręczne opisują to samo środowisko „na piechotę” (różnica: Terraform tworzy własne VPC
z prywatnymi podsieciami dla bazy zamiast domyślnego VPC).

---

> Każdy krok kończy się sekcją **✔ Sprawdź** – nie idź dalej, dopóki nie działa.

---

## Krok 0. Przygotowanie (raz)

1. **Konto AWS** (Free plan, 200 USD kredytu). Nie klikaj „Upgrade to paid plan” i nie włączaj AWS Organizations.
2. **Billing → Budgets → Create budget** → *Monthly cost budget* 10 USD, alerty e-mail na 50%, 80%, 100%.
3. Zmień region w prawym górnym rogu konsoli na **Europe (Stockholm) eu-north-1**.
4. **Domena**: potrzebujesz dostępu do panelu DNS domeny (`aaa.domena.pl`) – u rejestratora albo od prowadzącego.
5. **Kod**: gałąź `aws-wdrozenie` scalona do `main` (albo podawaj `BRANCH=aws-wdrozenie` w kroku 6).

Wykorzystujemy **domyślne VPC** (ma podsieci publiczne w 3 strefach AZ) – bez NAT Gateway, czyli bez dodatkowych
kosztów. Instancje dostają publiczny IP tylko po to, by mieć dostęp do internetu (API Deadlocka, aktualizacje);
z internetu nie da się do nich połączyć, bo Security Group wpuszcza ruch wyłącznie z load balancera.

---

## Krok 1. Security Groups (zapora sieciowa)

**EC2 → Security Groups → Create security group** (VPC: domyślne). Utwórz trzy grupy, w tej kolejności:

| Nazwa | Inbound rules | Po co |
|---|---|---|
| `deadlock-alb-sg` | HTTP 80 z `0.0.0.0/0`, HTTPS 443 z `0.0.0.0/0` | Load balancer dostępny z internetu |
| `deadlock-app-sg` | Custom TCP **8000**, źródło: **`deadlock-alb-sg`** | Aplikacja dostępna **tylko** z ALB |
| `deadlock-db-sg`  | PostgreSQL **5432**, źródło: **`deadlock-app-sg`** | Baza dostępna **tylko** z aplikacji |

Outbound zostaw domyślny (wszystko dozwolone). **Nie otwieraj portu 22 (SSH)** – do serwerów łączymy się przez
*Session Manager* (krok 6), bez kluczy i otwartych portów.

**✔ Sprawdź:** w `deadlock-app-sg` źródłem reguły jest ID grupy `sg-…` (ALB), a nie adres IP.

---

## Krok 2. Bucket S3 na pliki (awatary, ikony)

**S3 → Create bucket**
- Nazwa: `deadlock-media-<unikalny-sufiks>` (np. numer indeksu) – nazwy są globalne.
- Region: eu-north-1, **Block all public access: włączone** (domyślnie).

Aplikacja serwuje pliki przez czasowo podpisane linki – bucket pozostaje prywatny.

---

## Krok 3. Rola IAM dla instancji EC2

**IAM → Roles → Create role** → *AWS service* → **EC2**.

1. Dołącz politykę zarządzaną **`AmazonSSMManagedInstanceCore`** (Session Manager).
2. Nazwa roli: `deadlock-ec2-role` → *Create role*.
3. Otwórz rolę → *Add permissions → Create inline policy → JSON* → wklej (podmień `ACCOUNT_ID` i nazwę bucketu):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadAppConfig",
      "Effect": "Allow",
      "Action": ["ssm:GetParametersByPath", "ssm:GetParameters", "ssm:GetParameter"],
      "Resource": "arn:aws:ssm:eu-north-1:ACCOUNT_ID:parameter/deadlock*"
    },
    {
      "Sid": "MediaBucketObjects",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::deadlock-media-SUFIKS/*"
    },
    {
      "Sid": "MediaBucketList",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::deadlock-media-SUFIKS"
    }
  ]
}
```
Nazwa polityki: `deadlock-app-access`. Zasada najmniejszych uprawnień: instancja czyta tylko swoje parametry
i tylko swój bucket. Na serwerach **nie ma żadnych kluczy dostępowych AWS**.

---

## Krok 4. Baza danych RDS PostgreSQL

**RDS → Create database**
- *Standard create*, **PostgreSQL** (najnowsza wersja 16/17), szablon **Free tier**.
- DB instance identifier: `deadlock-db`; Master username: `deadlock`; hasło: wygeneruj i zapisz (trafi do SSM).
- Instance: **db.t4g.micro**; Storage: gp3 **20 GB**, *Enable storage autoscaling* (max 100 GB).
- Connectivity: domyślne VPC, **Public access: No**, security group: **`deadlock-db-sg`** (usuń `default`).
- Additional configuration → *Initial database name*: **`deadlock`**; backup retention 1 dzień.
- Multi-AZ: **wyłączone** (podwaja koszt).

Tworzenie trwa ok. 5–10 min. Skopiuj **Endpoint** (np. `deadlock-db.xxxx.eu-north-1.rds.amazonaws.com`).

**Gotowość do skalowania** (opisz w dokumentacji): storage autoscaling, automatyczne kopie zapasowe,
możliwość włączenia Multi-AZ (wysoka dostępność) i dodania Read Replica (skalowanie odczytów) bez zmian w aplikacji;
aplikacja trzyma w bazie wszystko, co współdzielone (sesje, limit logowań), więc kolejne instancje
nie wymagają żadnej konfiguracji.

---

## Krok 5. Konfiguracja i sekrety – SSM Parameter Store

**Systems Manager → Parameter Store → Create parameter** – utwórz parametry z pliku
[`deploy/ssm-parameters.example`](../deploy/ssm-parameters.example):

| Nazwa | Typ | Wartość |
|---|---|---|
| `/deadlock/DJANGO_SECRET_KEY` | SecureString | wynik `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `/deadlock/DJANGO_ALLOWED_HOSTS` | String | `aaa.domena.pl` (w kroku 8 dopiszesz adres ALB) |
| `/deadlock/DJANGO_CSRF_TRUSTED_ORIGINS` | String | `https://aaa.domena.pl` |
| `/deadlock/DJANGO_TRUSTED_PROXIES` | String | `1` |
| `/deadlock/DB_HOST` | String | endpoint RDS z kroku 4 |
| `/deadlock/DB_NAME` | String | `deadlock` |
| `/deadlock/DB_USER` | String | `deadlock` |
| `/deadlock/DB_PASSWORD` | SecureString | hasło RDS |
| `/deadlock/AWS_STORAGE_BUCKET_NAME` | String | nazwa bucketu z kroku 2 |

`DJANGO_TRUSTED_PROXIES=1` – za ALB adres klienta jest brany z nagłówka `X-Forwarded-For`, więc limit
prób logowania blokuje atakującego, a nie wszystkich użytkowników naraz.

---

## Krok 6. Instancja wzorcowa i obraz systemu (AMI)

### 6.1 Uruchom instancję
**EC2 → Launch instance**
- Name: `deadlock-build`; AMI: **Ubuntu Server 24.04 LTS (x86)**; typ: **t3.micro**.
- Key pair: **Proceed without a key pair**.
- Network: domyślne VPC, *Auto-assign public IP: Enable*, security group: **`deadlock-app-sg`**.
- Advanced details → *IAM instance profile*: **`deadlock-ec2-role`**; *Metadata version*: **V2 only (token required)**.

### 6.2 Zainstaluj aplikację
Zaznacz instancję → **Connect → Session Manager → Connect** (pojawi się po 1–2 min od startu) i wykonaj:

```bash
sudo bash -c "curl -fsSL https://raw.githubusercontent.com/Endu-12/Deadlock_gg/main/deploy/setup_instance.sh | BRANCH=main bash"
```
Skrypt [`deploy/setup_instance.sh`](../deploy/setup_instance.sh): instaluje Pythona, klonuje repozytorium do
`/opt/deadlock/app`, tworzy `venv`, instaluje zależności, wykonuje `collectstatic` i włącza usługi systemd
(`deadlock.service` – Gunicorn na porcie 8000, `deadlock-sync.timer` – codzienna synchronizacja z API).

### 6.3 Pierwsze uruchomienie (tylko raz – baza jest pusta)
```bash
sudo systemctl start deadlock                       # konfiguracja z SSM + migracje + Gunicorn
curl -s localhost:8000/health/                      # oczekiwane: ok
sudo systemctl start deadlock-sync                  # pobranie danych z API (~1 min)
sudo journalctl -u deadlock-sync --no-pager | tail  # „Synchronizacja ... zakończona.”
sudo -u deadlock /opt/deadlock/app/deploy/run.sh manage createsuperuser
```

**✔ Sprawdź:** `curl -s localhost:8000/health/` → `ok`. Jeśli nie: `sudo journalctl -u deadlock -n 50`
(najczęściej: brak parametru w SSM, zła nazwa bucketu/roli albo baza w innej Security Group).

### 6.4 Utwórz obraz AMI
Zaznacz instancję → **Actions → Image and templates → Create image**
- Name: `deadlock-ami-v1`, reszta domyślna → *Create image*.
- **EC2 → AMIs**: poczekaj na status **Available** (kilka minut), potem **zakończ (Terminate) instancję `deadlock-build`**.

---

## Krok 7. Launch Template

**EC2 → Launch Templates → Create launch template**
- Name: `deadlock-lt`; zaznacz *Provide guidance to help me set up a template for EC2 Auto Scaling*.
- AMI: **My AMIs → `deadlock-ami-v1`**; typ: **t3.micro**; Key pair: *Don't include*.
- Network settings: Security group **`deadlock-app-sg`** (podsieci wybierzesz w ASG).
  W *Advanced network configuration* dodaj interfejs z **Auto-assign public IP: Enable**.
- Advanced details: *IAM instance profile* **`deadlock-ec2-role`**, *Metadata version* **V2 only**,
  *User data*: zawartość [`deploy/user-data.sh`](../deploy/user-data.sh).

---

## Krok 8. Target Group i Load Balancer (ALB)

### 8.1 Target Group
**EC2 → Target Groups → Create target group**
- Typ: **Instances**; nazwa `deadlock-tg`; protokół **HTTP**, port **8000**; VPC domyślne.
- Health checks: path **`/health/`**; *Advanced*: healthy threshold 2, unhealthy 2, timeout 5 s, interval 15 s, success codes 200.
- Nie rejestruj instancji (zrobi to ASG) → *Create*.
- Po utworzeniu: *Attributes → Edit* → **Deregistration delay: 30 s**.

### 8.2 Application Load Balancer
**EC2 → Load Balancers → Create → Application Load Balancer**
- Nazwa `deadlock-alb`, **Internet-facing**, IPv4.
- Mappings: domyślne VPC, zaznacz **co najmniej 2 strefy (AZ)**.
- Security group: **`deadlock-alb-sg`** (usuń `default`).
- Listener: **HTTP:80 → forward to `deadlock-tg`** (HTTPS dodamy w kroku 10).

Skopiuj **DNS name** ALB (np. `deadlock-alb-123.eu-north-1.elb.amazonaws.com`) i **dopisz go** do parametru
`/deadlock/DJANGO_ALLOWED_HOSTS`: `aaa.domena.pl,deadlock-alb-123.eu-north-1.elb.amazonaws.com`.

---

## Krok 9. Auto Scaling Group

**EC2 → Auto Scaling Groups → Create**
1. Nazwa `deadlock-asg`, Launch template **`deadlock-lt`** (version: *Latest*).
2. Network: domyślne VPC, wybierz **te same ≥2 podsieci/AZ** co ALB.
3. Load balancing: **Attach to an existing load balancer → `deadlock-tg`**;
   **Turn on Elastic Load Balancing health checks**; *Health check grace period*: **180 s**.
4. Group size: **Desired 2, Min 2, Max 4**.
5. Scaling: **Target tracking scaling policy** → *Average CPU utilization* **50**, instance warmup **180 s**.
6. Włącz *group metrics collection in CloudWatch* → *Create*.

**✔ Sprawdź:**
- `deadlock-tg → Targets`: 2 instancje w różnych AZ, status **healthy** (po 2–3 min).
- `http://<DNS ALB>/` w przeglądarce pokazuje stronę z danymi z API.
- (Logowanie zadziała dopiero po HTTPS – ciasteczka są ustawione jako `Secure`.)

---

## Krok 10. Certyfikat SSL/TLS (ACM) i HTTPS na ALB

### 10.1 Certyfikat
**Certificate Manager (eu-north-1) → Request → Request a public certificate**
- Domain: `aaa.domena.pl`; validation: **DNS validation**; key algorithm: RSA 2048.
- Otwórz certyfikat → skopiuj **CNAME name** i **CNAME value** → dodaj ten rekord w panelu DNS domeny.
- Po kilku–kilkunastu minutach status: **Issued**. ACM sam odnawia certyfikat, dopóki rekord istnieje.

### 10.2 Listenery ALB
**EC2 → Load Balancers → `deadlock-alb` → Listeners**
1. **Add listener**: HTTPS **443** → forward to `deadlock-tg`; certyfikat z ACM;
   security policy **ELBSecurityPolicy-TLS13-1-2-2021-06** (TLS 1.2/1.3).
2. Edytuj listener **HTTP:80** → *Default action*: **Redirect to URL** → HTTPS, port 443, kod **301**.

TLS kończy się na load balancerze – na serwerach aplikacji nie ma certyfikatu ani klucza prywatnego.

---

## Krok 11. Domena publiczna

W panelu DNS domeny dodaj rekord:

| Nazwa | Typ | Wartość |
|---|---|---|
| `aaa` | **CNAME** | DNS name ALB (`deadlock-alb-123.eu-north-1.elb.amazonaws.com`) |

(Jeśli domena jest w Route 53: rekord **A → Alias → Application Load Balancer**.)

**✔ Sprawdź:** `https://aaa.domena.pl` – kłódka, certyfikat wystawiony przez Amazon; `http://aaa.domena.pl`
przekierowuje na `https://`; logowanie działa.

### 11.1 Utwardzenie po uruchomieniu HTTPS (opcjonalnie)
- Usuń adres ALB z `/deadlock/DJANGO_ALLOWED_HOSTS` (strona dostępna tylko pod domeną).
- Dodaj `/deadlock/DJANGO_HSTS_SECONDS` = `31536000` (przeglądarki będą wymuszać HTTPS).
- Zastosuj zmiany: **ASG → Instance refresh → Start** (instancje są wymieniane po kolei, bez przerwy w działaniu).

---

## Krok 12. Testy i demonstracja

| Test | Jak | Oczekiwany wynik |
|---|---|---|
| HTTPS i przekierowanie | `http://aaa.domena.pl` | 301 → `https://…`, ważny certyfikat |
| Rozkład ruchu | odświeżaj stronę, podgląd w *Target Group → Monitoring* | żądania trafiają do obu instancji |
| Sesja między instancjami | zaloguj się, odświeżaj kilka razy | pozostajesz zalogowany (sesje w RDS) |
| Self-healing | *Terminate* jednej instancji | ALB omija ją, ASG uruchamia nową (ok. 3 min) |
| **Skalowanie w górę** | Session Manager na instancji: `sudo apt-get install -y stress-ng && stress-ng --cpu 0 --timeout 900` | po kilku min CPU > 50% → ASG dodaje instancje (Activity) |
| Skalowanie w dół | koniec testu | po ok. 15 min ASG wraca do 2 instancji |
| Izolacja bazy | próba połączenia z RDS z internetu | niemożliwe (brak public access, SG) |
| Limit logowań za ALB | 5 błędnych haseł na jedno konto | blokada tylko tego konta/IP, inni logują się normalnie |

Test obciążenia z zewnątrz (alternatywa dla `stress-ng`): `pip install locust` i scenariusz odwiedzający `/`,
`/forum/`, `/champion/<id>/`.

---

## Aktualizacja aplikacji (nowa wersja)

1. Uruchom instancję z **aktualnego AMI** (lub nową z Ubuntu i skryptem z kroku 6.2), zaktualizuj kod
   (`sudo bash /opt/deadlock/app/deploy/setup_instance.sh`), utwórz **`deadlock-ami-v2`**.
2. **Launch template → Modify template (Create new version)** → nowy AMI.
3. **ASG → Instance refresh → Start** (minimum healthy 50%). Migracje bazy wykonuje pierwsza nowa instancja
   (`migrate_safe` – blokada w bazie, pozostałe czekają).

---

## Sprzątanie (żeby nie zużywać kredytu)

Usuwaj w tej kolejności:
1. **ASG** `deadlock-asg` (usuwa instancje) → 2. **ALB** `deadlock-alb` → 3. **Target Group** →
4. **RDS** `deadlock-db` (*Create final snapshot*: nie, jeśli dane niepotrzebne) →
5. **AMI**: *Deregister* + usuń powiązany **snapshot** (EC2 → Snapshots) → 6. **Launch Template** →
7. bucket **S3** (najpierw *Empty*) → 8. parametry **SSM** → 9. rekordy DNS u rejestratora.
Certyfikat ACM, Security Groups i rola IAM są darmowe – mogą zostać.

**Najdroższe przy pozostawieniu włączonych:** ALB (~0,6 USD/dzień), RDS (~0,5 USD/dzień), EC2 i publiczne IPv4.

---

## Pliki wdrożeniowe w repozytorium

| Plik | Rola |
|---|---|
| `opgg_project/settings.py` | konfiguracja ze zmiennych środowiskowych (lokalnie bez zmian: SQLite, DEBUG) |
| `core/middleware.py` | `/health/` dla ALB (sprawdza połączenie z bazą) |
| `core/locks.py`, `migrate_safe` | migracje i synchronizacja wykonywane przez jedną instancję naraz |
| `core/login_limit.py` | prawdziwe IP klienta za ALB (`X-Forwarded-For`) |
| `deploy/setup_instance.sh` | instalacja aplikacji przy budowie AMI |
| `deploy/run.sh` | start aplikacji / synchronizacji / poleceń `manage.py` z konfiguracją z SSM |
| `deploy/load_ssm_env.py` | pobranie parametrów z SSM Parameter Store (rola IAM) |
| `deploy/gunicorn.conf.py` | serwer aplikacji |
| `deploy/systemd/*` | usługi: aplikacja i codzienna synchronizacja |
| `deploy/user-data.sh` | user data dla Launch Template |
| `deploy/ssm-parameters.example` | lista parametrów do utworzenia |
