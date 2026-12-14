# C4 — poziom 2: kontenery (GB-08)

Pokazuje, z jakich części składa się rozwiązanie i jak dane między nimi przepływają. Odpowiada kartom: generatory GB-10–GB-12, import GB-14, GB-16 i GB-18, baza GB-13, raport GB-15 i GB-24.

![C4 kontenery](diagramy/c4-kontenery.png)

Rysunek generuje skrypt [diagramy/rysuj_architekture.py](diagramy/rysuj_architekture.py).

## Kontenery

| Kontener | Technologia | Odpowiedzialność | Rola w bazie |
| --- | --- | --- | --- |
| Generatory | skrypty zespołu (GB-10–GB-12) | powtarzalne dane ze stałym ziarnem losowania; celowe błędy oznaczone jako przypadki kontrolne | — |
| Import (ETL) | skrypty ładowania | odczyt źródeł, `run_id`, rejestr dostarczonych plików, liczności (odczytane = przyjęte + odrzucone), odrzucenia techniczne | `gb_loader` (zapis tylko do staging) |
| staging | PostgreSQL 17, schemat `staging` | kopia źródeł z kluczami źródłowymi i `run_id`; `load_run`, `load_count`, `load_file`, `reject_log`; jedyne miejsce z danymi osobowymi | zapis: `gb_loader`; odczyt: `gb_transform` |
| core | schemat `core` | walidacja biznesowa, klucze globalne, aliasy SKU i klientów, SCD2, historia statusów, powiązania sprzedaż–paczki–RMA, korekty, kalendarz, kompletność źródeł; klient jako klucz pseudonimizowany | `gb_transform` |
| mart | schemat `mart` | fakty i wymiary o opisanym ziarnie, miary bazowe, mapowanie użytkownik → kategorie dla RLS; bez danych osobowych | zapis: `gb_transform`; odczyt: `gb_reader` |
| Raport BI | narzędzie wybrane na Review (ADR-001) | miary KPI zgodne ze słownikiem GB-04, filtry, RLS kategorii (R-13) | `gb_reader` |
| Repozytorium Git | Git | migracje SQL, skrypt uruchomieniowy, skrypty generatorów i ładowania, model BI jako tekst (NFR-06) | — |

## Kto generuje które źródło

| Generator | Źródła |
| --- | --- |
| GB-10 | relacyjne źródło sklepu i marketplace; katalog ERP (kategorie, marki, produkty, SKU, zestawy, EAN) |
| GB-11 | zdarzenia WWW, magazyn ERP/WMS (stany, przyjęcia z kosztem, paczki z pozycjami), pliki przewoźników, koszty kampanii |
| GB-12 | system RMA i plan sprzedaży |

Paczki i koszty kampanii przypisaliśmy do GB-11, bo ten generator ma już magazyn i ruch na stronie (kampanie). Autor GB-11 potwierdza to przy przeglądzie kontraktów w etapie 5.

## Gdzie trafiają rekordy z błędami

| Rodzaj błędu | Przykład | Kto wykrywa | Skutek |
| --- | --- | --- | --- |
| techniczny | zły typ, brak klucza, duplikat klucza w pliku | import (ETL → staging) | rekord nie trafia do tabeli staging; wpis w `reject_log` |
| biznesowy | pozycja bez zamówienia, nieznany status, 4 zwrócone sztuki przy 3 sprzedanych, brak wiersza w dostarczonym pliku stanów | transformacja staging → core | rekord zostaje w staging, nie trafia do core; wpis w `reject_log` z tym samym `run_id` (przy brakującym wierszu: klucz dzień × magazyn × SKU, którego zabrakło) |
| brak danych referencyjnych | nieznany SKU, brak wersji kosztu | transformacja staging → core | rekord **trafia** do core z SKU „nieznany” albo z pustym kosztem i oznaczeniem; wpis w `reject_log` z rodzajem „rozbieżność” (rekord przyjęty, NFR-11). Dzięki temu suma sprzedaży zgadza się ze źródłem (NFR-02) |

Szczegóły zasad: ADR-005. Role i uprawnienia tworzy GB-13. Strefy uzasadnia ADR-002.
