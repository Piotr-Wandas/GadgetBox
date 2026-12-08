-- GB-06: próbny raport odczytuje tabelę z bazy.
-- Wynik pochodzi z tabel core.sales_order i core.sales_order_line przez widok mart.v_sales_line.
-- Dane są syntetyczne (zamówienie GB-DEMO-001).

\echo 'GB-06 | probny raport: sprzedaz netto i liczba zamowien wg dnia i kanalu'

SELECT sale_date                    AS dzien,
       channel_code                 AS kanal,
       count(DISTINCT order_id)     AS liczba_zamowien,
       sum(quantity)                AS sztuki,
       sum(line_net_pln)            AS sprzedaz_netto_pln
FROM mart.v_sales_line
GROUP BY sale_date, channel_code
ORDER BY sale_date, channel_code;

\echo 'Srodowisko:'

SELECT current_database()                         AS baza,
       current_user                               AS uzytkownik,
       inet_server_addr()                         AS host,
       inet_server_port()                         AS port,
       split_part(version(), ',', 1)              AS wersja,
       current_setting('server_encoding')         AS kodowanie,
       now() AT TIME ZONE 'Europe/Warsaw'         AS czas_odczytu_warszawa;
