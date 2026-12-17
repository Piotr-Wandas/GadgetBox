# GB-10: wynik walidacji dostaw z kontraktem (etap 5)

Katalog: `f1`. Dostawy: 2026-10-31, 2026-11-30, 2026-12-01. Kontrole zaliczone: **70/70**.

Skala: zamówień: 110387 (sprzedaż 110007, wymiany 380), pozycji: 241582, produktów: 2003, SKU: 3410, kategorii głównych: 8, marek: 30, okres: 2024-12-01 … 2026-11-30 (24 mies.).

Przypadki kontrolne: oczekiwane 39, wykryte 39 (w tym błędy poza listą oczekiwanych: patrz kontrola „dane są czyste”).

| Grupa | Kontrola | Wynik | Szczegół |
|---|---|---|---|
| Dostawa | katalogi dostaw nazwane dniem danych RRRR-MM-DD, rosnąco | ✔ | ['2026-10-31', '2026-11-30', '2026-12-01'] |
| Dostawa | 2026-10-31: manifest z "synthetic": true, generatorem GB-10, wersją, ziarnem, dniem danych; liczba wierszy i SHA-256 plików zgodne (T-06/T-07) | ✔ | plików w manifeście: 25 |
| Dostawa | 2026-11-30: manifest z "synthetic": true, generatorem GB-10, wersją, ziarnem, dniem danych; liczba wierszy i SHA-256 plików zgodne (T-06/T-07) | ✔ | plików w manifeście: 22 |
| Dostawa | 2026-12-01: manifest z "synthetic": true, generatorem GB-10, wersją, ziarnem, dniem danych; liczba wierszy i SHA-256 plików zgodne (T-06/T-07) | ✔ | plików w manifeście: 22 |
| Przypadki kontrolne | shop/control_cases.csv ma kolumny ['source_system', 'file', 'record_key', 'expected_code', 'description'] | ✔ | ['source_system', 'file', 'record_key', 'expected_code', 'description'] |
| Przypadki kontrolne | marketplace/control_cases.csv ma kolumny ['source_system', 'file', 'record_key', 'expected_code', 'description'] | ✔ | ['source_system', 'file', 'record_key', 'expected_code', 'description'] |
| Przypadki kontrolne | erp/control_cases.csv ma kolumny ['source_system', 'file', 'record_key', 'expected_code', 'description'] | ✔ | ['source_system', 'file', 'record_key', 'expected_code', 'description'] |
| Przypadki kontrolne | każdy z 39 oczekiwanych błędów został wykryty z właściwym kodem | ✔ | [] |
| Przypadki kontrolne | poza przypadkami kontrolnymi dane są czyste (brak nieoczekiwanych błędów T/B/RZ) | ✔ | [] |
| Przypadki kontrolne | RZ-02: przypadki istnieją w kanałach shop i marketplace i wskazują pozycje z SKU bez przyjęć (has_receipts=false); faktyczny brak wersji kosztu potwierdza etap 7 po integracji z GB-11 | ✔ | SKU bez kosztu: 6, przypadków RZ-02: 2 |
| Przypadki kontrolne | shop: co najmniej jeden przypadek na kod ['B-01', 'B-02', 'B-07', 'RZ-01', 'RZ-02', 'RZ-07', 'RZ-08', 'T-02', 'T-03', 'T-04', 'T-05'] | ✔ | [] |
| Przypadki kontrolne | marketplace: co najmniej jeden przypadek na kod ['B-01', 'B-02', 'B-07', 'RZ-01', 'RZ-02', 'RZ-07', 'RZ-08', 'RZ-10', 'T-02', 'T-03', 'T-04', 'T-05'] | ✔ | [] |
| Przypadki kontrolne | erp: co najmniej jeden przypadek na kod ['B-12', 'T-02', 'T-03', 'T-04'] | ✔ | [] |
| Przypadki kontrolne | dostawa negatywna T-01_brak_wymaganej_kolumny wywołuje kod ['T-01'] | ✔ | {'T-01'} |
| Przypadki kontrolne | dostawa negatywna T-06_zly_skrot_pliku wywołuje kod ['T-06'] | ✔ | {'T-06'} |
| Przypadki kontrolne | dostawa negatywna T-07_manifest_bez_synthetic wywołuje kod ['T-07'] | ✔ | {'T-07'} |
| Przyrost (R-08) | w dostawie dnia D są tylko wiersze zmienione po poprzedniej dostawie i nie późniejsze niż D | ✔ | [] |
| Klucze | shop: order_number unikalny, kanał dopisuje import | ✔ | 63850 |
| Klucze | shop: każda pozycja ma zamówienie, każda płatność i status też (B-01) | ✔ |  |
| Pozycje | shop: quantity > 0; rabat produktowy między 0 a wartością pozycji; cena ≥ 0 | ✔ |  |
| Pozycje | shop: line_no od 1 bez przerw | ✔ |  |
| Pozycje | shop: każde zamówienie ma co najmniej jedną pozycję | ✔ |  |
| Oferty | shop: kod oferty unikalny, wszystkie oferty wskazują SKU z katalogu (RZ-01) | ✔ | 3410 |
| Oferty | shop: pozycje wskazują tylko oferty ze słownika | ✔ |  |
| Ceny | shop: cena przed rabatem w pozycji = cena z prices.csv obowiązująca w dniu zamówienia (poza kontrolnymi CTL-) | ✔ | niezgodnych: 0 z 141775 |
| Promocje | shop: kody promocji z pozycji istnieją w promotions.csv, kody sklepu nie zaczynają się od MP- | ✔ | [] |
| Płatności | shop: kwota brutto = (netto zamówienia + dostawa) × 1,23, zaokrąglenie do grosza; kwota > 0 | ✔ | płatności: 61417 |
| Płatności | shop: wymiany nie mają płatności; płatność tylko do zamówień sprzedaży | ✔ |  |
| Statusy | shop: najwyżej jedno przejście na status | ✔ | powtórzeń: 0 |
| Statusy | shop: każde zamówienie ma status placed o czasie złożenia | ✔ |  |
| Statusy | shop: status paid = potwierdzenie płatności (czas z payments.csv); płatność ma status paid | ✔ |  |
| Statusy | shop: kolejność czasu (wysyłka po złożeniu, doręczenie po wysyłce, anulowanie bez wysyłki) | ✔ | naruszeń: 0 |
| Statusy | shop: płatność nie wcześniej niż złożenie zamówienia | ✔ |  |
| Klienci | shop: customer_ref z zamówień istnieje w customers.csv | ✔ | [] |
| Klienci | shop: gość (puste customer_ref) ma e-mail w guest_email | ✔ | gości: 16126 |
| Wymiany | shop: 211 wymian, każda z numerem sprawy RMA i pozycją pierwotną istniejącą w danych, ta sama oferta | ✔ |  |
| Klucze | marketplace: order_number unikalny, kanał dopisuje import | ✔ | 46537 |
| Klucze | marketplace: każda pozycja ma zamówienie, każda płatność i status też (B-01) | ✔ |  |
| Pozycje | marketplace: quantity > 0; rabat produktowy między 0 a wartością pozycji; cena ≥ 0 | ✔ |  |
| Pozycje | marketplace: line_no od 1 bez przerw | ✔ |  |
| Pozycje | marketplace: każde zamówienie ma co najmniej jedną pozycję | ✔ |  |
| Oferty | marketplace: kod oferty unikalny, wszystkie oferty wskazują SKU z katalogu (RZ-01) | ✔ | 2771 |
| Oferty | marketplace: pozycje wskazują tylko oferty ze słownika | ✔ |  |
| Ceny | marketplace: cena przed rabatem w pozycji = cena z prices.csv obowiązująca w dniu zamówienia (poza kontrolnymi CTL-) | ✔ | niezgodnych: 0 z 99798 |
| Promocje | marketplace: kody promocji z pozycji istnieją w promotions.csv, kody marketplace zaczynają się od MP- | ✔ | [] |
| Płatności | marketplace: kwota brutto = (netto zamówienia + dostawa) × 1,23, zaokrąglenie do grosza; kwota > 0 | ✔ | płatności: 45507 |
| Płatności | marketplace: wymiany nie mają płatności; płatność tylko do zamówień sprzedaży | ✔ |  |
| Statusy | marketplace: najwyżej jedno przejście na status | ✔ | powtórzeń: 0 |
| Statusy | marketplace: każde zamówienie ma status placed o czasie złożenia | ✔ |  |
| Statusy | marketplace: status paid = potwierdzenie płatności (czas z payments.csv); płatność ma status paid | ✔ |  |
| Statusy | marketplace: kolejność czasu (wysyłka po złożeniu, doręczenie po wysyłce, anulowanie bez wysyłki) | ✔ | naruszeń: 0 |
| Statusy | marketplace: płatność nie wcześniej niż złożenie zamówienia | ✔ |  |
| Klienci | marketplace: customer_ref z zamówień istnieje w customers.csv | ✔ | [] |
| Klienci | marketplace: każde zamówienie ma login kupującego (brak gości) | ✔ |  |
| Klienci | marketplace: część klientów bez e-maila (maskowanie) | ✔ | bez e-maila: 13035 |
| Wymiany | marketplace: 169 wymian, każda z numerem sprawy RMA i pozycją pierwotną istniejącą w danych, ta sama oferta | ✔ |  |
| Prowizja (FR-29) | marketplace: prowizja podana na zamówieniu, na pozycjach, w obu miejscach albo wcale | ✔ | zamówienia z prowizją: 32652, pozycje z prowizją: 48009, zamówienia bez prowizji zamówienia: 13885 |
| SCD2 segmentu | klienci zmieniający segment mają w kolejnych dostawach późniejszą datę segment_since i updated_at | ✔ | klientów ze zmianą segmentu: 302, dostaw: 3 |
| Przekazanie GB-12 | korekty płatności: kwota dodatnia, w formacie kwoty (kontrakt rma/case_lines.csv; DEF-02) | ✔ | korekt: 2546, zerowych: 0 |
| Przekazanie GB-12 | korekty płatności: suma korekt netto zamówienia = order_net_pln (rabat koszyka rozdzielony wg FR-01; DEF-01) | ✔ | zamówień z korektą: 1195, niezgodnych: 0 [] |
| Przekazanie GB-12 | korekty płatności dotyczą opłaconych zamówień i istniejących pozycji | ✔ | [] |
| Przekazanie GB-12 | sprawy reklamacyjne: każda wymiana ma sprawę o tym samym numerze RMA i istniejącą pozycję pierwotną | ✔ | spraw: 380, wymian w dostawach (bez kontrolnych ERR-): 380, błędnych: [] |
| Przekazanie GB-11 | pozycje do paczek istnieją w dostawach z tą samą ilością | ✔ | pozycji: 233136, niezgodnych: 0 |
| SCD2 segmentu | klient K-501: B2C do 31.10, B2B od 1.11 (przykład z etapu 4) | ✔ | [('B2C', '2026-01-10'), ('B2B', '2026-11-01')] |
| Katalog | kategorie: nadrzędna występuje wcześniej, próg zalegania slow_moving_days > 0 | ✔ | kategorii głównych: 8, podkategorii: 41 |
| Katalog | każdy produkt ma co najmniej jeden wariant, kody SKU i produktu unikalne | ✔ | produktów: 2003, SKU: 3410 |
| Katalog | EAN: 13 cyfr z poprawną cyfrą kontrolną, każdy wskazuje SKU z katalogu; SKU z wymianą EAN ma dwa aliasy | ✔ | aliasów EAN: 3379 |
| Katalog | zestaw nie jest własnym składnikiem; składniki istnieją | ✔ | składników zestawów: 143 |
| Katalog | wycofane SKU: is_active=false z datą withdrawn_on (FR-10), wiersz nie jest usuwany | ✔ | wycofanych: 338 |
| Skala | podsumowanie skali (kryteria karty GB-10: 24 miesiące, ≥100 000 zamówień, ≥2 000 produktów, 8 kategorii, 30 marek) | ✔ | zamówień: 110387 (sprzedaż 110007, wymiany 380), pozycji: 241582, produktów: 2003, SKU: 3410, kategorii głównych: 8, marek: 30, okres: 2024-12-01 … 2026-11-30 (24 mies.) |
