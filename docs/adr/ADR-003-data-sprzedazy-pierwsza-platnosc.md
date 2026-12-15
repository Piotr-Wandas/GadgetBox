# ADR-003: Data przypisania sprzedaży — dzień pierwszego potwierdzenia płatności

| Pole | Wartość |
| --- | --- |
| Karta | GB-08 |
| Status | Przyjęta |
| Data | 8.12.2026 |
| Autor / recenzent | C / E |
| Aktualizacja | 8.12.2026, etap 3 projektu bazy: podstawa w katalogu FR, płatność jako osobna encja, reguła anulowania z katalogu |
| Podstawa | FR-01 i FR-02 (katalog GB-03 z 8.12), FR-ZAR-02 (INT-01), decyzja zarządu z 2.12.2026 (komentarz w karcie INT-01), FR-OBS-04 (INT-05) |

## Kontekst

Strona „Zasady obliczeniowe i wskaźniki KPI” i „Model BI” przypisują sprzedaż do daty złożenia zamówienia. FR-ZAR-02 oraz decyzja zarządu z 2.12 przypisują ją do dnia pierwszego potwierdzenia płatności, a wskaźniki zwrotów i reklamacji liczą okna 45 i 90 dni od tej samej daty. Zamówienie złożone 30.09 o 23:50 i opłacone 1.10 o 00:20 trafia do innego miesiąca w zależności od reguły.

## Opcje

| Opcja | Ocena |
| --- | --- |
| A. Data złożenia zamówienia | Znana od razu, ale liczy nieopłacone zamówienia w okresie i rozjeżdża się z decyzją zarządu |
| **B. Dzień pierwszego potwierdzenia płatności** | Zgodna z FR-ZAR-02 i definicją wskaźników zwrotów; zamówienie liczone raz, późniejsze płatności i korekty go nie przesuwają |
| C. Data wysyłki lub doręczenia | Odpowiada logistyce, nie sprzedaży; marketplace może jej nie podawać |

## Decyzja

Opcja B. Dzień sprzedaży = data pierwszego potwierdzenia płatności w strefie **Europe/Warsaw**.

- Płatność jest osobną encją (K-05). `core.sales_order` przechowuje oba znaczniki: `ordered_at` (złożenie) i `paid_at` (najwcześniejsza potwierdzona płatność); dopłaty i kolejne płatności go nie przesuwają. Data złożenia zostaje potrzebna do kosztu SCD2 (ADR-004) i analiz lejka.
- W mart dzień sprzedaży (`sale_date_key`) liczymy z `paid_at`, a datę złożenia udostępniamy jako `order_date_key`. Wdrożenie i test brzegowy po zatwierdzeniu projektu logicznego (etap 7, GB-13). Model startowy z GB-06 jeszcze liczy od złożenia zamówienia.
- Zamówienie bez potwierdzonej płatności nie jest sprzedażą. Zamówienie wymiany (0 zł, K-07) też nie jest sprzedażą.

## Konsekwencje

- Raporty zarządu, obsługi klienta, category managera i finansów używają tej samej daty, więc wskaźniki się zgadzają.
- Test brzegowy: zamówienie złożone przed północą i opłacone po północy liczy się w dniu płatności.
- Anulowanie: obowiązuje katalog (FR-02). Zamówienie anulowane **przed** płatnością nie jest sprzedażą, a anulowane **po** płatności zostaje w sprzedaży pierwotnej; zwrot pieniędzy to korekta w okresie zatwierdzenia (FR-08). Rozróżniamy to po historii statusów (K-06). FR-OBS-04 w INT-05 trzeba doprecyzować na „anulowane przed płatnością”. Model startowy z GB-06 pomija wszystkie anulowane; zmieniamy to w etapie 7.
- Strony „Zasady obliczeniowe i wskaźniki KPI” i „Model BI” trzeba zaktualizować (właściciele: A i E).
