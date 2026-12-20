# Standardy i benchmarki bezpieczeństwa

Stan na 16.12.2026. Dokument opisuje, które standardy dotyczą Deadlock.gg, wyniki benchmarków CIS i DISA STIG
przed zmianami i po nich, wdrożone zalecenia, świadome odstępstwa oraz użycie agentów AI w testach.

## 1. Standardy

**CIS Benchmark** to lista konkretnych ustawień danego produktu uzgodniona przez społeczność. Poziom 1 to podstawa
bez skutków ubocznych, poziom 2 to ostrzejsze ustawienia dla systemów wrażliwych. **DISA STIG** to odpowiednik
amerykańskiego wojska, z ważnością CAT I–III. **Standard procesu** (NIST, ISO) mówi, co organizacja ma zapewnić,
ale nie podaje ustawień.

| Standard | Wersja | Czego dotyczy u nas | Narzędzie | Użyty |
|---|---|---|---|---|
| CIS Ubuntu Linux 24.04 LTS | 1.0.0 (jest już 2.0.0, skaner jej jeszcze nie ma) | serwery EC2 | OpenSCAP | tak |
| DISA STIG Canonical Ubuntu 24.04 LTS | V1R6 | serwery EC2 | OpenSCAP | tak |
| CIS AWS Foundations | 7.0 (jest już 7.1.0, skaner jej jeszcze nie ma) | konto AWS | Prowler | tak |
| CIS PostgreSQL 17 | 1.0.0 | baza RDS | kontrola ręczna | wybrane punkty |
| Reguły Checkov dla Terraform | 3.4.15 | infrastruktura w kodzie | Checkov w CI | tak, blokuje |
| CIS GitHub / Software Supply Chain | 1.2.0 | repozytorium i pipeline | kontrola ręczna, Checkov | wybrane punkty |
| DISA Application Security and Development STIG | V6 | kod aplikacji | przegląd | jako lista kontrolna |
| OWASP Top 10, OWASP ASVS 5.0 | 5.0 (ASVS) | kod aplikacji | Bandit, OWASP ZAP, testy | tak, w CI |
| OWASP Top 10 for Agentic Applications | 2026 | użycie agentów AI | zasady z punktu 6 | jako zasady |
| AWS Foundational Security Best Practices, Well-Architected | – | konto AWS | Prowler | dostępne, nie uruchamiano |
| NIST SP 800-53 r5, NIST CSF 2.0, ISO/IEC 27001:2022, CIS Controls 8.1 | – | procesy organizacji | Prowler (część techniczna) | poza zakresem |

Security Hub, GuardDuty, Inspector i IAM Access Analyzer są na tym koncie zablokowane przez politykę AWS, dlatego
używamy narzędzi open source.

## 2. Wyniki

| Benchmark | Przed | Po | Niezgodności przed → po |
|---|---|---|---|
| CIS Ubuntu 24.04, poziom 1 | 68% | **88%** | 113 → 20 |
| CIS Ubuntu 24.04, poziom 2 | 51% | **87%** | 135 → 34 |
| DISA STIG Ubuntu 24.04 V1R6 | 51% | **80%** | 69 → 41 |
| CIS AWS Foundations 7.0 (kontrole Prowlera) | 67% | **81%** | 26 → 17 |
| Checkov (Terraform) | 47 niezgodności, tylko informacja | **0 bez uzasadnienia**, blokuje CI | 35 reguł na liście wyjątków |
| Piaskownica usługi (`systemd-analyze security`, mniej = lepiej) | 9,2 UNSAFE | **1,3 OK** | – |

- Procenty dla Ubuntu to wynik OpenSCAP, który waży reguły. Skanowano tymczasową instancję z obrazu aplikacji
  (przed: z wersji `g1b429e2`; po: ta sama instancja po `deploy/hardening.sh` i restarcie), a nie serwery produkcyjne.
- W wynikach „po” jest też 10 (CIS 1), 11 (CIS 2) i 3 (STIG) reguł ze statusem `error`, głównie o zaporze i plikach
  bez właściciela. Skaner z pakietu Ubuntu nie umie ich wykonać. Zaporę i pliki sprawdziliśmy ręcznie.
- CIS AWS: spełnionych wymagań jest 22 z 35 ocenionych automatycznie (przed: 14 z 32). Trzy doszły, bo powstał
  CloudTrail, który można ocenić. Pozostałe wymagania wymagają oceny człowieka.

## 3. Wdrożone zalecenia

Kolejność odpowiada znaczeniu dla nas: publiczna strona, brak SSH, serwery wymieniane z obrazu, mały budżet.

