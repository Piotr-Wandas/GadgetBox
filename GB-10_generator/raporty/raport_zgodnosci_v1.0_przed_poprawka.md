# GB-10: zgodność wygenerowanych danych z projektem bazy (etapy 3–6)

> **Dokument historyczny: ocena wersji 1.0.0 (przed poprawką).** Wersja 1.1.0 usuwa wszystkie wskazane tu niezgodności; aktualny wynik: `raport_zgodnosci_z_kontraktem_full.md` (64/64).

Sprawdzone dane: pełny zestaw `GB-10_dane_full.zip` (seed 20261201, 110 384 zamówień, 194 422 pozycji). Punkt odniesienia: etap 4 *Projekt logiczny*, etap 5 *Kontrakty źródeł* (z zmianami z 12.12.2026), etap 6 *Projekt fizyczny*, etap 3 *Weryfikacja architektury*.

## Wniosek

**Dane są poprawne wewnętrznie (32/32 kontrole spójności z raportu liczności), ale nie są zgodne z kontraktem źródeł z etapu 5.** Generator powstał, zanim miałem kontrakt, więc odwzorowuje mój własny model (jeden płaski zestaw 12 plików z identyfikatorami liczbowymi), a kontrakt wymaga dostawy w katalogach źródeł, z innymi plikami, kolumnami i kodami. Import (GB-14) nie wczytałby tej dostawy: manifest nie ma `"synthetic": true` (T-07, odrzucona cała dostawa), a w plikach brakuje kolumn wymaganych przez kontrakt (T-01, odrzucony plik).

Z 59 kontroli: **31 zgodnych, 26 rozbieżnych, 2 do ustalenia** (lista w załączniku).

Kryteria wolumenowe z karty GB-10 (24 miesiące, 100 tys. zamówień, 2 000 produktów, 8 kategorii, 30 marek) są spełnione. Niespełniony jest warunek karty „na podstawie kontraktów GB-09”, więc kartę GB-10 należy uznać za niezamkniętą do czasu poprawki.

## Co jest zgodne

- format CSV: UTF-8 bez BOM, separator `,`, koniec wiersza `\n`
- czas ISO 8601 z przesunięciem strefy, poprawnym dla Europe/Warsaw (lato +02:00, zima +01:00)
- kwoty z dokładnie dwoma miejscami po kropce; jedna stawka VAT 23% (zgodnie z przykładem 180,00 netto = 221,40 brutto)
- `order_number` (kolumna `source_order_no`) ma do 36 znaków, jest unikalny w kanale; `sku_code` do 17 znaków; EAN 13 cyfr, wszystkie 3 347 z poprawną cyfrą kontrolną
- goście tylko w sklepie (16 606), na marketplace zawsze login kupującego; kody pocztowe `NN-NNN`
- `line_no` od 1 bez przerw; `line_net` = ilość × cena co do grosza; rabat produktowy mieści się w wartości pozycji (CHECK z etapu 6)
- `paid_at` nigdy przed `ordered_at`; kody promocji z pozycji istnieją w słowniku promocji; wersje kosztu SKU nie nachodzą na siebie (EXCLUDE z etapu 6)
- zamówienia wymiany mają wartość 0 zł i nie mają płatności, czyli nie tworzą sprzedaży (K-07)
- zestawy: każdy z 60 ma składniki, żaden nie jest własnym składnikiem; koszt zestawu to suma składników (K-02), więc zestaw nie ma własnej wersji kosztu
- skala: 110 384 zamówień, 2 000 produktów, 8 kategorii, 30 marek, 3 407 SKU, 730 dni; jest 533 zamówień złożonych dokładnie w dniu zmiany kosztu (potrzebne do testu granicy wersji)

## Rozbieżności i skutek w imporcie

