# GB-11 — generator zdarzeń, magazynu i kosztów

Wersja 1.1.0, sprint S1. Prowadzi B, przegląd D. Wymagania R-01 i DATA-01.
[Kontrakt GB-09](../docs/data-model/05-kontrakty-zrodel.md) oraz
[instrukcja GB-10](../GB-10_generator/kod/README.md).
Do uruchomienia generatora nie potrzeba bazy PostgreSQL.

## Jak odtworzyć próbkę

Uruchom PowerShell w katalogu GadgetBox. Użyj Pythona 3.12. Jeśli nie masz
środowiska, utwórz je poleceniem `python -m venv .venv`. Wybierz nowe katalogi
wynikowe przy każdej generacji. Po błędzie przerwij wykonywanie poleceń.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r GB-11_generator/kod/requirements.txt
& $py -m unittest discover -s GB-11_generator/kod -v
$src = 'GB-10_generator/dane_sample'
$out = 'data/gb11_sample'
& $py GB-11_generator/kod/generate.py --gb10 $src --out $out --events 20000 --seed 20261201
& $py GB-11_generator/kod/verify.py --gb10 $src --out $out
```

Obie komendy GB-11 uruchamiają w osobnym procesie walidator GB-10 z repozytorium.
Potrzebne jest kompletne wejście GB-10 v1.3.0, w tym model, przekazanie,
dostawy i testy negatywne. Sprawdzamy m.in. komplet pozycji, czasy płatności,
wysyłek i doręczeń oraz zgodność danych logistycznych w obrębie zamówienia
(DEF-07 i DEF-11). Brak jednej pozycji blokuje generację.

## Pełna historia i przekazanie do GB-16

```powershell
$py = '.\.venv\Scripts\python.exe'
$src = 'data/gb10_qa'
$out = 'data/gb11_qa'
& $py GB-10_generator/kod/generate_sales.py --preset full --out $src
& $py -I -X utf8 GB-10_generator/kod/verify_contract.py $src --full --raport data/gb10_qa.md
& $py GB-11_generator/kod/generate.py --gb10 $src --out $out --events 1000000 --seed 20261201
& $py GB-11_generator/kod/verify.py --gb10 $src --out $out --full
```

Przekaż oba katalogi z jednego przebiegu, osobno GB-10 i GB-11. Dla uzgodnionego
gotowego wejścia GB-10 pomiń generowanie sprzedaży i ustaw właściwe `$src`.
Zachowaj `parametry.json`, `raport.json`, `control_cases.csv` oraz manifesty.
Weryfikuj konkretną parę przez ponowne wykonanie ostatniego polecenia. Sprawdź
kod wyjścia, `input_hashes` i `manifest_list_sha256`. Po zmianie wejścia
wygeneruj nową parę. Nie dołączaj pełnych danych do commitu.

Do zwykłego importu służą wyłącznie podkatalogi `dostawy`. Scenariusze
`testy_negatywne` uruchamiaj niezależnie w środowisku testowym.
Błędy rekordów w zwykłych dostawach są opisane w plikach kontrolnych.

## Wyniki lokalnej weryfikacji wersji 1.1.0

| Miara | Próbka | Pełna historia |
| --- | ---: | ---: |
| Kontrole wejścia GB-10 | 83/83 | 83/83 |
| Dni ze stanami | 122 | 730 |
| Pliki stanów | 366 | 2 190 |
| Wiersze stanów | 138 941 | 6 164 861 |
| Poprawne zdarzenia | 20 366 | 1 004 579 |
| Zakupy | 1 662 | 60 735 |
| Przypadki kontrolne GB-11 w dostawach | 17 | 17 |

| Plik w dostawie pełnej | Surowe wiersze z przypadkami kontrolnymi |
| --- | ---: |
| web/sessions.jsonl | 209 716 |
| web/events.jsonl | 1 004 581 |
| web/carts.jsonl | 143 541 |
| erp/stock_W1.csv, stock_W2.csv, stock_W3.csv łącznie | 6 164 861 |
| erp/goods_receipts.csv | 26 947 |
| ads/campaign_costs.csv | 2 193 |
| erp/shipments.csv | 106 441 |
| erp/shipment_lines.csv | 233 070 |
| erp/item_units.csv | 134 820 |
| carrier/shipment_status.jsonl | 211 981 |

Pełne stany obejmują 01.12.2024–30.11.2026. Dodatkowy dzień 01.12.2026
zamyka logistykę. Surowe paczki obejmują jedną dodatkową paczkę testową B-04.
W liczbie poprawnych zdarzeń pomijamy T-05 i B-13. RZ-01 zachowuje zdarzenie.
Próbka obejmuje stany od 01.08.2026 do 30.11.2026.

- [Raport próbki](raporty/sample.json) i [raport pełny](raporty/full.json).
- [Kontrole próbki](raporty/control_cases_sample.csv) i [kontrole pełne](raporty/control_cases_full.csv).
- [Wynik testów](raporty/testy.txt) i [workflow GB-11](../.github/workflows/gb11-generator.yml).
- [Pierwszy dzień próbki](raporty/przyklad/2026-08-01/manifest.json) oraz
  [dzień wysłania P1](raporty/przyklad/2026-10-15/manifest.json) to wycinki do inspekcji.
  Do sprawdzenia relacji między dniami potrzebujesz całej próbki.

Pomiary wykonano pod Linuksem, Python 3.12.16, NumPy 2.3.5 i pandas 2.2.3.
Środowisko referencyjne GB-10 używa innych wersji. Pliki z końcówką
`_windows` dotyczą osobnych uruchomień. Przed ich użyciem sprawdź wersję
`gb11` w raporcie oraz zgodność skrótów z wybraną parą danych.

## Jak sprawdzić wynik

```powershell
$r = Get-Content "$out/raport.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$r | Select-Object result, gb11, valid_events, stock_days, stock_files, stock_rows
$r.multi | ConvertTo-Json -Depth 8
$r.balance
$r.rz02_gb10
Import-Csv "$out/control_cases.csv" -Encoding UTF8 | Format-Table -AutoSize
$stock = Import-Csv "$out/dostawy/$($r.first)/erp/stock_W1.csv"
$stock | Where-Object { $_.sku_code -eq $r.zero[2] }
@($stock | Where-Object { $_.sku_code -eq $r.absent[2] }).Count
```

W pełnej historii 01.12.2024 w W1 SKU GLO-AUR-00971-GRY ma jawny wiersz
z czterema zerami. SKU GLO-CAB-01049-GRN nie ma wiersza (B-05).
Brak pomiaru nie zmienia stanu w symulacji.

## Zakres poprawek po przeglądzie PR 10

| Defekt GB-11 | Kontrola lub przykład |
| --- | --- |
| 01 | Walidator GB-10 wykrywa usunięcie pozycji 1 SKL-100001 i zmianę danych logistycznych. |
| 02 | Koszt przewoźnika jest kwotą tekstową od 0.00 do 999999999999.99 z dwiema cyframi po kropce. Przed naliczeniem jest null. W symulacji naliczenie następuje przy doręczeniu. |
| 03 | Wykazy dzienne, zbiorczy CSV i faktyczne przypadki są porównywane według źródła, pliku, klucza i kodu. |
| 04 | P1–P4 sprawdzają podział pozycji, ilości, koszt w groszach oraz terminowość obu paczek w czasie Europe/Warsaw. |
| 05 | CI sprawdza GB-10, testy regresji, dwie generacje i walidacje oraz identyczność wszystkich plików. Pełny przebieg jest tygodniowy lub ręczny. |
| 06 | Przy braku zapasu przyjęcie kosztuje tyle co cel. Przy dodatnim stanie przyjmujemy tyle samo sztuk po cenie równej dwukrotności celu pomniejszonej o starą średnią. |
| 07 | Walidator odtwarza stan otwarcia, przyjęcia, wydania i przesunięcia. Zmiana stanu z 65 na 1065 bez przyjęcia jest błędem nawet po przeliczeniu skrótu. |
| 08 | Poprawiono tekst o zakupach w sklepie internetowym i sprawdzono styl Markdown. |

### Przypadki dla GB-16

- T-02, T-03, T-04, T-05 obejmują błędną flagę, brak ilości, konflikt i typ
  zdarzenia. Osobne dostawy T-01, T-06, T-07 sprawdzają nagłówek, skrót i oznaczenie danych syntetycznych.
- B-04, B-05, B-08, B-09, B-13, B-14, B-15 obejmują nadmiar sztuk, brak pomiaru,
  czas doręczenia, rezerwację, brak sesji, nieznaną kampanię i nieznaną paczkę.
- RZ-01, RZ-03, RZ-05, RZ-06 i RZ-08 obejmują nieznaną ofertę, nieznaną kampanię
  w sesji, rozbieżność przewoźnika, dostępności i identyczną kopię kosztu.
- RZ-09 zachowuje poprawną flagę `false` dla niepełnego kosztu. T-02 dotyczy
  wadliwego typu flagi. Dla RZ-02 pole `rz02_gb10` łączy klucze z obu kanałów
  GB-10 ze sprawdzeniem braku przyjęć SKU. Faktyczny brak wersji kosztu
  i wynik obliczenia marży należy sprawdzić po transformacji.
- B-16 wymaga testu powiązania z pozycją obcego zamówienia. W pliku pozycji
  paczek są tylko `shipment_id`, `line_no` i `quantity`. Numer pozycji jest
  lokalny dla zamówienia. Propozycja dla GB-16 to kontrolowane błędne powiązanie
  w teście transformacji i sprawdzenie odrzucenia przed publikacją.
  Zobacz [test bazy](../db/checks/t_e7_06_poprawki_gb09.sql).
  Uzgodnienie z GB-16, kontrola rzeczywistych odrzuceń i niezależny przegląd D pozostają otwarte.

### Założenia do potwierdzenia przez D

Sesja bez zgody ma tylko zdarzenie rozpoczęcia i puste UTM. Zakup dotyczy
opłaconej, nieanulowanej sprzedaży w sklepie i ma czas złożenia zamówienia.
SKL-000123 wiąże oferty OF-A i OF-B z SKU-A i SKU-B.

GB-10 podaje czas pierwszego nadania i ostatniego doręczenia na zamówieniu.
Pośrednie czasy oraz dostawę drugiej paczki do automatu przyjęto w symulacji
na podstawie scenariuszy SQL. P1 z W1 kosztuje 12 PLN, P2 z W2 kosztuje 10 PLN.
SKL-000125 rozdziela pierwszą pozycję między P3 i P4. Z 21 PLN przypada
17 i 4 PLN na pozycje, według wartości netto po rabatach. P4 ma czas doręczenia
23.10.2026 o 11.00 z GB-10. Przykład SQL używa 12.00.
Jeśli sposób dostawy musi być jednakowy dla obu paczek, potrzebna jest decyzja
o interpretacji pola w przekazaniu GB-10.

Dla SKU bez przyjęć symulowany stan otwarcia w magazynie pokrywa wydania
i bufor pięciu sztuk. Przy otwarciu z przyjęcia poza SKU-A po jednej trzeciej
pełnych sztuk z W1 trafia do W2 i W3. Przykład zera przenosi resztę
z W1 do W2. Zestawy wynikają z dostępnych sztuk składników. Bilans końcowy
obejmuje też pozostałości po wycofaniu SKU i końcowy dzień logistyki.
Przesunięcia są wewnętrzne, więc nie zmieniają sumy stanów fizycznych.
