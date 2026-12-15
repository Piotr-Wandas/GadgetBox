-- GB-06: próbny raport czyta tylko warstwę mart (gwiazda sprzedaży z etapu 4).
-- Dane są syntetyczne: zamówienia SKL-000123, SKL-000124 i MP-000777 z danych demo etapu 7.

\echo 'GB-06 | sprzedaż wg dnia sprzedaży i kanału: pozycje opłacone, korekty pokazane osobno'

SELECT d.date_day                                                  AS dzien_sprzedazy,
       c.channel_code                                              AS kanal,
       count(DISTINCT f.order_id)                                  AS zamowienia,
       sum(f.quantity)                                             AS sztuki,
       sum(f.line_net_pln)                                         AS sprzedaz_netto_pln,
       sum(f.cogs_pln) FILTER (WHERE f.cost_status = 'pełny')      AS koszt_pelny_pln,
       sum(f.line_net_pln - f.cogs_pln) FILTER (WHERE f.cost_status = 'pełny') AS marza_pln,
       count(*) FILTER (WHERE f.cost_status <> 'pełny')            AS pozycje_bez_pelnego_kosztu,
       sum(f.commission_pln)                                       AS prowizja_pln
FROM mart.fact_sales_line AS f
JOIN mart.dim_date AS d ON d.date_key = f.sale_date_key
JOIN mart.dim_channel AS c USING (channel_key)
GROUP BY d.date_day, c.channel_code
ORDER BY d.date_day, c.channel_code;

\echo 'GB-06 | korekty wg dnia zatwierdzenia'

SELECT d.date_day             AS dzien_korekty,
       count(*)               AS korekty,
       sum(k.net_amount_pln)    AS korekta_sprzedazy_pln,
       sum(k.cogs_reversal_pln) AS korekta_kosztu_pln
FROM mart.fact_sales_correction AS k
JOIN mart.dim_date AS d ON d.date_key = k.approval_date_key
GROUP BY d.date_day
ORDER BY d.date_day;

\echo 'Kontrole jakości (wynik 0 oznacza brak naruszeń):'

SELECT rule_code AS kod, violations AS naruszenia, rule_name AS regula
FROM core.quality_check()
ORDER BY rule_code;

\echo 'Środowisko:'

SELECT current_database()                         AS baza,
       current_user                               AS uzytkownik,
       inet_server_addr()                         AS host,
       inet_server_port()                         AS port,
       split_part(version(), ',', 1)              AS wersja,
       current_setting('server_encoding')         AS kodowanie,
       now() AT TIME ZONE 'Europe/Warsaw'         AS czas_odczytu_warszawa;