| Nr | Kontrakt wymaga | W danych jest | Skutek w imporcie |
|---|---|---|---|
| 1 | `manifest.json` z `"synthetic": true`, dniem danych, listą plików z liczbą wierszy i SHA-256 | manifest bez `synthetic` i bez dnia danych (jest `row_counts` i `sha256`) | **T-07: odrzucona cała dostawa** |
| 2 | katalog dostawy `dostawy/<dzień>/` z podkatalogami `shop/`, `marketplace/`, `erp/` | 12 plików płasko w jednym katalogu; sklep i marketplace w jednym `orders.csv` z kolumną `channel` | pliki nie są odnajdywane; kanał (SHOP/MARKETPLACE) dopisuje import z podkatalogu |
| 3 | brakujące pliki: `payments.csv`, `order_status_history.csv`, `offers.csv`, `prices.csv` (osobno dla kanału), `sku_ean.csv`, `customers.csv` dla marketplace, `control_cases.csv` | tych plików nie ma; `paid_at` i status są kolumnami w `orders.csv` | brak potwierdzeń płatności, z których transformacja wylicza `paid_at` (ADR-003), brak historii statusów, brak aliasów ofert i EAN |
| 4 | statusy `placed/paid/shipped/delivered/cancelled`, jeden wiersz na przejście | `złożone/opłacone/wysłane/doręczone/anulowane`, tylko status końcowy | **B-02** dla każdego statusu |
| 5 | pozycje po kodzie oferty (`offer_code`); `unit_price_net_pln` to cena przed rabatem, `product_discount_pln` to kwota rabatu na pozycję | `sku_id` (liczba); `unit_price_net` jest ceną po rabacie, rabat w procentach (`product_discount_pct`) | brak wymaganych kolumn: **T-01**; kwotę rabatu trzeba wyliczyć = ilość × cena katalogowa − `line_net` |
| 6 | powiązania po kodach (`category_code`, `brand_code`, `product_code`, `sku_code`); `categories.csv` z podkategoriami (`parent_category_code`), `is_active`, `slow_moving_days`; `skus.csv` z `is_seasonal`, `is_active`, `withdrawn_on`, `updated_at` | identyfikatory liczbowe; podkategorie w osobnym pliku; `is_seasonal` w produktach; brak `is_active`, `withdrawn_on`, `slow_moving_days` | **T-01** na `categories.csv` i `skus.csv`; brak progu zalegania (INT-02/K-03) |
| 7 | wymiana (`order_type = exchange`) z `rma_case_number` i pozycją pierwotną (`original_order_number`, `original_line_no`) | 380 wymian z `exchange_for_order_id`, bez spraw RMA (plik `rma/cases.csv` należy do GB-12) | **B-07** dla wszystkich 380, dopóki GB-12 nie dostarczy spraw o tych numerach |
| 8 | klient: `customer_ref`, `segment`, `segment_since` (nowa data i segment = nowa wersja SCD2) | `customer_type`, bez `segment_since`; żaden klient nie zmienia segmentu; klienci marketplace nie mają pliku klientów | brak przypadku SCD2 segmentu (test granicy wersji z etapu 7 nie ma czego sprawdzić) |
| 9 | wersje kosztu **nie** pochodzą z ERP: liczy je transformacja ze średniej ważonej z `goods_receipts.csv` (GB-11) | `erp_cost_history.csv` (poza kontraktem) | plik zostanie pominięty lub odrzucony; koszt będzie pusty (**RZ-02**), dopóki GB-11 nie dostarczy przyjęć spójnych z tą sprzedażą |
| 10 | `promotions.csv`: tylko `promotion_code`, `promotion_name`, `valid_from`, `valid_to`; kody marketplace zaczynają się od `MP-` | 11 kolumn (typ, zakres, % rabatu…); 12 516 pozycji marketplace z promocjami, żadna bez prefiksu `MP-` | nadmiarowe kolumny; kody marketplace nie są odseparowane prefiksem `MP-` od kodów sklepu |
| 11 | `order_net_pln` w zamówieniu (do uzgodnienia RZ-07); `basket_discount_pln`, `shipping_fee_pln`, `customer_ref`, `guest_email`, `ordered_at`, `updated_at` | brak `order_net_pln` i `updated_at`; pozostałe pola pod innymi nazwami (`order_discount_net`, `shipping_fee_net`, `customer_id`, `buyer_email`, `placed_at`) | **T-01**; bez `order_net_pln` nie ma uzgodnienia FR-30 |
| 12 | przypadki kontrolne: `control_cases.csv` i co najmniej jeden celowo błędny rekord na kod błędu źródła (B-01, B-02, B-07, B-12, RZ-01, RZ-02, RZ-07, RZ-08, RZ-10, T-02…T-05) | brak pliku i brak błędnych rekordów (`edge_cases` to przypadki poprawne biznesowo) | test etapu 7 „każdy przypadek trafia do `reject_log`” nie ma danych |
| 13 | zamówienia przykładowe z etapów 4–7: `SKL-000123`, `SKL-000125`, `MP-000777` | tych numerów nie ma; są własne `CTL-0001…0004` | dane demo i testy (`t_int05_01.sql`, `t_e7_05_to_samo_sku.sql`) nie znajdą swoich zamówień |