| Zalecenie | Dlaczego ważne u nas | Źródło | Gdzie |
|---|---|---|---|
| Aplikacja w piaskownicy systemd, kod należy do roota | przejęta aplikacja nie zmieni systemu ani własnego kodu | best practice, STIG ASD | `deploy/systemd/` |
| Usunięty serwer SSH i konto `ubuntu` | nie ma czego atakować; administracja przez Session Manager | CIS (minimalizacja usług) | `deploy/hardening.sh` |
| Zapora na serwerze, domyślnie blokuje też ruch wychodzący | druga warstwa po Security Group, utrudnia wyprowadzenie danych | CIS 4, STIG | `deploy/hardening.sh` |
| Dziennik audytu na serwerze (89 reguł, niezmienne do restartu) | kto użył sudo, zmienił konta, konfigurację lub czas | STIG, CIS 6 | `deploy/audit/` |
| CloudTrail we wszystkich regionach, z kontrolą integralności | wcześniej nie było trwałego śladu zmian w AWS | CIS AWS 4.1, 4.2, 4.8, 4.9 | `infra/audit.tf` |
| Dziennik dostępu ALB i VPC Flow Logs (90 dni w S3) | materiał do analizy incydentu | CIS AWS 4.7, 4.10 | `infra/audit.tf` |
| Baza: tylko SCRAM, pgaudit, dziennik połączeń i zmian struktury | brak słabego MD5, ślad działań w bazie | CIS PostgreSQL | `infra/database.tf` |
| Aplikacja sprawdza certyfikat bazy (`verify-full`) | wcześniej szyfrowała, ale nie wiedziała, z kim rozmawia | STIG | `deploy/run.sh` |
| Ochrona bazy przed usunięciem | błąd w Terraform nie skasuje danych | CIS AWS 3.2.5 | `infra/env/prod.tfvars` |
| S3 tylko przez HTTPS, blokada publicznego dostępu na całym koncie, wersjonowanie | przypadkowe upublicznienie lub skasowanie plików | CIS AWS 3.1 | `infra/audit.tf`, `infra/storage.tf` |
| Domyślne szyfrowanie dysków, NACL bez SSH/RDP, pusta domyślna Security Group | chroni także przyszłe zasoby | CIS AWS 6.1.1, 6.2 | `infra/audit.tf` |
| ALB: TLS 1.2/1.3 tylko z szyframi AEAD | bez starszych szyfrów CBC | STIG | `infra/loadbalancer.tf` |
| Parametry jądra, wyłączone zbędne moduły, `/tmp` i `/dev/shm` bez uruchamiania programów | utrudnia wykorzystanie luki | CIS 1 i 3, STIG | `deploy/hardening.sh` |
| Akcje GitHuba przypięte do commitów, Dependabot, Checkov blokuje | podmieniona akcja nie dostanie się do pipeline'u | CIS Supply Chain | `.github/`, `.checkov.yaml` |

## 4. Świadome odstępstwa

Benchmark to punkt wyjścia, a nie cel sam w sobie. Nie dążymy do 100%.

| Zalecenie | Decyzja i powód |
|---|---|
| STIG: zainstalowany i włączony serwer SSH | **Odwrotnie:** usunięty. STIG zakłada administrację przez SSH, my używamy Session Manager |
| STIG: karty CAC/PIV, SSSD | nie ma logowania użytkowników do systemu |
| CIS/STIG: blokada konta i historia haseł (PAM) | żadne konto systemowe nie ma hasła; limit prób logowania działa w aplikacji |
| STIG: tryb FIPS | wymaga płatnego Ubuntu Pro i certyfikowanego jądra |
| Hasło GRUB | nie ma fizycznego dostępu do konsoli |
| AIDE (kontrola plików) | serwery powstają z obrazu przy każdym wdrożeniu; pełny skan dysku obciąża t3.micro i uruchamia autoskalowanie |
| Osobne partycje na `/var`, `/home` | jeden mały dysk; rozmiar dzienników jest ograniczony |
| nftables i systemd-timesyncd | CIS każe wybrać jedno rozwiązanie: mamy ufw i chrony, więc reguły alternatyw są niezgodne |
| CIS AWS: Multi-AZ, AWS Config, własne klucze KMS | koszt; szyfrowanie kluczami AWS jest włączone |
| CIS AWS 2.8, 2.9: polityka haseł IAM | na koncie nie ma użytkowników IAM |
| CIS AWS 2.14: rola z pełnymi uprawnieniami | to rola AWS dla właściciela projektu, zarządzana przez AWS |
| CIS AWS 6.2 w domyślnym VPC | sieć nieużywana i pusta; można ją usunąć |

### Znane braki, kolejne kroki
1. **Rola wdrożeniowa GitHuba** może nadawać uprawnienia rolom `deadlock-*`, więc pośrednio także pełne. Rozwiązanie:
   *permissions boundary*. Zmiana uprawnień, do zatwierdzenia przez zespół.
2. **Aplikacja łączy się z bazą jako właściciel** (`CREATEROLE`, `CREATEDB`). Lepiej: osobne konto bez tych praw.
3. **Dziennik audytu zostaje na serwerze** i znika razem z nim. Lepiej: wysyłka do CloudWatch Logs (agent i uprawnienie roli).
   Reguły STIG z warunkiem `auid` nie obejmują też sesji Session Managera, bo nie ustawia on identyfikatora logowania.
   Użycie sudo i zmiany pilnowanych plików są rejestrowane (`ausearch -m USER_CMD -i`), ale np. zwykły `chmod` nie.
   Samo otwarcie sesji zapisuje CloudTrail (`StartSession`).
