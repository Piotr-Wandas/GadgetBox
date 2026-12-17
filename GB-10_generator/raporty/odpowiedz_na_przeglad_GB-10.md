# GB-10: odpowiedzi na przeglądy Ownera projektu

## Runda 3 (18.12.2026): DEF-10..DEF-12

Rozszerzono walidator i testy regresyjne bez zmiany formatu ani zawartości danych generatora v1.3.0.

| Zgłoszenie | Status | Co zmieniono | Dowód |
|---|---|---|---|
| DEF-10 niepełna walidacja spraw GB-12 | ✅ poprawione | Kontrola wymaganych kolumn, typów i kombinacji rozstrzygnięcie/metoda realizacji; numer i data wymiany sprawdzane z zamówieniem źródłowym; kwota/numer wymiany puste tam, gdzie nie mają zastosowania | 10/10 niezależnych mutacji wykrytych, w tym nadmiarowy nieobsługiwany typ i nieistniejące zamówienie wymiany |
| DEF-11 niepełna walidacja przekazania GB-11 | ✅ poprawione | Porównanie typu i daty zamówienia oraz daty płatności ze źródłowymi zamówieniami/statusami; kontrola horyzontu zdarzeń, domen i spójności logistycznej | 8/8 mutacji wykrytych, w tym data płatności w 2099 r., pusty czas płatności i zmiana typu zamówienia |
| DEF-12 brak walidacji identyfikatora RMA | ✅ poprawione | Obowiązkowy format RMA, jeden numer na sprawę, brak kolizji między sprawami niezależnie od kanału i typu; poprawne powtarzanie numeru na pozycjach sprawy | 3/3 mutacji wykryte: pusty identyfikator, błędny format, kolizja korekty z reklamacją |

### Retest rundy 3

Środowisko testowe: Python 3.12.16, NumPy 2.3.5, pandas 2.2.3 (nie jest to środowisko referencyjne przypięte w `requirements.txt`; CI uruchamia testy w środowisku referencyjnym).

- Walidacja wcześniej wygenerowanego pełnego zestawu v1.3.0: **83/83**, 39/39 oczekiwanych błędów kontrolnych.
- Walidacja próbki: **83/83**; okres niestandardowy: **81/81**.
- Testy regresyjne: **14/14**, w tym 21 niezależnych mutacji DEF-10..DEF-12.
- Integralność modelu wewnętrznego i kryteria odbioru pełnego zestawu: **32/32** i **12/12**.
- Powtarzalność próbki: **102/102** identycznych plików.
- Pliki nowych kontroli i testów: `kod/verify_contract.py`, `kod/test_regression.py`; nadal poza zakresem są integracyjne testy docelowego ETL i RZ-02 po GB-11.

## Runda 2 (v1.3.0): DEF-06..DEF-09

Wszystkie cztery zgłoszenia są poprawione. Walidator nie sprawdza już tylko rekordów, które są w plikach przekazania, ale sam wyznacza z dostaw oczekiwany komplet rekordów dla GB-11 i GB-12 i porównuje go z plikami 1:1. Każdy defekt ma test regresyjny odtwarzający opisaną manipulację.

| Zgłoszenie | Status | Co zmieniono | Dowód |
|---|---|---|---|
| DEF-06 korekty sprawdzane tylko sumą | ✅ poprawione | `verify_contract.py`: dla każdej pozycji niezależnie liczona alokacja FR-01 i porównanie kwoty, ilości, SKU (z oferty pozycji) i daty zgłoszenia (= dzień statusu `cancelled`) | test: przesunięcie 10 zł między pozycjami SKL-100010 przy tej samej sumie oraz ilość +1: oba wykryte |
| DEF-07 brak kontroli kompletności | ✅ poprawione | oczekiwany komplet: GB-11 = wszystkie pozycje zamówień nieanulowanych w horyzoncie dostaw; GB-12 = pozycje anulowanych po opłaceniu + sprawy dla wszystkich wymian; wykrywane braki, nadmiar i duplikaty | test: usunięcie wszystkich korekt SKL-100010 i pozycji SKL-100001/1 dla GB-11: oba wykryte |
| DEF-08 niekompletna lista gratisów | ✅ poprawione | nowy plik `przekazanie/GB-12_pozycje_bez_korekty.csv` z kompletem pozycji bezpłatnych; `przypadki_brzegowe.csv` opisany w README jako lista przykładów (po jednym na typ) | pełny zestaw: 13/13 pozycji; walidator porównuje listę 1:1 |
| DEF-09 korekta spoza horyzontu dostaw | ✅ poprawione | `export_contract.py`: przekazywane są tylko zdarzenia widoczne w dostawach; anulowanie po ostatniej dostawie nie daje korekty, a zamówienie trafia do GB-11 jako opłacone i niewysłane; reguła opisana w README | MP-047522 nie ma już korekty; kontrola horyzontu i test z datą po ostatniej dostawie |

Dodatkowo: test `FR-01` porównuje alokację generatora z niezależną implementacją walidatora na 20 000 losowych przypadkach i na przykładzie kontrolnym z Model BI.

### Wyniki na pełnym zestawie (v1.3.0)

- Walidacja kontraktu: **72/72** (`raport_zgodnosci_z_kontraktem_full.md`)
- Kryteria odbioru i integralność: **12/12** i **32/32** (`raport_licznosci_full.md`)
- Testy regresyjne: **11/11** (`wynik_testow_regresyjnych.txt`)
- Powtarzalność: **102/102** plików identycznych
- Pliki przekazania: GB-11 233 141 pozycji; GB-12 2545 korekt (1194 zamówienia), 380 spraw wymian, 13 pozycji bez korekty

### Do uzgodnienia

- Z autorem GB-12: czy pozycje z `GB-12_pozycje_bez_korekty.csv` mają trafiać do RMA bez kwoty, oraz akceptacja reguły horyzontu (korekta pojawia się dopiero w dostawie ze statusem `cancelled`).
- Reguła groszowa przy rozdziale rabatu: generator stosuje metodę największych reszt (FR-01), a strona Model BI mówi o „największej pozycji”. Potrzebna jedna decyzja dla obu.

## Runda 1 (v1.2.0): DEF-01..DEF-05, OBS-01..OBS-03

Zamknięte i potwierdzone retestem Ownera (70/70, 32/32, 12/12, 6/6, 101/101, CI zielone).
