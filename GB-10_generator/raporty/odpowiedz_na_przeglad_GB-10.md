# GB-10 v1.2.0: odpowiedź na przegląd Ownera projektu

Wszystkie zgłoszenia są poprawione. Każdy defekt ma test regresyjny w `kod/test_regression.py`,
uruchamiany automatycznie w CI (`.github/workflows/gb10-generator.yml`).

| Zgłoszenie | Status | Co zmieniono | Dowód |
|---|---|---|---|
| DEF-01 korekty bez rabatu koszyka | poprawione | `export_contract.py`: rabat koszyka rozdzielany na pozycje metodą największych reszt (FR-01, co do grosza); suma korekt = `order_net_pln` | kontrola „suma korekt netto zamówienia = order_net_pln”: 1195 zamówień, 0 niezgodnych |
| DEF-02 korekty 0,00 zł | poprawione | pozycje bezpłatne (gratis) nie dostają korekty; są wypisane w `przypadki_brzegowe.csv` z tagiem `FREE_LINE_NO_CORRECTION` | 2546 korekt, 0 zerowych; walidator odrzuca kwotę ≤ 0 |
| DEF-03 RZ-07 tylko w bieżącej dostawie | poprawione | `verify_contract.py`: RZ-07, B-07 i RZ-10 liczone na stanie skumulowanym dla każdego zamówienia zmienionego w dostawie | test: aktualizacja SKL-100001 (+1,00 zł) bez pozycji, wykryty RZ-07, walidacja niezaliczona |
| DEF-04 sztuczne pokrycie RZ-02 | poprawione | RZ-02 uznany za pokryty tylko, gdy przypadek jest w `control_cases.csv` i wskazuje pozycję z SKU `has_receipts=false`; nowa osobna kontrola | test: usunięcie przypadków RZ-02 powoduje niezaliczenie |
| DEF-05 krótki okres bez SCD2 | poprawione | generator zawsze tworzy co najmniej jedną zmianę segmentu, gdy są ≥ 2 dostawy (zawsze); walidator wymaga jej tylko w takim przypadku | `--start 2026-09-01 --end 2026-09-30`: 68/68 |
| OBS-01 wolumen pozycji | poprawione | rozkład liczby pozycji B2C zmieniony; nowe kryterium odbioru ≈ 240 000 (±10%) | 241 196 pozycji sprzedaży, 2,19 na zamówienie; kryteria 12/12 |
| OBS-02 brak testów w CI | poprawione | workflow: sample, walidacja kontraktu, integralność, powtarzalność, regresja i negatywne (T-06), kontrole plików GB-11 i GB-12; pełny preset co tydzień i na żądanie | zakładka Actions, workflow „GB-10 Generator” |
| OBS-03 wersje środowiska | poprawione | `requirements.txt` z przypiętymi wersjami, `.python-version` = 3.13; zakres gwarancji opisany w README | `raport_powtarzalnosci.md`: 101/101 plików identycznych |

## Wyniki na pełnym zestawie

- Walidacja kontraktu: 70/70 (`raport_zgodnosci_z_kontraktem_full.md`).
- Kryteria odbioru i integralność: 12/12 i 32/32 (`raport_licznosci_full.md`).
- Testy regresyjne: 6/6 (`wynik_testow_regresyjnych.txt`).

## Uwagi

- Dane zmieniły się względem v1.1.0, bo zwiększyliśmy liczbę pozycji. Przykład SKL-100056 z przeglądu ma teraz inne wartości; reguła jest sprawdzana dla wszystkich zamówień.
- Faktyczny brak wersji kosztu dla RZ-02 nadal potwierdza etap 7 po integracji z GB-11.
- Pozycje bezpłatne w anulowaniach po opłaceniu: do uzgodnienia z autorem GB-12, czy mają trafiać do RMA bez kwoty. Na razie są tylko w liście przypadków brzegowych.