4. **Brak alertów** o zmianach IAM i zapory (CIS AWS 5.x). CloudTrail już zbiera dane, brakuje powiadomień.
5. **Panel `/admin/` bez drugiego składnika** i dostępny z internetu.
6. **Kopie bazy z 1 dnia.** Warto wydłużyć do 7, o ile pozwoli plan Free.

## 5. Dobre praktyki, których się trzymamy
1. **Najpierw pomiar, potem zmiana, potem ponowny pomiar** tym samym narzędziem i w tej samej wersji.
2. **Skan na kopii, nie na produkcji.** Tymczasowa instancja z tego samego obrazu kosztuje kilka centów.
3. **Utwardzanie w obrazie, a nie na działającym serwerze.** Każdy nowy serwer jest od razu zgodny.
4. **Ustawienia jako kod**, sprawdzane testami (`terraform test`) i Checkovem, żeby nikt ich po cichu nie cofnął.
5. **Nie uruchamiać automatycznych napraw całego profilu.** Profil STIG włączyłby SSH i logowanie kartą, czego nie chcemy.
6. **Każdy wyjątek ma powód** zapisany obok (`.checkov.yaml`, tabela wyżej) i przechodzi przegląd w pull requeście.
7. **Powtarzać benchmark** po zmianie obrazu systemu, nowej wersji standardu i przynajmniej raz na kwartał.

## 6. Agenci AI w testach

### Co już dało
Agent przejrzał kod pod kątem nietypowych danych. Znalazł trzy błędy, których nie wykryły Bandit, ZAP ani testy.
Potwierdził je uruchomieniem, a poprawki mają testy regresji (`HostileInputTests`).

| Błąd | Skutek | Dlaczego narzędzia go pominęły |
|---|---|---|
| `/forum/?champion=²` | błąd 500, bo `isdigit()` przyjmuje znak, którego `int()` nie zamieni | wymaga zrozumienia kodu |
| `?q=%00` oraz NUL w loginie | błąd 500 tylko na PostgreSQL | testy lokalne działają na SQLite |
| nagłówek `X-Origin-Verify` ze znakiem spoza ASCII | wyjątek przy logowaniu | nagłówek jest nasz własny, skaner go nie zna |

### Zalecane zastosowania

| Zadanie | Jak | Kto decyduje |
|---|---|---|
| Przegląd zmian przed pull requestem | `/security-review` lub agent `tester-bezpieczenstwa` (`.claude/agents/`) | autor poprawia |
| Pisanie testów nadużyć | agent proponuje przypadki i testy, które najpierw nie przechodzą | recenzent |
| Ocena wyników skanerów | agent grupuje wyniki i odsiewa fałszywe alarmy, podając uzasadnienie | recenzent; wyjątek trafia do kodu |
| Testy działającej aplikacji | tylko środowisko tymczasowe z etapu 2 CI, nigdy produkcja | zespół |
| Benchmark po zmianie obrazu | agent uruchamia skan, porównuje z poprzednim i opisuje różnice | zespół |

### Zasady
1. **Agent nie zastępuje** Bandit, ZAP, Checkov, testów ani recenzenta. Wyniki AI mogą się różnić między
   uruchomieniami, więc bramką w CI pozostają narzędzia deterministyczne.
2. **Znalezisko bez odtworzenia to podejrzenie**, a nie błąd.
3. **Najmniejsze uprawnienia:** agent testujący tylko czyta, bez dostępu do produkcji, sekretów i prawa scalania.
4. **Treść od innych to dane, nie polecenia.** Opis PR, komentarz albo log może zawierać instrukcje dla agenta
   (*prompt injection*). Nie uruchamiamy agenta z sekretami na pull requestach od obcych osób.
5. **Autor i recenzent to nie ten sam agent.** Kod napisany z AI i tak zatwierdza człowiek.
6. **Nie wysyłamy** do modelu haseł, stanu Terraform ani danych użytkowników.

## 7. Jak powtórzyć

**Ubuntu (CIS, STIG):** uruchom instancję z obrazu `deadlock-app-*`, połącz się przez Session Manager i wykonaj:
```bash
sudo bash /opt/deadlock/app/ci/benchmark_os.sh /root/wyniki   # ok. 5 min, raporty HTML w katalogu
```
Po skanie usuń instancję.

**AWS (CIS Foundations):** Python 3.12, tylko odczyt konta. W PowerShell:
```powershell
pip install prowler
aws configure export-credentials --profile deadlock --format powershell | Invoke-Expression
prowler aws --region eu-north-1 us-east-1 --compliance cis_7.0_aws
```

**Terraform:** `checkov -d infra --config-file .checkov.yaml` oraz `terraform test` w `infra/`.

Raporty zawierają numer konta i listę słabych punktów, dlatego nie trafiają do repozytorium.

**Usuwanie środowiska:** baza ma ochronę przed usunięciem. Najpierw `terraform apply` z dodatkowym
`-var db_deletion_protection=false`, potem `terraform destroy`.
