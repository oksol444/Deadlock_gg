# Instrukcja aktywowania aplikacji

**1. Pobierz repozytorium na własne urządzenie**  

**2. Stwórz i aktywuj środowisko wirtualne pythona**  
  - python -m venv venv
  - source venv/bin/activate #Na Linux(shell) i Mac
  - source venv\Scripts\activate #Na Windows
    
**3. Zainstaluj Django i Pillow**   
  - pip install "Django>=5.2,<5.3" Pillow
    
**4. Migracja bazy danych oraz uruchomienie serwera lokalnego**   
  - python manage.py makemigrations core
  - python manage.py migrate
  - python manage.py shell < seed_data.py
  - python manage.py runserver
