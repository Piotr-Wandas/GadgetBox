# GB-16 - Dowód odbioru

Data: 20.12.2026
Wersja importera: 0.2.0 (gałąź `feature/GB-16-import-json-csv`, na bazie GB-14 PR #9 `f30f6bb`)
Środowisko: PostgreSQL 17.12 (osobny klaster testowy), Python 3.13.3, psycopg 3.3.10, Windows 11
Migracje: 001–010 z `db/migrations` (pełny import), retest po aktualizacji z `main` na 001–011; bez zmian DDL w GB-16
Rola importu: `gb_loader` (konfiguracja libpq jak w `db/.env.example`, hasło w pliku pgpass poza repozytorium)

## Status kryteriów akceptacji

| AC | Status | Uzasadnienie |
| --- | --- | --- |
| AC1 Wspólny importer | PASS | Jeden loader GB-14/16 dla CSV i JSONL, 40 kontraktów danych (22 GB-10, 13 GB-11, 5 GB-12) i `control_cases.csv` dla 8 źródeł, zapis tylko do staging, core/mart bez zmian (K12, test 99) |
| AC2 Audyt | PASS | Każda dostawa, plik, źródło, dzień, wersja, przebieg i wynik w `delivery`/`load_run`/`load_file`/`load_count`/`reject_log` (K1–K11) |
| AC3 Walidacja | PASS | Testy pozytywne i negatywne T-01–T-07, wszystkie przypadki kontrolne T wykryte właściwym kodem; odrzucone wiersze nie trafiają do staging |
| AC4 Idempotencja i odporność | PASS | Ponowny import całej historii bez duplikatów; awaria, zerwanie połączenia, zabicie procesu i import równoległy bez częściowego zatwierdzenia |
| AC5 Pełny przebieg | częściowo spełnione | GB-10 i GB-11 zaimportowane w pełnej skali; GB-12 (RMA, plan) nie istnieje w repozytorium ani w forkach, więc te źródła są sprawdzone tylko danymi testowymi |

## Retest po aktualizacji z main (21.12.2026)

Gałąź zaktualizowano o `main` z PR #13 (GB-09, migracja 011 zmienia tylko core i mart, kontrakty źródeł bez zmian pól, typów, kluczy i reguł T). Wyniki na migracjach 001–011: ruff bez uwag, testy jednostkowe 54/54 OK, integracyjne 12/12 OK, test odbiorowy GB-14 25/25 OK. Pełny import nie był powtarzany, bo staging i kod importera się nie zmieniły.

## Generatory i dane wejściowe

| Generator | Wersja | Kod | Ziarno | Dostawy | Zakres dni |
| --- | --- | --- | --- | ---: | --- |
| GB-10 | 1.3.0 | `GB-10_generator` w main (`8a42f47`) | 20261201 | 3 | 2026-10-31 – 2026-12-01 |
| GB-11 | 1.0.0 | PR #10, `de0432f` (niescalony) | 20261201 | 731 | 2024-12-01 – 2026-12-01 |
| GB-12 | — | brak implementacji | — | 0 | — |

Skala GB-10: 110 384 zamówienia, 241 576 pozycji (weryfikator generatora: OK).
Skala GB-11: 1 004 575 poprawnych zdarzeń, 6 164 861 wierszy stanów w 3 magazynach (weryfikator generatora: PASS).
Katalogi `model_wewnetrzny`, `przekazanie` i `testy_negatywne` nie są importowane.

## Pełny import (baza `gadgetbox_gb16_final`)

| Generator | Dostawy | Pliki wczytane | Pliki pominięte | Odczytane | Przyjęte | Odrzucone | Czas | Wiersze/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GB-10 | 3 succeeded | 61 | 8 | 997 994 | 997 968 | 26 | 92,7 s | 10 767 |
| GB-11 | 731 succeeded | 7 933 | 210 | 8 238 087 | 8 238 083 | 4 | 843,5 s | 9 767 |
| Razem | 734 | 7 994 | 218 | 9 236 081 | 9 236 051 | 30 | 936,3 s | 9 864 |

- Przebiegi: `run_id` 1–7 (GB-10) i 10–2930 (GB-11), 2931 przebiegów `succeeded`, 0 `running`/`failed`.
- Szczytowa pamięć procesu: 203,5 MB. Czas jednej dostawy GB-11: mediana 1,09 s, maksimum 3,49 s.
- Pominięte pliki są identyczne co do SHA-256 z wcześniej wczytanymi i mają 0 wierszy (207 pustych `shipment_status.jsonl`, 3 puste `goods_receipts.csv`, 8 plików GB-10).
- Niezależny przebieg 1 na osobnej bazie dał identyczne wyniki K1–K11 (powtarzalność).
- NFR-07 (uruchomienie od zera < 2 h): import pełnej historii zajmuje ok. 16 min; generacja GB-11 zajęła 4 min 45 s.

Liczności per tabela (odczytane = przyjęte + odrzucone, przyjęte = wiersze w staging): [gb16_verify_sql.txt](gb16_verify_sql.txt), sekcje K4 i K5.

## Kody odrzuceń w pełnym imporcie

Wszystkie 30 odrzuceń to przypadki kontrolne generatorów:

| Źródło | Plik | Kody |
| --- | --- | --- |
| GB-10 erp | categories, skus, sku_ean | T-02, T-03, T-04 |
| GB-10 shop | orders | T-02, T-03, T-04 ×2, T-05 |
| GB-10 marketplace | orders | T-02, T-03 ×8, T-04 ×2, T-05 |
| GB-11 ads | campaign_costs | T-04 ×2 (oba rekordy konfliktu) |
| GB-11 erp | goods_receipts | T-02 |
| GB-11 web | events | T-05 |

Każdy przypadek kontrolny T z `control_case` został wykryty właściwym kodem (K11). Przypadki B i RZ trafiły do staging, z wyjątkiem znanej wady GB-10 opisanej niżej.

## Testy

| Kategoria | Wynik | Dowód |
| --- | --- | --- |
| Jednostkowe (rejestr, typy, JSONL, CSV, manifest, próbka GB-11, regresja GB-14) | 54/54 OK, 12 integracyjnych pominiętych w tym przebiegu | [gb16_tests.txt](gb16_tests.txt) |
| Integracyjne PostgreSQL 17.12 | 12/12 OK (65 s) | [gb16_tests.txt](gb16_tests.txt), [gb16_integration.json](gb16_integration.json) |
| Regresja GB-14 (test odbiorowy) | 25/25 OK na nowej bazie | [GB-14-odbior.md](GB-14-odbior.md) |
| Lint Python (ruff) | brak uwag | `etl/ruff.toml` |
| Zapytania kontrolne K1–K13 i S1–S6 | wykonane, wyniki zgodne z oczekiwaniami | [gb16_verify_sql.txt](gb16_verify_sql.txt) |
| Pełny import i powtórny import | wykonane | [gb16_full_import.json](gb16_full_import.json) |

Testy integracyjne obejmują: próbkę GB-10 (3 dostawy), dostawy przykładowe GB-11, wszystkie 18 tabel GB-16 z metadanymi pochodzenia, kody T-02–T-05 z kluczem i numerem wiersza, idempotencję, kontrolowaną awarię wieloźródłowego manifestu, T-01/T-06/T-07, zerwanie połączenia, zabicie procesu w trakcie COPY, import równoległy, uprawnienia i brak zmian w core/mart.

## Idempotencja

| Przypadek | Wynik |
| --- | --- |
| Ponowny import całej historii (734 dostawy) | 734 `skipped_manifest`, 28,2 s, liczności przed i po identyczne: `734/2931/7994/30/9236051` |
| Ten sam manifest | `skipped_manifest`, bez nowych wierszy |
| Identyczny plik w innym dniu | `skipped_file` ze wskazaniem dnia i `load_file_id` pierwszego wystąpienia |
| Puste pliki o tym samym SHA-256 | `skipped_file` |
| Wiele plików stanów (W1–W3) | każdy wczytany raz, `scope_code` = kod magazynu |
| Dwa równoległe importy | jeden zapis, drugi no-op (blokada doradcza) |
| Ponowienie po awarii | dostawa wczytana w całości, bez duplikatów |

## Odporność na awarie

| Przypadek | Wynik |
| --- | --- |
| Awaria po 8 plikach wieloźródłowego manifestu | rollback całości, przebiegi `failed`, diagnostyka w osobnej transakcji, brak dostawy i plików |
| Błąd krytyczny T-01/T-06/T-07 i błąd bez kodu | `failed`, diagnostyka zapisana, brak fikcyjnej dostawy |
| Zerwanie połączenia (`pg_terminate_backend`) w transakcji danych | brak zatwierdzonych danych; przebieg `running` zamknięty jako `failed` przy kolejnym imporcie |
| Zabicie procesu w trakcie COPY (150 000 zdarzeń, 3 × 60 000 stanów) | brak danych częściowych; ponowienie wczytuje dostawę w całości |
| Zmiana pliku między walidacją a importem | T-06, bez zapisu: SHA-256 jest sprawdzany ponownie na bajtach czytanych w transakcji, a COPY używa tych samych bajtów (test jednostkowy) |

## Wydajność dużych plików

Jedna dostawa: `events.jsonl` 1 000 000 wierszy i 5 plików `stock_<kod>.csv` po 600 000 wierszy (325 MB).

| Odczytane | Przyjęte | Walidacja | Zapis COPY | Razem | Wiersze/s | Pamięć |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 000 000 | 4 000 000 | 187,5 s | 127,6 s | 322,1 s | 12 420 | 786,5 MB |

Pierwszy pomiar ujawnił wadę fixture testowego (wszystkie pliki z kodem ostatniego magazynu). Importer odrzucił wtedy 600 000 wierszy jako T-05 i pominął 4 identyczne pliki, co potwierdza kontrolę `scope_code` w dużej skali. Fixture poprawiono, a pomiar powtórzono.

## Bezpieczeństwo

- Import działa wyłącznie jako `gb_loader`; `connect()` odmawia innej roli.
- `gb_loader` nie może: UPDATE/DELETE/TRUNCATE w staging, INSERT/SELECT w core, SELECT w mart, UPDATE `load_file`, DDL (test 11).
- Brak haseł i prywatnych konfiguracji w repozytorium. Raporty i logi zawierają kody, klucze techniczne i liczności, bez danych osobowych.
- Zgody analityczne (`has_consent`) zapisane bez zmian (test 03).

## Ograniczenie modelu i propozycja migracji

UNIQUE `(source_system, file_hash)` w `staging.load_file` pozwala zapisać tylko pierwsze wystąpienie pliku. Drugie wystąpienie identycznego pliku (np. pusty JSONL w innym dniu) nie ma trwałego wiersza. Jeśli wszystkie pliki źródła w dostawie są pominięte, a nie jest to pierwsze źródło, przebieg nie ma powiązania z dostawą.

Dowód: K13 pokazuje 207 przebiegów `carrier` bez `load_file` i bez `delivery`. Każdy z nich odpowiada dniu z pustym `shipment_status.jsonl`. Raport JSON importu zawiera te pliki ze statusem `skipped_file`.

Propozycja do uzgodnienia z autorami GB-09/GB-13 (bez zmiany DDL w GB-16):

```sql
CREATE TABLE staging.delivery_file (
    delivery_id  bigint NOT NULL REFERENCES staging.delivery (delivery_id),
    run_id       bigint NOT NULL REFERENCES staging.load_run (run_id),
    file_name    text   NOT NULL,
    scope_code   text,
    file_hash    char(64) NOT NULL,
    row_count    integer NOT NULL,
    load_file_id bigint REFERENCES staging.load_file (load_file_id),
    status       text NOT NULL CHECK (status IN ('loaded', 'skipped_duplicate')),
    PRIMARY KEY (delivery_id, file_name)
);
```

## Wykryte problemy

1. GB-10 v1.3.0: 7 wierszy `marketplace/orders.csv` (6 zamówień kontrolnych B/RZ: ERR-MP-B02, B07, RZ01, RZ07, RZ08 ×2, RZ10) ma pusty `customer_ref` i dostaje T-03 (review PR #9). W K11 widać to jako odrzucenie techniczne przypadków B-07, RZ-07, RZ-08 i RZ-10 z `orders.csv`. Importer nie luzuje walidacji; poprawka należy do GB-10.
2. GB-12 nie istnieje: kontrakty RMA i planu są zaimplementowane i przetestowane danymi testowymi, ale nie rzeczywistymi dostawami.
3. GB-11 nie jest scalony (PR #10, otwarte DEF-GB11-01..08). Import korzysta z kodu `de0432f`.
4. Warunkowe wymagania zdarzeń Web (np. `order_number` dla `purchase`), zakresy liczbowe i `channel_code` w paczkach nie mają kodu T w GB-09, więc import ich nie odrzuca (to zakres GB-18).
5. Błędy kodowania i BOM w CSV kończą import bez kodu T (zachowanie GB-14).
6. Pamięć rośnie z rozmiarem największego pliku: importer trzyma bajty pliku w pamięci, aby COPY użył dokładnie tych bajtów, których SHA-256 sprawdzono (786,5 MB dla pliku 1 mln zdarzeń).

## Spójność GB-10 i GB-11 w staging

Zapytania S1–S6 ([verify_gb10_gb11.sql](../tests/verify_gb10_gb11.sql)): 0 paczek bez zamówienia, 0 pozycji paczek bez pozycji zamówienia, 0 SKU spoza katalogu, 0 zakupów WWW bez zamówienia, 0 odpowiedzi przewoźnika bez paczki, 0 zdarzeń i koszyków bez sesji, 0 kosztów bez kampanii.

## Niezależna weryfikacja

1. Utwórz pustą bazę: `python -m etl.tests.dbsetup create gadgetbox_gb16_<nazwa>` (konto administracyjne instancji testowej).
2. Wygeneruj dane GB-10 i GB-11 według [README](../README.md), sekcja 8.
3. Importuj jako `gb_loader`: `python -m etl import --root <dostawy> --from 2024-12-01 --to 2026-12-01 --report <plik>.json`.
4. Uruchom `etl/tests/verify_gb16.sql` i `etl/tests/verify_gb10_gb11.sql` z rolą `gb_transform` i porównaj z [gb16_verify_sql.txt](gb16_verify_sql.txt).
5. Testy: README, sekcja 17.
