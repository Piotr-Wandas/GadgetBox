# Raport liczności – GB-10 (generator sprzedaży)

- Wersja generatora: 1.1.0 (Python 3.13.18, numpy 2.5.3)
- Parametry: seed=20261201, okres 2024-12-01 – 2026-11-30, zamówienia=110000, produkty=2000, marki=30, preset=full
- Polecenie: `python generate_sales.py --preset full --out <katalog>`

## Kryteria odbioru

| Kryterium | Wynik | Wartość |
|---|---|---|
| Okres ≥ 24 miesięcy | ✔ | 24 miesięcy kalendarzowych, 730 dni |
| Zamówienia sprzedaży ≥ 100 000 | ✔ | zamówień sprzedaży: 110 004, w tym opłaconych: 106 917 |
| Produkty ≥ 2 000 | ✔ | 2000 produktów, 3407 SKU |
| Kategorie ≥ 8 | ✔ | 8 kategorii, 41 podkategorii |
| Marki ≥ 30 | ✔ | 30 marek w produktach |
| Klienci B2B i B2C | ✔ | B2C: 102889, B2B: 7115 |
| Sklep i marketplace | ✔ | sklep: 63836, marketplace: 46168 |
| Klienci-goście | ✔ | zamówień gości: 16542 |
| Promocje | ✔ | pozycji z promocją produktową: 28802, zamówień z kuponem: 17448 |
| Sezonowość (listopad/grudzień ≥ 1,3× średniej miesięcznej) | ✔ | indeks listopad 1.39, grudzień 1.15 |
| Przypadki brzegowe (wszystkie typy występują) | ✔ | 11 typów, SKU: {'EAN_CHANGED': 29, 'MISSING_COST': 6} |

## Liczności plików

| Plik | Wierszy |
|---|---|
| brands.csv | 30 |
| bundle_components.csv | 143 |
| categories.csv | 8 |
| customers.csv | 38 396 |
| erp_cost_history.csv | 10 008 |
| order_items.csv | 194 422 |
| orders.csv | 110 384 |
| products.csv | 2 000 |
| promotions.csv | 71 |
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

- Sprzedaż netto opłaconych zamówień (po rabacie zamówienia, bez dostawy): 71 126 773.57 zł; AOV: 665.25 zł
- Kanał: shop: 63836 (58.0%), marketplace: 46168 (42.0%)
- System źródłowy: shop: 63836 (58.0%), allegro: 33138 (30.1%), amazon: 13030 (11.8%)
- Typ klienta: B2C: 102889 (93.5%), B2B: 7115 (6.5%)
- Status: doręczone: 104451 (95.0%), anulowane: 3828 (3.5%), wysłane: 1349 (1.2%), opłacone: 301 (0.3%), złożone: 75 (0.1%)
- Płatność: platnosc_marketplace: 39192 (35.6%), blik: 21898 (19.9%), karta: 14004 (12.7%), przelew_online: 13669 (12.4%), pobranie: 11625 (10.6%), przelew_tradycyjny: 5823 (5.3%), przelew_odroczony: 3793 (3.4%)
- Goście w sklepie: 25.9% zamówień sklepu
- Pozycji z rabatem produktowym lub ilościowym: 21.2%; zamówień z kuponem: 15.8%
- Klienci zarejestrowani z zamówieniem: 34 557, z min. 2 zamówieniami: 20.3%
- Zamówienia gości/marketplace bez customer_id: 62 710
- Kupujący marketplace z e-mailem klienta sklepu (identyfikacja między kanałami): 8581

## Zamówienia opłacone wg miesiąca

| Miesiąc | Zamówień | Sprzedaż netto (zł) |
|---|---|---|
| 2024-12 | 4 499 | 3 186 001.77 |
| 2025-01 | 3 572 | 2 276 995.17 |
| 2025-02 | 2 918 | 1 930 623.24 |
| 2025-03 | 3 502 | 2 387 165.89 |
| 2025-04 | 3 431 | 2 104 353.91 |
| 2025-05 | 3 888 | 2 715 626.75 |
| 2025-06 | 3 855 | 2 437 880.04 |
| 2025-07 | 3 609 | 2 100 584.26 |
| 2025-08 | 4 270 | 2 709 686.54 |
| 2025-09 | 4 351 | 2 971 343.70 |
| 2025-10 | 4 698 | 3 182 867.17 |
| 2025-11 | 5 396 | 3 939 187.13 |
| 2025-12 | 5 748 | 4 259 525.83 |
| 2026-01 | 4 504 | 3 242 621.80 |
| 2026-02 | 3 671 | 2 550 088.08 |
| 2026-03 | 4 351 | 2 840 351.32 |
| 2026-04 | 4 461 | 2 615 130.91 |
| 2026-05 | 4 665 | 3 214 220.81 |
| 2026-06 | 4 531 | 3 124 996.66 |
| 2026-07 | 4 457 | 2 930 816.24 |
| 2026-08 | 4 887 | 3 188 495.56 |
| 2026-09 | 5 076 | 3 258 624.46 |
| 2026-10 | 5 620 | 3 803 476.19 |
| 2026-11 | 6 957 | 4 156 110.14 |

## Katalog

| Kategoria | Produktów | SKU | Udział w sprzedaży |
|---|---|---|---|
| Słuchawki | 276 | 507 | 18.7% |
| Ładowarki i powerbanki | 259 | 497 | 12.2% |
| Kable i adaptery | 282 | 535 | 21.2% |
| Smartwatche i opaski | 158 | 301 | 5.2% |
| Głośniki | 203 | 335 | 11.0% |
| Akcesoria komputerowe | 297 | 430 | 18.4% |
| Akcesoria do smartfonów | 324 | 523 | 6.0% |
| Smart home i gadżety | 201 | 279 | 7.2% |

- Zestawy: 60; produkty wycofane: 194; produkty z kosztem w ERP: 3341 SKU
- Produkty, które sprzedały się co najmniej raz: 1 965 z 2 000

## Przypadki brzegowe

| Znacznik | Zamówień |
|---|---|
| B2B_DEFERRED_UNPAID | 145 |
| BUNDLE | 1049 |
| CANCELLED_AFTER_PAYMENT | 1098 |
| CANCELLED_BEFORE_PAYMENT | 2730 |
| CTRL_FR01_DISCOUNT | 1 |
| CTRL_FR02_MONTH_BOUNDARY | 1 |
| CTRL_MODELBI | 1 |
| CTRL_NFR09_TIE | 1 |
| EXCHANGE | 380 |
| GIFT_LINE | 908 |
| MONTH_BOUNDARY | 3030 |

Znaczniki na SKU (kolumna `edge_case` w skus.csv): EAN_CHANGED: 29, MISSING_COST: 6

## Podsumowanie

- Kontrole integralności i spójności: 32/32 zaliczone
- Kryteria odbioru: 11/11 zaliczone
