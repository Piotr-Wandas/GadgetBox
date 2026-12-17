# Raport liczności – GB-10 (generator sprzedaży)

- Wersja generatora: 1.2.0 (Python 3.13.18, numpy 2.5.3)
- Parametry: seed=20261201, okres 2024-12-01 – 2026-11-30, zamówienia=110000, produkty=2000, marki=30, preset=full
- Polecenie: `python generate_sales.py --preset full --out <katalog>`

## Kryteria odbioru

| Kryterium | Wynik | Wartość |
|---|---|---|
| Okres ≥ 24 miesięcy | ✔ | 24 miesięcy kalendarzowych, 730 dni |
| Zamówienia sprzedaży ≥ 100 000 | ✔ | zamówień sprzedaży: 110 004, w tym opłaconych: 106 921 |
| Pozycje zamówień ≈ 240 000 (kontrakt GB-09, tolerancja ±10%) | ✔ | pozycji zamówień sprzedaży: 241 196, średnio 2.19 na zamówienie |
| Produkty ≥ 2 000 | ✔ | 2000 produktów, 3407 SKU |
| Kategorie ≥ 8 | ✔ | 8 kategorii, 41 podkategorii |
| Marki ≥ 30 | ✔ | 30 marek w produktach |
| Klienci B2B i B2C | ✔ | B2C: 102862, B2B: 7142 |
| Sklep i marketplace | ✔ | sklep: 63637, marketplace: 46367 |
| Klienci-goście | ✔ | zamówień gości: 16066 |
| Promocje | ✔ | pozycji z promocją produktową: 35826, zamówień z kuponem: 17541 |
| Sezonowość (listopad/grudzień ≥ 1,3× średniej miesięcznej) | ✔ | indeks listopad 1.38, grudzień 1.15 |
| Przypadki brzegowe (wszystkie typy występują) | ✔ | 11 typów, SKU: {'EAN_CHANGED': 29, 'MISSING_COST': 6} |

## Liczności plików

| Plik | Wierszy |
|---|---|
| brands.csv | 30 |
| bundle_components.csv | 143 |
| categories.csv | 8 |
| customers.csv | 38 548 |
| erp_cost_history.csv | 10 008 |
| order_items.csv | 241 576 |
| orders.csv | 110 384 |
| products.csv | 2 000 |
| promotions.csv | 71 |
| sample_ids.csv | 37 |
| sku_price_history.csv | 8 992 |
| skus.csv | 3 407 |
| subcategories.csv | 41 |

## Kontrole integralności i spójności

| Grupa | Kontrola | Wynik | Szczegóły |
|---|---|---|---|
| Integralność | Unikalność orders.order_id | ✔ | duplikaty: 0 |
| Integralność | Unikalność order_items.order_item_id | ✔ | duplikaty: 0 |
| Integralność | Unikalność skus.sku_id | ✔ | duplikaty: 0 |
| Integralność | Unikalność skus.sku_code | ✔ | duplikaty: 0 |
| Integralność | Unikalność products.product_id | ✔ | duplikaty: 0 |
| Integralność | Unikalność customers.customer_id | ✔ | duplikaty: 0 |
| Integralność | Unikalność brands.brand_id | ✔ | duplikaty: 0 |
| Integralność | Unikalność i poprawność cyfry kontrolnej EAN | ✔ | EAN: 3347 |
| Integralność | Zestawy nie mają EAN, pozostałe SKU mają | ✔ |  |
| Integralność | Każda pozycja wskazuje istniejące zamówienie | ✔ | naruszeń: 0 |
| Integralność | Każda pozycja wskazuje istniejący SKU i produkt (zgodne ze słownikiem SKU) | ✔ | naruszeń: 0 |
| Integralność | Każde zamówienie ma co najmniej 1 pozycję | ✔ | bez pozycji: 0 |
| Integralność | Brak zdublowanego SKU w jednym zamówieniu | ✔ | duplikatów: 0 |
| Integralność | Hierarchia kategoria → podkategoria → produkt → SKU i marki spójne | ✔ | naruszeń: 0 |
| Integralność | customer_id w zamówieniach istnieje w customers | ✔ | naruszeń: 0 |
| Integralność | Składniki zestawów istnieją w SKU | ✔ |  |
| Integralność | Zamówienia wymiany wskazują istniejące zamówienie i pozycję | ✔ | wymian: 380 |
| Spójność | Daty zamówień w zadanym okresie | ✔ | naruszeń: 0 |
| Spójność | Płatność nie wcześniej niż złożenie zamówienia | ✔ | naruszeń: 0 |
| Spójność | Obiecany termin dostawy nie wcześniej niż złożenie | ✔ | naruszeń: 0 |
| Spójność | Klient zarejestrowany nie później niż jego zamówienie | ✔ | naruszeń: 0 |
| Spójność | Wymiana po zamówieniu pierwotnym | ✔ |  |
| Spójność | Statusy „złożone” bez płatności i „opłacone” z płatnością | ✔ | naruszeń: 0 |
| Spójność | Wysłane/doręczone bez płatności tylko dla pobrania i odroczonego przelewu B2B | ✔ | naruszeń: 0 |
| Spójność | Wymiany: cena 0 zł i brak płatności | ✔ |  |
| Spójność | Sprzedaż tylko w okresie aktywności produktu (premiera–wycofanie) | ✔ | naruszeń: 0 |
| Spójność | Marketplace sprzedaje tylko SKU z ofertą | ✔ | naruszeń: 0 |
| Spójność | Cena katalogowa pozycji zgodna z historią cen na dzień zamówienia | ✔ | naruszeń: 0 (pominięto 7 pozycji kontrolnych z narzuconą ceną) |
| Spójność | Cena po rabacie i wartość pozycji = ilość × cena (tolerancja 1 gr na zaokrąglenie) | ✔ | naruszeń: 0 |
| Spójność | Rabat zamówienia nie przekracza 50% wartości pozycji | ✔ | naruszeń: 0 |
| Spójność | Prowizja marketplace tylko dla niezanulowanych zamówień marketplace | ✔ |  |
| Spójność | Zamówienia kontrolne CTL-0001..0004 zgodne z przykładami z wymagań (FR-01, NFR-09, Model BI, FR-02) | ✔ |  |

