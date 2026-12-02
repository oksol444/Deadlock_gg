## Opis zmiany
<!-- Co zmienia ten pull request i dlaczego. Powiązane zadanie lub incydent. -->

## Lista kontrolna recenzenta
Każdy z dwóch recenzentów (nie autor) sprawdza samodzielnie i dopiero wtedy zatwierdza PR (**Approve**).
Akceptacja oznacza zgodę na etapy 1–3. Każdy nowy commit unieważnia akceptacje.

**Etap 1: statyczna analiza kodu** (job „Etap 1”, artefakt `raport-etap-1-analiza-statyczna`)
- [ ] Bramka zaliczona: brak błędów wysokich, podatnych zależności i sekretów
- [ ] Zgłoszenia średnie (Bandit) i wyniki Checkov przejrzane: naprawić teraz albo przyjąć ryzyko z terminem naprawy

**Etap 2: dynamiczna weryfikacja** (job „Etap 2”, artefakt `raport-etap-2-weryfikacja-dynamiczna`)
- [ ] Testy na PostgreSQL i podstawowe strony zaliczone
- [ ] Alerty OWASP ZAP średniego ryzyka przejrzane; ewentualne wyjątki w `ci/zap-wyjatki.txt` mają uzasadnienie

**Etap 3: akceptacja kodu**
- [ ] Logika zgodna z opisem i wymaganiami
- [ ] Bezpieczeństwo: walidacja danych, kontrola dostępu (tylko własne treści), brak sekretów w kodzie
- [ ] Czytelność i testy dla nowej funkcji

## Wdrożenie (etap 4)
Po scaleniu dwie osoby inne niż autor piszą pod tym PR komentarz `/wdrozenie`.
