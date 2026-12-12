# ADR-002: Trzy strefy bazy — staging, core, mart

| Pole | Wartość |
| --- | --- |
| Karta | GB-08 (decyzja), GB-13 (wdrożenie) |
| Status | Przyjęta |
| Data | 8.12.2026 |
| Autor / recenzent | C / B |
| Aktualizacja | 8.12.2026, etap 3 projektu bazy: miejsce encji technicznych z modelu koncepcyjnego |

## Kontekst

Dane przychodzą z trzech formatów (relacyjne, JSON, CSV) i zawierają celowe błędy: duplikaty, braki, złe statusy, ilości ponad sprzedaż. Musimy umieć odtworzyć każdy przebieg (`run_id`), uzgodnić wynik ze źródłem (NFR-02), ukryć dane osobowe przed raportem (NFR-04) i dać raportowi stabilne tabele o opisanym ziarnie. Karta GB-13 wymaga schematów staging, core i mart.

## Opcje

| Opcja | Ocena |
| --- | --- |
| A. Jeden schemat, raport czyta tabele źródłowe | Najprościej, ale błędne rekordy trafiają do KPI, dane osobowe są widoczne dla raportu, brak miejsca na SCD2 |
| B. Dwie strefy: staging i mart | Mniej kroków, ale klucze globalne, historia statusów i SCD2 mieszają się z tabelami raportowymi |
| **C. Trzy strefy: staging, core, mart** | Każda strefa ma jedną odpowiedzialność i własne uprawnienia |
| D. Cztery strefy (z osobnym `audit`) | Czytelny rejestr przebiegów, ale karta GB-13 wymaga trzech schematów |

## Decyzja

Opcja C.

| Strefa | Zawartość | Zasady |
| --- | --- | --- |
| `staging` | dane 1:1 ze źródeł, klucze źródłowe, `run_id`; tabele techniczne `load_run`, `load_count` (liczności), `load_file` (dostarczone pliki, K-09) i `reject_log` | jedyne miejsce z danymi osobowymi; nie poprawiamy tu danych |
| `core` | dane oczyszczone i powiązane: klucze globalne, aliasy, słowniki, SCD2, historia statusów, powiązania sprzedaż–paczki–RMA, korekty; kalendarz i kompletność źródeł | źródło prawdy dla mart; bez danych kontaktowych |
| `mart` | fakty i wymiary o opisanym ziarnie dla raportów; mapowanie użytkownik → kategorie dla RLS (R-13) | tylko to widzi raport (`gb_reader`) |

## Konsekwencje

- Każda transformacja ma swoje miejsce, a lineage (GB-08) wskazuje tabelę i klucz na każdym kroku.
- Rejestr przebiegów, plików i odrzuceń jest w `staging`, bo opisuje ładowanie. Kompletność źródeł liczymy z niego w `core`, bo korzystają z niej raporty (FR-28, NFR-10).
- Uprawnienia ustawiamy na poziomie schematów (GB-13): `gb_loader` zapisuje do staging, `gb_transform` czyta staging i zapisuje do core i mart, a `gb_reader` czyta tylko mart. W projekcie fizycznym (etap 6 GB-09) doszły dwie role tylko do odczytu mart: `gb_category_manager` z filtrem kategorii (R-13) i `gb_marketing` bez kolumn kosztów (NFR-04).
- Model startowy z GB-06 miał schemat `stg` i `audit`; zastąpiliśmy je strefami z tego ADR (migracja 001).
