# ADR-004: SCD2 dla kosztu i ceny SKU oraz segmentu klienta

| Pole | Wartość |
| --- | --- |
| Karta | GB-08 (decyzja), GB-09 (model), GB-26 (wdrożenie) |
| Status | Przyjęta |
| Data | 8.12.2026 |
| Autor / recenzent | C / B |
| Aktualizacja | 8.12.2026, etap 3 projektu bazy: dodana cena SKU, segment B2C/B2B, zasada braku kosztu z FR-04; 12.12.2026: koszt niepełny po odpowiedziach zespołu |
| Podstawa | NFR-08 (historia kosztów niezmienna), Zasady KPI pkt 4 i 6, GB-26 |

## Kontekst

Marża historyczna nie może się zmienić po nowej dostawie (NFR-08: „historyczna marża bez zmian co do grosza”). Koszt średnioważony SKU zmienia się z każdą dostawą, a klient może zmienić segment (B2C → B2B). Raport musi przypisać sprzedaży koszt i segment obowiązujące w dniu złożenia zamówienia.

## Opcje

| Opcja | Ocena |
| --- | --- |
| SCD1 (nadpisanie) | Proste, ale zmienia historyczną marżę i segment — narusza NFR-08 |
| Koszt zapisany tylko na pozycji sprzedaży | Marża historyczna stała, ale nie ma historii kosztu do wyceny zapasu i do zestawów |
| **SCD2 (nowy wiersz z okresem ważności)** | Pełna historia; fakt wskazuje wersję obowiązującą w dniu zdarzenia |
| Migawka kosztu na każdy dzień | Dużo wierszy (2 000 SKU × 730 dni), bez zysku nad SCD2 |

## Decyzja

SCD2 dla:

- **kosztu produktu (SKU):** `valid_from`, `valid_to`, `is_current`, koszt średnioważony; wersja wybierana na **dzień złożenia zamówienia** (tak jak w Zasadach KPI). Koszt zestawu = suma kosztów składników z ich wersji na ten sam dzień;
- **ceny SKU w kanale:** cena katalogowa z tym samym układem pól (NFR-08: „koszty i ceny w SCD2”);
- **klienta:** segment B2C albo B2B z tym samym układem pól. Gość to nie segment: zamówienie bez rozpoznanego klienta nie ma klienta (K-13), a „gość / zarejestrowany” to cecha zamówienia (etap 4).

Dodatkowo pozycja sprzedaży w core zapisuje skopiowany koszt jednostkowy (`unit_cost_pln`), żeby uzgodnienie marży nie zależało od złączenia z wymiarem.

## Konsekwencje

- Okresy wersji nie mogą na siebie nachodzić; test granicy okresu w GB-26.
- Brak kosztu nie oznacza 0 zł (FR-04, NFR-11): pozycja zostaje w sprzedaży z pustym kosztem i oznaczeniem, marżę liczymy tylko z pozycji z kosztem, a raport pokazuje liczbę pozycji bez kosztu. Wpis trafia do `reject_log` jako rozbieżność (ADR-005), a GB-18 pokazuje je na liście pozycji bez kosztu.
- Koszt z przyjęcia bez transportu albo cła jest „niepełny” (`is_complete = false` w wersji kosztu). Sprzedaż zostaje, ale marży takiej pozycji nie liczymy, a raport pokazuje ją razem z pozycjami bez kosztu.
- Wymiar produktu ma rekord specjalny `-1` „nieznane SKU” dla nieznanych SKU, a nie zgadywany koszt.
