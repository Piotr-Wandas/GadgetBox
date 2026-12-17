# GB-10: odpowiedzi na przeglądy Ownera projektu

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
