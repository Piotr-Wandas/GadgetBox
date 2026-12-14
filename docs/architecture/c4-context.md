# C4 — poziom 1: kontekst systemu (GB-08)

Pokazuje, kto korzysta z rozwiązania GadgetBox i z jakich systemów pochodzą dane. Dane są syntetyczne: w projekcie systemy źródłowe zastępują generatory z GB-10, GB-11 i GB-12, ale kontrakty (GB-09, etap 5) odpowiadają rzeczywistym systemom sklepu.

![C4 kontekst](diagramy/c4-kontekst.png)

Rysunek generuje skrypt [diagramy/rysuj_architekture.py](diagramy/rysuj_architekture.py) (`python docs/architecture/diagramy/rysuj_architekture.py`, wymaga Pillow). Zmiany robimy w skrypcie, nie w obrazku.

## Źródła danych

Nazwy encji pochodzą z [modelu koncepcyjnego](../data-model/02-model-koncepcyjny.md).

| Źródło | Format | Encje modelu | Wymagania |
| --- | --- | --- | --- |
| Sklep internetowy | baza relacyjna (SQL) | klient i identyfikator w kanale, alias SKU (kod oferty), wersja ceny, promocja, zamówienie, pozycja, płatność, zmiana statusu | FR-01, FR-02, FR-05, FR-15, R-12 |
| Marketplace | baza relacyjna (SQL) | jak sklep, a do tego prowizja na pozycji | FR-01, FR-02, FR-05, FR-29 |
| ERP / WMS | CSV | kategoria, marka, produkt, SKU, składnik zestawu, alias SKU (EAN), wersja kosztu, magazyn, dostarczony plik i migawka zapasu, przyjęcie, paczka z pozycjami, sztuka | FR-04, FR-05, FR-19–FR-24, FR-27 |
| Analityka WWW | JSON | sesja, zdarzenie (ze statusem zgody), koszyk, kampania | FR-11–FR-14, FR-18, R-09, NFR-05 |
| Platformy reklamowe (**dodane w etapie 3**, K-18) | CSV | koszt kampanii | FR-16, FR-17 |
| Przewoźnicy | JSON (odpowiedź API) | paczka: przewoźnik, daty, obiecany termin, region, koszt | FR-20, FR-21, FR-29 |
| System RMA | tabele | sprawa, pozycja sprawy, przyczyna (kod źródłowy), zmiana statusu sprawy, sztuka | FR-25–FR-28, FR-OBS-07 |
| Plan finansowy | tabela | plan sprzedaży | FR-07 |

## Odbiorcy

| Rola | Karta | Co dostaje | Ograniczenie |
| --- | --- | --- | --- |
| Zarząd | INT-01 | sprzedaż, marża, plan, YoY, zwroty | — |
| Category manager | INT-02 | ranking, ABC, marża i zwroty według SKU | tylko własne kategorie (R-13) |
| Marketing i e-commerce | INT-03 | konwersja, lejek, CAC, ROAS | bez kosztu zakupu i marży netto (NFR-04) |
| Magazyn i logistyka | INT-04 | stany, braki, dni zapasu, zalegające, terminowość | — |
| Obsługa klienta i reklamacje | INT-05 | wskaźniki zwrotów i reklamacji, przyczyny, sprawy | bez danych osobowych (NFR-04) |
| Finanse | INT-06 | sprzedaż netto vs plan, marża, korekty, rentowność, wyjaśnienie rozbieżności względem źródła (FR-30) | — |

## Granice systemu

- GadgetBox tylko **odczytuje** systemy źródłowe i niczego do nich nie zapisuje (poza zakresem etapu).
- Dane osobowe (imię, nazwisko, e-mail, telefon, adres, login, opis zgłoszenia) nie wychodzą poza strefę staging (NFR-04, ADR-006).
- Zdarzenia bez zgody nie trafiają do lejka ani do atrybucji (NFR-05).
- Przelewy refundacji, wypłaty i system płatności są poza zakresem etapu.
- Odświeżanie jest wsadowe, co najmniej raz dziennie. Dane magazynu za dzień D są gotowe do 7:00 D+1 (NFR-10). Brak danych w czasie rzeczywistym (poza zakresem etapu).
