# Instrukcja aktywowania aplikacji

**1. Pobierz repozytorium na własne urządzenie**  

**2. Stwórz i aktywuj środowisko wirtualne pythona**  
  - python -m venv venv
  - source venv/bin/activate #Na Linux(shell) i Mac
  - venv\Scripts\activate #Na Windows
    
**3. Zainstaluj zależności (Django i Pillow)**   
  - pip install -r requirements.txt
    
**4. Migracja bazy danych oraz uruchomienie serwera lokalnego**   
  - python manage.py migrate
  - python seed_data.py   # konta testowe + forum; przy pustej bazie sam pobiera dane z API
  - python manage.py runserver

Konta testowe: `admin` / `Admin1234!` oraz `gracz_deadlock` / `Gracz1234!`.

# Dane z API Deadlocka

Bohaterowie, statystyki (WR / PR / BR i średnie K/D/A z ostatnich 30 dni), przedmioty z Curiosity Shop,
najpopularniejsze buildy z gry oraz ranking graczy pochodzą z publicznego API
[api.deadlock-api.com](https://api.deadlock-api.com/openapi.json).

Odświeżenie danych (wymaga internetu, trwa ok. 1 minuty):

    python manage.py sync_deadlock

Opcje:
  - `--only heroes items builds players` – synchronizuj tylko wybrane sekcje
  - `--players 50` – ilu graczy z rankingu pobrać (domyślnie 20)
  - `--region NAmerica` – region rankingu (Europe, Asia, NAmerica, SAmerica, Oceania)
  - `--builds-per-hero 5` – ile buildów na bohatera (domyślnie 3)
  - `--keep-local` – nie usuwaj przykładowych danych spoza API

Komendę można uruchamiać cyklicznie (cron / Harmonogram zadań Windows). Komentarze, oceny i reakcje
użytkowników zostają zachowane, bo rekordy są aktualizowane po identyfikatorach z API.

# Funkcje społecznościowe

  - **Forum** – wątki z odpowiedziami (`/forum/<id>/`), wyszukiwanie i filtr po bohaterze
  - **Oceny buildów** – 1–5 gwiazdek, jedna ocena na użytkownika (można zmienić lub usunąć)
  - **Reakcje** 👍 ❤️ 😂 😮 😡 – pod komentarzami, wątkami i odpowiedziami (ponowne kliknięcie cofa reakcję)
  - **Paginacja** – ranking bohaterów, buildy, komentarze, wątki i odpowiedzi; filtry zostają zachowane przy zmianie strony

Testy: `python manage.py test core`

# Wdrożenie na AWS

Instrukcja krok po kroku (ALB + Auto Scaling + Launch Template/AMI + RDS PostgreSQL + S3 + certyfikat ACM + domena):
[docs/WDROZENIE_AWS.md](docs/WDROZENIE_AWS.md). Pliki wdrożeniowe są w folderze `deploy/`.

Lokalnie nic się nie zmienia: bez zmiennych środowiskowych aplikacja używa SQLite i trybu DEBUG.
