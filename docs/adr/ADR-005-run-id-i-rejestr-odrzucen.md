# ADR-005: Identyfikator przebiegu `run_id` i rejestr odrzuceń zamiast cichego pomijania błędów

| Pole | Wartość |
| --- | --- |
| Karta | GB-08 (decyzja), GB-13 (tabele), GB-14 i GB-18 (użycie) |
| Status | Przyjęta |
| Data | 8.12.2026 |
| Autor / recenzent | C / B |
| Aktualizacja | 8.12.2026, etap 3 projektu bazy: rejestr plików (K-09), dwa miejsca walidacji, rozbieżności bez odrzucenia, brak pliku |
| Podstawa | R-02 (log odrzuconych rekordów), NFR-02, NFR-03, NFR-OBS-02, GB-14 |

## Kontekst

Generatory celowo dokładają błędne rekordy: brak pozycji sprzedaży, duplikat, niepoprawny status, 4 zwrócone sztuki przy 3 sprzedanych, nieznany kod rozstrzygnięcia. GB-14 wymaga, by dla każdej tabeli zachodziło `odczytane = przyjęte + odrzucone`, a odrzucony rekord dał się odszukać z kluczem, przebiegiem i powodem.

## Opcje

| Opcja | Ocena |
| --- | --- |
| Pomijanie błędnych rekordów bez śladu | Wynik wygląda dobrze, ale nie da się go uzgodnić ze źródłem |
| Przerwanie całego ładowania przy pierwszym błędzie | Bezpieczne, ale jeden zły rekord blokuje dane całego dnia |
| **Ładowanie poprawnych + rejestr odrzuceń z `run_id`** | Wynik uzgadnialny, błąd widoczny i powtarzalny |

## Decyzja

- Każde uruchomienie importu dostaje `run_id` i wiersz w `staging.load_run`: źródło, start, koniec i status. Liczby odczytanych, przyjętych i odrzuconych rekordów zapisujemy w `staging.load_count`, osobno dla każdego kroku i tabeli.
- Rekord błędny trafia do `staging.reject_log`: `run_id`, źródło, tabela, klucz rekordu, rodzaj, powód, czas. Nie trafia do core ani do KPI.
- Walidacja odbywa się w dwóch miejscach. Import (ETL → staging) odrzuca błędy techniczne: zły typ, brak klucza, duplikat klucza w pliku. Transformacja staging → core odrzuca błędy biznesowe: pozycja bez zamówienia, nieznany status, zwrot ponad sprzedaż. Oba zapisują do tego samego `reject_log`.
- Brak danych referencyjnych (nieznany SKU, brak wersji kosztu) **nie** odrzuca rekordu: trafia on do core z SKU „nieznany” albo pustym kosztem, a `reject_log` dostaje wpis rodzaju „rozbieżność”. Odrzucenie zaniżyłoby sprzedaż względem źródła (NFR-02).
- Każdy plik dostarczony przez źródło (np. stany magazynu za dzień) ma wiersz w `staging.load_file`: źródło, magazyn lub kanał, dzień danych, `run_id`, liczba wierszy (K-09). Brakujący wiersz w dostarczonym pliku stanów to błąd biznesowy z kluczem dzień × magazyn × SKU (FR-19).
- Każdy rekord w staging ma `run_id`, więc wynik konkretnego przebiegu da się odtworzyć.
- Błędy krytyczne przebiegu (przerwany import, niezgodne liczności) zatrzymują publikację mart (GB-31), a błędy pojedynczych rekordów nie.
- Brak całego pliku nie jest błędem przebiegu: dzień × magazyn dostaje stan „brak danych”, a nie zero, i kompletność źródła się nie przesuwa (FR-19, FR-28, NFR-10).

## Konsekwencje

- Celowe błędy z generatorów są odróżnialne od błędów importu: generator podaje ich klucze w wykazie przypadków kontrolnych, a rejestr musi je zawierać.
- Reklamacja, a potem zwrot tej samej sztuki nie jest błędem (NFR-OBS-02).
- Ponowne ładowanie tego samego pliku nie może tworzyć duplikatów (NFR-03, GB-25).
- Liczności `odczytane = przyjęte + odrzucone` liczymy osobno dla importu i dla transformacji; rozbieżności są wśród przyjętych.