Drobne różnice: 1,76 pozycji na zamówienie wobec ok. 2,4 w skali kontraktu (194 tys. wobec ok. 240 tys.); wewnętrzny `order_id` marketplace ma do 44 znaków i nie może służyć jako `order_number` (limit 40), więc w eksporcie trzeba użyć `source_order_no` (36 znaków).

## Co trzeba zrobić (GB-10 v1.1)

1. Dodać warstwę eksportu `export_contract.py`: zamienia wewnętrzny model na dostawę `dostawy/<dzień>/{shop,marketplace,erp}/` z plikami, kolumnami i kodami z kontraktu (statusy po angielsku, kody zamiast identyfikatorów, `offer_code`, `updated_at`).
2. Wygenerować brakujące pliki: `payments.csv` (kwota brutto = netto × 1,23), `order_status_history.csv` (z datami przejść), `offers.csv`, `prices.csv` osobno dla sklepu i marketplace (marketplace = sklep +3%), `sku_ean.csv`, `customers.csv` marketplace, `categories.csv` z podkategoriami.
3. Zmienić kolumny pozycji: cena przed rabatem plus kwota rabatu w złotych; dodać `order_net_pln`; dla kuponów od razu liczyć `order_net_pln`, żeby RZ-07 był sprawdzalny.
4. Dodać zmiany segmentu klienta (część klientów B2C→B2B z `segment_since`), w tym zamówienie dokładnie w dniu zmiany.
5. Zapisać manifest z `"synthetic": true`, dniem danych, generatorem, wersją, ziarnem i SHA-256 plików.
6. Dołożyć `control_cases.csv` i celowo błędne rekordy dla kodów źródeł sklepu, marketplace i katalogu ERP, plus zamówienia `SKL-000123`, `SKL-000125`, `MP-000777` z przykładów.
7. Przekazać GB-11 listę SKU z kosztami (z `erp_cost_history.csv` jako ziarnem do przyjęć towaru), żeby koszt liczony z przyjęć dawał te same wartości i nie było RZ-02 poza celowym `MISSING_COST`; GB-12 dostanie numery zamówień wymiany do spraw RMA.

## Decyzje do podjęcia przed poprawką

- **Dostawa jednorazowa czy dzienna.** Kontrakt mówi, że dostawa to katalog z dnia danych z wierszami zmienionymi tego dnia (ładowanie przyrostowe, R-08). Proponuję jedną dostawę początkową z całą historią (dzień danych 2026-12-01) plus kilka dostaw przyrostowych do testu `updated_at`, zamiast 730 katalogów. Do potwierdzenia z autorem GB-14.
- **Kwota brutto w `payments.csv`.** Przykład (180,00 netto, dostawa 0,00 → 221,40) nie rozstrzyga, czy brutto obejmuje opłatę za dostawę. Zakładam: (`order_net_pln` + `shipping_fee_pln`) × 1,23.
- **Skala pozycji.** Zostać przy 1,76 pozycji na zamówienie czy podnieść do ok. 2,4 (kontrakt: ok. 240 tys.)? Wpływa to na wolumen testu wydajności NFR-01.

## Załącznik: wszystkie kontrole

