# Raport liczności – GB-10 (generator sprzedaży)

- Wersja generatora: 1.3.0 (Python 3.13.18, numpy 2.5.3)
- Parametry: seed=20261201, okres 2026-08-01 – 2026-11-30, zamówienia=3000, produkty=240, marki=30, preset=sample
- Polecenie: `python generate_sales.py --preset sample --out <katalog>`

## Kryteria odbioru

| Kryterium | Wynik | Wartość |
|---|---|---|
| Okres ≥ 24 miesięcy | ✘ | 4 miesięcy kalendarzowych, 122 dni |
| Zamówienia sprzedaży ≥ 100 000 | ✘ | zamówień sprzedaży: 3 004, w tym opłaconych: 2 885 |
| Pozycje zamówień ≈ 240 000 (kontrakt GB-09, tolerancja ±10%) | ✘ | pozycji zamówień sprzedaży: 6 494, średnio 2.16 na zamówienie |
| Produkty ≥ 2 000 | ✘ | 240 produktów, 415 SKU |
| Kategorie ≥ 8 | ✔ | 8 kategorii, 41 podkategorii |
| Marki ≥ 30 | ✘ | 29 marek w produktach |
| Klienci B2B i B2C | ✔ | B2C: 2796, B2B: 208 |
| Sklep i marketplace | ✔ | sklep: 1752, marketplace: 1252 |
| Klienci-goście | ✔ | zamówień gości: 476 |
| Promocje | ✔ | pozycji z promocją produktową: 1274, zamówień z kuponem: 479 |
| Sezonowość (listopad/grudzień ≥ 1,3× średniej miesięcznej) | ✔ | indeks listopad 3.54, grudzień 0.00 |
| Przypadki brzegowe (wszystkie typy występują) | ✔ | 11 typów, SKU: {'EAN_CHANGED': 6, 'MISSING_COST': 6} |

## Liczności plików

| Plik | Wierszy |
|---|---|
| brands.csv | 30 |
| bundle_components.csv | 18 |
| categories.csv | 8 |
| customers.csv | 1 052 |
| erp_cost_history.csv | 1 206 |
| order_items.csv | 6 497 |
| orders.csv | 3 007 |
| products.csv | 240 |
| promotions.csv | 19 |
| sku_price_history.csv | 1 113 |
| skus.csv | 415 |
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
| Integralność | Unikalność i poprawność cyfry kontrolnej EAN | ✔ | EAN: 408 |
| Integralność | Zestawy nie mają EAN, pozostałe SKU mają | ✔ |  |
| Integralność | Każda pozycja wskazuje istniejące zamówienie | ✔ | naruszeń: 0 |
| Integralność | Każda pozycja wskazuje istniejący SKU i produkt (zgodne ze słownikiem SKU) | ✔ | naruszeń: 0 |
| Integralność | Każde zamówienie ma co najmniej 1 pozycję | ✔ | bez pozycji: 0 |
| Integralność | Brak zdublowanego SKU w jednym zamówieniu | ✔ | duplikatów: 0 |
| Integralność | Hierarchia kategoria → podkategoria → produkt → SKU i marki spójne | ✔ | naruszeń: 0 |
| Integralność | customer_id w zamówieniach istnieje w customers | ✔ | naruszeń: 0 |
| Integralność | Składniki zestawów istnieją w SKU | ✔ |  |
| Integralność | Zamówienia wymiany wskazują istniejące zamówienie i pozycję | ✔ | wymian: 3 |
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

- Sprzedaż netto opłaconych zamówień (po rabacie zamówienia, bez dostawy): 2 124 376.11 zł; AOV: 736.35 zł
- Kanał: shop: 1752 (58.3%), marketplace: 1252 (41.7%)
- System źródłowy: shop: 1752 (58.3%), allegro: 920 (30.6%), amazon: 332 (11.1%)
- Typ klienta: B2C: 2796 (93.1%), B2B: 208 (6.9%)
- Status: doręczone: 2715 (90.4%), wysłane: 157 (5.2%), anulowane: 95 (3.2%), opłacone: 30 (1.0%), złożone: 7 (0.2%)
- Płatność: platnosc_marketplace: 1076 (35.8%), blik: 601 (20.0%), przelew_online: 428 (14.2%), karta: 351 (11.7%), pobranie: 292 (9.7%), przelew_tradycyjny: 142 (4.7%), przelew_odroczony: 114 (3.8%)
- Goście w sklepie: 27.2% zamówień sklepu
- Pozycji z rabatem produktowym lub ilościowym: 24.8%; zamówień z kuponem: 15.9%
- Klienci zarejestrowani z zamówieniem: 935, z min. 2 zamówieniami: 20.6%
- Zamówienia gości/marketplace bez customer_id: 1 728
- Kupujący marketplace z e-mailem klienta sklepu (identyfikacja między kanałami): 226

## Zamówienia opłacone wg miesiąca

| Miesiąc | Zamówień | Sprzedaż netto (zł) |
|---|---|---|
| 2026-08 | 666 | 489 559.71 |
| 2026-09 | 634 | 409 735.46 |
| 2026-10 | 735 | 683 319.79 |
| 2026-11 | 850 | 541 761.15 |

## Katalog

| Kategoria | Produktów | SKU | Udział w sprzedaży |
|---|---|---|---|
| Słuchawki | 34 | 62 | 30.7% |
| Ładowarki i powerbanki | 30 | 58 | 11.2% |
| Kable i adaptery | 35 | 65 | 10.7% |
| Smartwatche i opaski | 21 | 40 | 4.1% |
| Głośniki | 23 | 40 | 6.6% |
| Akcesoria komputerowe | 37 | 60 | 27.3% |
| Akcesoria do smartfonów | 37 | 62 | 6.3% |
| Smart home i gadżety | 23 | 28 | 3.1% |

- Zestawy: 7; produkty wycofane: 0; produkty z kosztem w ERP: 402 SKU
- Produkty, które sprzedały się co najmniej raz: 236 z 240

## Przypadki brzegowe

| Znacznik | Zamówień |
|---|---|
| B2B_DEFERRED_UNPAID | 17 |
| BUNDLE | 37 |
| CANCELLED_AFTER_PAYMENT | 17 |
| CANCELLED_BEFORE_PAYMENT | 78 |
| CTRL_FR01_DISCOUNT | 1 |
| CTRL_FR02_MONTH_BOUNDARY | 1 |
| CTRL_MODELBI | 1 |
| CTRL_NFR09_TIE | 1 |
| EXCHANGE | 3 |
| GIFT_LINE | 28 |
| MONTH_BOUNDARY | 78 |

Znaczniki na SKU (kolumna `edge_case` w skus.csv): EAN_CHANGED: 6, MISSING_COST: 6

## Podsumowanie

- Kontrole integralności i spójności: 32/32 zaliczone
- Kryteria odbioru: 7/12 zaliczone (preset sample nie musi spełniać wolumenów)