## Struktura sprzedaży

- Sprzedaż netto opłaconych zamówień (po rabacie zamówienia, bez dostawy): 78 442 264.79 zł; AOV: 733.65 zł
- Kanał: shop: 63637 (57.8%), marketplace: 46367 (42.2%)
- System źródłowy: shop: 63637 (57.8%), allegro: 33386 (30.3%), amazon: 12981 (11.8%)
- Typ klienta: B2C: 102862 (93.5%), B2B: 7142 (6.5%)
- Status: doręczone: 104337 (94.8%), anulowane: 3924 (3.6%), wysłane: 1349 (1.2%), opłacone: 306 (0.3%), złożone: 88 (0.1%)
- Płatność: platnosc_marketplace: 39433 (35.8%), blik: 21764 (19.8%), karta: 13925 (12.7%), przelew_online: 13786 (12.5%), pobranie: 11566 (10.5%), przelew_tradycyjny: 5853 (5.3%), przelew_odroczony: 3677 (3.3%)
- Goście w sklepie: 25.2% zamówień sklepu
- Pozycji z rabatem produktowym lub ilościowym: 20.1%; zamówień z kuponem: 15.9%
- Klienci zarejestrowani z zamówieniem: 34 734, z min. 2 zamówieniami: 20.4%
- Zamówienia gości/marketplace bez customer_id: 62 433
- Kupujący marketplace z e-mailem klienta sklepu (identyfikacja między kanałami): 8613

## Zamówienia opłacone wg miesiąca

| Miesiąc | Zamówień | Sprzedaż netto (zł) |
|---|---|---|
| 2024-12 | 4 507 | 3 686 333.19 |
| 2025-01 | 3 538 | 2 828 098.63 |
| 2025-02 | 2 904 | 2 197 923.12 |
| 2025-03 | 3 510 | 2 317 527.74 |
| 2025-04 | 3 449 | 2 560 216.46 |
| 2025-05 | 3 895 | 2 619 047.05 |
| 2025-06 | 3 850 | 2 802 601.12 |
| 2025-07 | 3 613 | 2 481 393.61 |
| 2025-08 | 4 254 | 3 038 217.47 |
| 2025-09 | 4 330 | 3 402 959.13 |
| 2025-10 | 4 714 | 3 539 989.15 |
| 2025-11 | 5 391 | 4 278 550.97 |
| 2025-12 | 5 753 | 4 578 188.05 |
| 2026-01 | 4 508 | 3 164 164.72 |
| 2026-02 | 3 686 | 2 830 281.02 |
| 2026-03 | 4 324 | 3 036 496.05 |
| 2026-04 | 4 444 | 3 276 953.50 |
| 2026-05 | 4 696 | 3 197 419.32 |
| 2026-06 | 4 538 | 3 508 128.32 |
| 2026-07 | 4 462 | 3 295 254.21 |
| 2026-08 | 4 882 | 3 583 977.56 |
| 2026-09 | 5 109 | 3 775 511.48 |
| 2026-10 | 5 615 | 4 153 374.74 |
| 2026-11 | 6 949 | 4 289 658.18 |

## Katalog

| Kategoria | Produktów | SKU | Udział w sprzedaży |
|---|---|---|---|
| Słuchawki | 276 | 507 | 19.0% |
| Ładowarki i powerbanki | 259 | 497 | 12.2% |
| Kable i adaptery | 282 | 535 | 21.0% |
| Smartwatche i opaski | 158 | 301 | 5.6% |
| Głośniki | 203 | 335 | 11.2% |
| Akcesoria komputerowe | 297 | 430 | 17.6% |
| Akcesoria do smartfonów | 324 | 523 | 5.9% |
| Smart home i gadżety | 201 | 279 | 7.4% |

- Zestawy: 60; produkty wycofane: 194; produkty z kosztem w ERP: 3341 SKU
- Produkty, które sprzedały się co najmniej raz: 1 977 z 2 000

## Przypadki brzegowe

| Znacznik | Zamówień |
|---|---|
| B2B_DEFERRED_UNPAID | 121 |
| BUNDLE | 1323 |
| CANCELLED_AFTER_PAYMENT | 1195 |
| CANCELLED_BEFORE_PAYMENT | 2729 |
| CTRL_FR01_DISCOUNT | 1 |
| CTRL_FR02_MONTH_BOUNDARY | 1 |
| CTRL_MODELBI | 1 |
| CTRL_NFR09_TIE | 1 |
| EXCHANGE | 380 |
| GIFT_LINE | 1143 |
| MONTH_BOUNDARY | 2930 |

Znaczniki na SKU (kolumna `edge_case` w skus.csv): EAN_CHANGED: 29, MISSING_COST: 6

## Podsumowanie

- Kontrole integralności i spójności: 32/32 zaliczone
- Kryteria odbioru: 12/12 zaliczone