| Nr | Grupa | Kontrola | Wynik | Szczegół |
|---|---|---|---|---|
| A1 | Dostawa | manifest.json zawiera "synthetic": true (brak = T-07, odrzucona cała dostawa) | ✘ rozbieżne | klucze manifestu: ['generator', 'generator_version', 'numpy_version', 'parameters', 'python_version', 'row_counts', 'sha256'] |
| A2 | Dostawa | manifest zawiera dzień danych | ✘ rozbieżne | brak klucza z dniem danych |
| A3 | Dostawa | struktura katalogów dostawy: shop/, marketplace/, erp/ (+ manifest w korzeniu) | ✘ rozbieżne | wszystkie 12 plików leży płasko w jednym katalogu, kanały sklepu i marketplace są w jednym pliku orders.csv |
| A4 | Dostawa | CSV: UTF-8 bez BOM | ✔ zgodne |  |
| A5 | Dostawa | CSV: koniec wiersza \n (nie \r\n) | ✔ zgodne |  |
| B1 | Zamówienia | order_number (= source_order_no): typ kod, ≤40 znaków, tylko litery/cyfry/-/_// | ✔ zgodne | najdłuższy source_order_no = 36 znaków (OK); uwaga: wewnętrzny order_id ma do 44 znaków, więc NIE może być użyty jako order_number |
| B2 | Zamówienia | order_number unikalny w kanale | ✔ zgodne |  |
| B3 | Zamówienia | order_type tylko sale/exchange | ✔ zgodne | ['exchange', 'sale'] |
| B4 | Zamówienia | statusy: placed/paid/shipped/delivered/cancelled w pliku historii statusów (inny kod = B-02) | ✘ rozbieżne | w danych: ['anulowane', 'doręczone', 'opłacone', 'wysłane', 'złożone']; nie ma pliku order_status_history.csv (wymagane jest 1 wiersz na przejście statusu) |
| B5 | Zamówienia | plik payments.csv (payment_id, confirmed_at, amount_gross_pln) – tylko potwierdzone płatności | ✘ rozbieżne | brak pliku; jest tylko paid_at w orders.csv, bez identyfikatora płatności i kwoty brutto |
| B6 | Zamówienia | order_net_pln (wartość netto po rabatach bez dostawy, służy do RZ-07) | ✘ rozbieżne | brak kolumny |
| B7 | Zamówienia | nazwy kolumn z kontraktu: ordered_at, basket_discount_pln, shipping_fee_pln, customer_ref, guest_email, updated_at | ✘ rozbieżne | w danych: placed_at, order_discount_net, shipping_fee_net, customer_id, buyer_email; brak updated_at |
| B8 | Zamówienia | czas ISO 8601 z przesunięciem strefy | ✔ zgodne |  |
| B9 | Zamówienia | przesunięcie strefy zgodne z Europe/Warsaw (lato +02:00, zima +01:00) | ✔ zgodne | lipiec–sierpień: {'+02:00': 17715}; grudzień–styczeń: {'+01:00': 18825} |
| B10:order_discount_net | Zamówienia | order_discount_net: kwota z dokładnie 2 miejscami po kropce | ✔ zgodne |  |
| B10:shipping_fee_net | Zamówienia | shipping_fee_net: kwota z dokładnie 2 miejscami po kropce | ✔ zgodne |  |
| B10:marketplace_commission_net | Zamówienia | marketplace_commission_net: kwota z dokładnie 2 miejscami po kropce | ✔ zgodne |  |
| B11 | Zamówienia | gość: puste customer_ref, e-mail w guest_email (tylko sklep, na marketplace nie ma gości) | ✔ zgodne | gości: 16606, z pustym customer_id: 16606, w kanale marketplace: 0 |
| B12 | Zamówienia | marketplace: customer_ref = login kupującego | ✔ zgodne | puste buyer_login: 0 |
| B13 | Zamówienia | wymiana ma rma_case_number i pozycję pierwotną (brak = B-07); sprawy RMA są w GB-12 | ✘ rozbieżne | 380 zamówień wymiany odwołuje się do zamówienia pierwotnego (exchange_for_order_id), ale nie ma numeru sprawy RMA ani pliku rma/cases.csv |
| B14 | Zamówienia | kanał dopisuje import (SHOP/MARKETPLACE) – plik każdego kanału osobno | ✘ rozbieżne | jeden plik z kolumną channel |
| C1 | Pozycje | kolumny pozycji wg kontraktu | ✘ rozbieżne | w danych: order_item_id,order_id,line_no,sku_id,product_id,quantity,list_unit_price_net,product_discount_pct,promo_id,unit_price_net,line_net,vat_rate |
| C2 | Pozycje | quantity > 0 | ✔ zgodne |  |
| C3 | Pozycje | unit_price_net_pln to cena PRZED rabatami, a product_discount_pln to KWOTA rabatu na całą pozycję | ✘ rozbieżne | generator zapisuje cenę po rabacie (unit_price_net) i rabat w procentach (product_discount_pct); kwotę rabatu trzeba wyliczyć = ilość × cena katalogowa − line_net |
| C4 | Pozycje | rabat produktowy (wyliczony) mieści się w 0..wartość pozycji | ✔ zgodne | min=0.0, max=7219.5 |
| C5 | Pozycje | line_net = ilość × cena jednostkowa co do grosza (CHECK z projektu fizycznego, F-06) | ✔ zgodne | pozycji z różnicą: 0 |
| C6 | Pozycje | line_no od 1, bez przerw | ✔ zgodne |  |
| C7 | Pozycje | kod oferty (offer_code) zamiast sku_id; SKU ustalane przez alias z offers.csv | ✘ rozbieżne | pozycja wskazuje sku_id (liczba) – brak offers.csv i brak kodów ofert w pozycjach |
| C8 | Pozycje | jedna stawka VAT 23% (kontrakt: brutto = netto × 1,23) | ✔ zgodne | stawki w danych: {'23': 194422} |
| D1 | Klienci | kolumny wg kontraktu: customer_ref, email, segment (B2C/B2B), segment_since, city, postal_code, updated_at | ✘ rozbieżne | w danych: customer_type zamiast segment; brak segment_since i updated_at |
| D2 | Klienci | zmiana segmentu w czasie (SCD2): ten sam klient w dwóch segmentach z różnymi datami | ✘ rozbieżne | każdy klient ma jeden, stały typ; brak przypadku B2C→B2B (przykład z etapu 4: klient 501) |
| D3 | Klienci | kod pocztowy w formacie NN-NNN | ✔ zgodne |  |
| D4 | Klienci | klienci marketplace w osobnym customers.csv (e-mail opcjonalny, bywa maskowany) | ✘ rozbieżne | w customers.csv są wyłącznie klienci sklepu; 30072 loginów marketplace jest tylko w orders.csv |
| E1 | Katalog | categories.csv: kategoria i podkategoria w jednym pliku (parent_category_code), is_active, slow_moving_days | ✘ rozbieżne | podkategorie w osobnym pliku subcategories.csv, brak is_active i slow_moving_days (próg zalegania z K-03/INT-02) |
| E2 | Katalog | powiązania po KODACH (category_code, brand_code, product_code), nie po identyfikatorach liczbowych | ✘ rozbieżne | products.csv i skus.csv używają category_id, brand_id, product_id, sku_id |
| E3 | Katalog | skus.csv: is_seasonal, is_active, withdrawn_on, updated_at | ✘ rozbieżne | is_seasonal jest w products.csv, a nie w skus.csv; brak is_active, withdrawn_on, updated_at |
| E4 | Katalog | sku_ean.csv (ean, sku_code) – osobny plik aliasów EAN | ✘ rozbieżne | EAN jest kolumną w skus.csv (plus ean_previous) |
| E5 | Katalog | EAN: 13 cyfr z poprawną cyfrą kontrolną | ✔ zgodne | niepoprawnych: 0 z 3347 |
| E6 | Katalog | sku_code: kod ≤40 znaków, tylko litery/cyfry/-/_// | ✔ zgodne | najdłuższy: 17 |
| E7 | Katalog | sku_code unikalny | ✔ zgodne |  |
| E8 | Katalog | zestaw nie jest własnym składnikiem | ✔ zgodne |  |
| E9 | Katalog | każdy produkt ma co najmniej jeden wariant (SKU) | ✔ zgodne | produktów bez SKU: 0 |
| E10 | Katalog | ceny katalogowe osobno dla kanału (shop/prices.csv i marketplace/prices.csv: offer_code, valid_from, list_price_net_pln) | ✘ rozbieżne | sku_price_history.csv ma jedną cenę na SKU bez kanału i bez kodu oferty |
| E11 | Katalog | wersje kosztu NIE są dostarczane przez ERP – liczy je transformacja ze średniej ważonej z przyjęć (goods_receipts.csv, GB-11) | ✘ rozbieżne | erp_cost_history.csv nie występuje w kontrakcie; import odrzuciłby go lub pominął; koszt musi wynikać z przyjęć towaru (GB-11) |
| E12 | Promocje | promotions.csv: tylko promotion_code, promotion_name, valid_from, valid_to; kody marketplace zaczynają się od MP- | ✘ rozbieżne | w danych: promo_id,promo_name,promo_type,channel_scope,scope_type,scope_ref,discount_pct,discount_fixed_net,valid_from,valid_to,min_qty; kody: ['PRM-BW-2024', 'PRM-XMAS-2024', 'PRM-BW-2025', 'PRM-BF-2025', 'PRM-XMAS-2025', 'PRM-SCHOOL-2025']; kanał marketplace nie ma prefiksu MP- |
| E13 | Promocje | promocje na pozycjach marketplace mają kod z MP- | ✘ rozbieżne | pozycji marketplace z promocją: 12516, z prefiksem MP-: 0 |
| F1 | Przypadki kontrolne | control_cases.csv (źródło, plik, klucz rekordu, oczekiwany kod błędu) i co najmniej jeden przypadek na kod błędu źródła | ✘ rozbieżne | brak pliku i brak celowo błędnych rekordów (B-01, B-02, B-07, B-12, RZ-01, RZ-02, RZ-07, RZ-08, RZ-10, T-02..T-05); edge_cases z GB-10 to przypadki poprawne biznesowo |
| F2 | Przypadki kontrolne | zamówienia przykładowe z projektu: SKL-000123, SKL-000125, MP-000777 (dane demo i testy z etapów 4–7) | ✘ rozbieżne | brak tych numerów; generator ma własne CTL-0001..0004 |
| G1 | Skala | ≥100 000 zamówień | ✔ zgodne | 110384 |
| G2 | Skala | ok. 240 000 pozycji | ? do ustalenia | 194422 pozycji (1.76 na zamówienie; kontrakt zakłada ok. 2,4) |
| G3 | Skala | ≥2 000 produktów, 8 kategorii, 30 marek, ≥2 000 SKU | ✔ zgodne | 2000 produktów, 8 kategorii, 30 marek, 3407 SKU |
| H1 | Koszt (FR-04, RZ-02) | każda pozycja niebędąca zestawem ma wersję kosztu z dnia złożenia (brak = RZ-02, koszt pusty); koszt zestawu = suma składników (K-02) | ✔ zgodne | pozycji sprzedanych przed pierwszą wersją kosztu: 0; pozycji SKU bez kosztu: 3256, w tym zestawów: 1054, poza zestawami (celowe MISSING_COST): 2202 |
| H2 | Koszt (FR-04) | koszty SKU nachodzące na siebie wersje (EXCLUDE USING gist w bazie) | ✔ zgodne | nakładających się wersji: 0 |
| H3 | Czas (ADR-003) | paid_at nie wcześniej niż ordered_at | ✔ zgodne | naruszeń: 0 |
| H4 | Promocje (R-12) | promotion_code na pozycji istnieje w promotions.csv | ✔ zgodne | brakujące: [] |
| H5 | Prowizja (FR-29) | prowizja marketplace podana na zamówieniu (order_commission_net_pln); pole line commission_net_pln opcjonalne | ✔ zgodne | marketplace bez prowizji: 0; prowizja na pozycji: brak (zgodne z opcjonalnością); nazwa pola inna |
| H6 | Wymiana (K-07) | wymiana nie tworzy sprzedaży (wartość pozycji 0 zł i brak payments) | ✔ zgodne | suma line_net pozycji wymiany = 0.00; wymian z paid_at: 0 |
| H7 | Przypadki kontrolne | zamówienia kontrolne w danych | ? do ustalenia | 4 zamówień CTL-*: ['CTL-0004', 'CTL-0001', 'CTL-0002', 'CTL-0003'] |
| H8 | Granica wersji (L-03, test etapu 7) | są zamówienia złożone dokładnie w dniu zmiany wersji kosztu (SCD2) i dokładnie w dniu zmiany segmentu klienta | ✘ rozbieżne | koszt: 533 zamówień w dniu zmiany kosztu (jest); segment: 0, bo żaden klient nie zmienia segmentu |

Kontrole wykonuje skrypt `check_contract.py` (do uruchomienia na katalogu z danymi: `python -I check_contract.py <katalog>`).
