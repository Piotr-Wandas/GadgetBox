# GB-10 v1.1.0 – generator danych sprzedaży GadgetBox

Powtarzalny generator syntetycznych danych. Wynik jest zgodny z **kontraktem źródeł (etap 5, GB-09)**:
dostawy `dostawy/<dzień danych>/` z podkatalogami `shop/`, `marketplace/`, `erp/`, manifestem (`"synthetic": true`, SHA-256),
ładowaniem przyrostowym (`updated_at`), przypadkami kontrolnymi (`control_cases.csv`) i dostawami negatywnymi.
Dane są fikcyjne (e-maile w domenie `example.test`).

## Wymagania

Python 3.10+, `numpy` i `pandas` (`pip install -r requirements.txt`). Strefa `Europe/Warsaw` (`zoneinfo`; na Windows `pip install tzdata`).

## Uruchomienie

```bash
python generate_sales.py --preset full   --out out/full     # pełny zestaw (ok. 30 s)
python generate_sales.py --preset sample --out out/sample   # próbka 2026-08-01..2026-11-30, 3000 zamówień (ok. 1,5 s)
python verify_contract.py out/full --full                   # symulacja importu: typy, klucze, T/B/RZ, przypadki kontrolne
python verify_output.py out/full/model_wewnetrzny           # kryteria wolumenowe karty GB-10 + raport liczności
python test_reproducibility.py --preset sample              # dwa uruchomienia = identyczne SHA-256 wszystkich plików
```

## Układ wyniku

```text
dostawy/<RRRR-MM-DD>/manifest.json
dostawy/<RRRR-MM-DD>/shop/         orders, order_lines, payments, order_status_history, customers, offers, prices, promotions, control_cases
dostawy/<RRRR-MM-DD>/marketplace/  jak wyżej (customer_ref = login kupującego, prowizje, kody promocji MP-…)
dostawy/<RRRR-MM-DD>/erp/          categories, brands, products, skus, bundle_components, sku_ean, control_cases
testy_negatywne/                   T-01 brak kolumny, T-06 zły skrót pliku, T-07 manifest bez "synthetic"
przekazanie/                       pliki wejściowe dla GB-11 i GB-12 oraz lista przypadków brzegowych
model_wewnetrzny/                  płaski model roboczy generatora (źródło raportów liczności)
```

Pełny zestaw ma trzy dostawy: 2026-10-31 (stan początkowy i dane do tego dnia), 2026-11-30 (przyrost listopada), 2026-12-01
(przyrost dnia). Dzięki temu zmiana segmentu klienta (SCD2), statusy i płatności pojawiają się jako przyrosty, tak jak w produkcji.

## Parametry (preset `full`)

`--seed 20261201`, `--start 2024-12-01`, `--end 2026-11-30` (24 miesiące), `--orders 110000`, `--products 2000`, `--brands 30`.
Ten sam seed i parametry dają bajt w bajt te same pliki.

## Założenia i zgodność z kontraktem

- Formaty: CSV UTF-8 bez BOM, `,`, `"`, koniec linii `\n`; kwoty netto jako tekst `12.00`; czas ISO 8601 z offsetem; brak wartości = pusty ciąg.
- `order_net_pln` = suma (ilość × cena − rabat pozycji) − rabat koszyka, bez dostawy (RZ-07). `product_discount_pln` to kwota dla całej pozycji.
- Płatność: `amount_gross_pln` = (netto zamówienia + dostawa) × 1,23, zaokrąglone do grosza. Tylko potwierdzone płatności; wymiany nie mają płatności.
- Marketplace: prowizja na zamówieniu, na pozycjach, w obu miejscach albo wcale (FR-29, RZ-10); część e-maili klientów pusta (maskowanie); kody promocji z prefiksem `MP-`.
- Przykłady z etapów 4–7 (SKL-000123, SKL-000125, MP-000777, K-501 B2C→B2B od 1.11, DEMO-10) są w danych, gdy okres obejmuje 2026-08-01..2026-11-05.
- Przypadki kontrolne: wiersze z prefiksem `ERR-`/`ERR-MP-`, wpisane do `control_cases.csv` (źródło, plik, klucz, oczekiwany kod). Pokryte: T-02..T-05, B-01, B-02, B-07, B-12, RZ-01, RZ-07, RZ-08, RZ-10; RZ-02 dotyczy SKU z flagą `MISSING_COST` (weryfikuje etap 7).
- Koszty zakupu **nie** są w ERP: wersje kosztu powstają ze średniej ważonej przyjęć z GB-11. `przekazanie/GB-11_koszty_sku.csv` to wzorzec; 6 SKU `MISSING_COST` nie może mieć przyjęć.
- Wymiany (`order_type = exchange`) niosą `rma_case_number`; sprawy ma utworzyć GB-12 z `przekazanie/GB-12_sprawy_do_wygenerowania.csv` (także korekty płatności dla anulowań po opłaceniu).
- Poza zakresem GB-10: ruch WWW, magazyn, przesyłki, reklamacje (GB-11, GB-12).
- Średnio 1,76 pozycji na zamówienie (kontrakt zakłada ok. 2,4); liczba zamówień ≥ 100 000 jest spełniona.
