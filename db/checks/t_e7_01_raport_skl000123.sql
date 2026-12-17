-- Etap 7, test 1: wynik raportu na danych demo (zamówienie SKL-000123 i MP-000777).
-- Oczekiwane liczby pochodzą z tabeli „Wynik raportu za październik 2026” w etapie 4. Dane są syntetyczne.
-- Raport czyta tylko mart. Wszystko w transakcji zakończonej ROLLBACK.
\set ON_ERROR_STOP on
BEGIN;

CREATE FUNCTION pg_temp.expect(p_ok boolean, p_label text) RETURNS text
LANGUAGE plpgsql AS $$
BEGIN
    IF p_ok IS NOT TRUE THEN
        RAISE EXCEPTION 'BŁĄD %', p_label;
    END IF;
    RETURN 'OK   ' || p_label;
END $$;

CREATE FUNCTION pg_temp.expect_error(p_sql text, p_state text, p_label text) RETURNS text
LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        IF SQLSTATE = p_state THEN
            RETURN 'OK   ' || p_label;
        END IF;
        RAISE EXCEPTION 'BŁĄD % : oczekiwano SQLSTATE %, jest % (%)', p_label, p_state, SQLSTATE, SQLERRM;
    END;
    RAISE EXCEPTION 'BŁĄD % : polecenie przeszło, a miało zostać odrzucone', p_label;
END $$;

-- Sprzedaż października liczona tak jak w raporcie: po dniu sprzedaży, czyli pierwszej płatności (ADR-003).
CREATE TEMP VIEW oct AS
SELECT f.*, d.date_day AS sale_day
FROM mart.fact_sales_line AS f
JOIN mart.dim_date AS d ON d.date_key = f.sale_date_key
WHERE f.sale_date_key BETWEEN 20261001 AND 20261031;

\echo '--- Sprzedaż i marża za październik 2026'
SELECT pg_temp.expect(sum(line_net_pln) = 180.00 AND min(sale_day) = date '2026-10-15' AND max(sale_day) = date '2026-10-15',
                      'sprzedaż netto 180,00 zł zaksięgowana 15.10, w dniu płatności (ADR-003)')
FROM oct;
SELECT pg_temp.expect(count(DISTINCT order_id) = 1 AND sum(line_net_pln) / count(DISTINCT order_id) = 180.00,
                      '1 zamówienie, AOV 180,00 zł: dwie pozycje i dwie paczki nie zwiększają liczby zamówień')
FROM oct;
SELECT pg_temp.expect(sum(cogs_pln) FILTER (WHERE cost_status = 'pełny') = 120.00
                      AND sum(line_net_pln) - sum(cogs_pln) FILTER (WHERE cost_status = 'pełny') = 60.00
                      AND round(100 * (sum(line_net_pln) - sum(cogs_pln)) / sum(line_net_pln), 2) = 33.33,
                      'koszt 120,00 zł i marża 60,00 zł (33,33%)')
FROM oct;
SELECT pg_temp.expect(count(*) = 1 AND bool_and(unit_cost_pln = 30.00), 'koszt A z wersji ważnej 14.10 (30 zł), a nie z 15.10 (32 zł) (ADR-004)')
FROM oct WHERE order_line_id = 90011;
SELECT pg_temp.expect(bool_and(c.segment = 'B2C'), 'segment B2C: wersja klienta z dnia złożenia zamówienia')
FROM oct JOIN mart.dim_customer AS c USING (customer_key);

\echo '--- Korekty i wynik po korektach (FR-08)'
SELECT pg_temp.expect(sum(net_amount_pln) = -90.00 AND sum(cogs_reversal_pln) = -60.00
                      AND min(approval_date_key) = 20261024 AND min(sale_date_key) = 20261015,
                      'korekta -90,00 zł sprzedaży i -60,00 zł kosztu, zaksięgowana 24.10')
FROM mart.fact_sales_correction WHERE approval_date_key BETWEEN 20261001 AND 20261031;
SELECT pg_temp.expect(s.net + k.net = 90.00 AND (s.net - s.cogs) + (k.net - k.cogs) = 30.00,
                      'po korektach sprzedaż 90,00 zł i marża 30,00 zł; sprzedaż z 15.10 bez zmian')
FROM (SELECT sum(line_net_pln) AS net, sum(cogs_pln) AS cogs FROM oct) AS s,
     (SELECT sum(net_amount_pln) AS net, sum(cogs_reversal_pln) AS cogs FROM mart.fact_sales_correction
      WHERE approval_date_key BETWEEN 20261001 AND 20261031) AS k;
SELECT pg_temp.expect(sum(line_net_pln) - sum(cogs_pln) - sum(shipment_cost_pln) = 38.00,
                      'wynik po kosztach paczek 60,00 - 22,00 = 38,00 zł (FR-29)')
FROM oct;

\echo '--- Logistyka (FR-21) i stany (FR-19)'
SELECT pg_temp.expect(count(*) = 2 AND bool_and(is_on_time)
                      AND bool_or(shipped_by_cutoff) AND NOT bool_and(shipped_by_cutoff),
                      'P1 i P2 na czas; P1 wysłana przed cutoffem, P2 dzień później')
FROM mart.fact_shipment WHERE order_id = 9001;
SELECT pg_temp.expect(100.0 * count(*) FILTER (WHERE all_on_time) / count(*) = 100,
                      'terminowość 100% (1 z 1 zamówień)')
FROM (SELECT order_id, bool_and(is_on_time) AS all_on_time FROM mart.fact_shipment GROUP BY order_id) AS x;
SELECT pg_temp.expect(count(*) = 1 AND bool_and(f.file_status = 'brak' AND f.row_count IS NULL),
                      'W2 15.10: brak pliku to brak danych, a nie zero (FR-19)')
FROM mart.fact_stock_file AS f JOIN mart.dim_warehouse AS w USING (warehouse_key)
WHERE f.date_key = 20261015 AND w.warehouse_code = 'W2';
SELECT pg_temp.expect(count(*) = 1 AND bool_and(f.file_status = 'dostarczony' AND f.missing_rows = 1),
                      'W1 15.10: plik bez wiersza SKU B (missing_rows = 1)')
FROM mart.fact_stock_file AS f JOIN mart.dim_warehouse AS w USING (warehouse_key)
WHERE f.date_key = 20261015 AND w.warehouse_code = 'W1';
SELECT pg_temp.expect(count(*) = 1, 'reject_log: B-05 z kluczem 2026-10-15|W1|SKU-B')
FROM staging.reject_log WHERE reason_code = 'B-05' AND record_key = '2026-10-15|W1|SKU-B';

\echo '--- Konwersja (FR-12): wszystkie złożone zamówienia sklepu, mianownik to sesje ze zgodą'
SELECT pg_temp.expect(o.n = 2 AND s.n = 1 AND 100.0 * o.n / s.n = 200,
                      'październik: 2 zamówienia sklepu (także nieopłacone) na 1 mierzoną sesję = 200 na 100 sesji')
FROM (SELECT count(*) AS n FROM mart.fact_order AS f JOIN mart.dim_channel AS c USING (channel_key)
      WHERE c.channel_code = 'SHOP' AND f.order_date_key BETWEEN 20261001 AND 20261031) AS o,
     (SELECT count(*) AS n FROM mart.fact_web_session
      WHERE has_consent AND date_key BETWEEN 20261001 AND 20261031) AS s;
SELECT pg_temp.expect(count(*) = 1 AND bool_and(NOT is_paid AND is_cancelled_before_payment AND sale_date_key = -1 AND campaign_key = -1),
                      'SKL-000124: nieopłacone, bez dnia sprzedaży, nieprzypisane (sesja bez zgody)')
FROM mart.fact_order WHERE order_number = 'SKL-000124';

\echo '--- Lejek karty produktu (FR-18): kupione pozycje, a nie sztuki'
SELECT pg_temp.expect(count(*) = 2 AND bool_and(c.lines IS NOT DISTINCT FROM m.lines),
                      'kupione pozycje w mart zgadzają się z zamówieniami ze zgodą w core, dzień po dniu i dla każdego SKU')
FROM (SELECT core.date_key(core.warsaw_date(o.ordered_at)) AS date_key, l.sku_id, count(*) AS lines
      FROM core.sales_order AS o
      JOIN core.web_session AS w ON w.session_id = o.session_id AND w.has_consent
      JOIN core.sales_order_line AS l USING (order_id)
      GROUP BY 1, 2) AS c
FULL JOIN (SELECT f.date_key, p.sku_id, sum(f.purchased_lines) AS lines
           FROM mart.fact_product_funnel_daily AS f JOIN mart.dim_product AS p USING (product_key)
           WHERE f.purchased_lines > 0
           GROUP BY 1, 2) AS m USING (date_key, sku_id);
SELECT pg_temp.expect(count(*) = 1 AND bool_and(f.purchased_lines = 1 AND s.quantity = 2 AND 100.0 * f.purchased_lines / nullif(f.product_views, 0) = 100),
                      'SKU A: 2 sztuki w jednej pozycji to 1 zakup na 1 wyświetlenie (100%, a nie 200%)')
FROM mart.fact_product_funnel_daily AS f
JOIN mart.fact_sales_line AS s ON s.order_line_id = 90011 AND s.product_key = f.product_key
WHERE f.date_key = 20261014;
SELECT pg_temp.expect(count(*) = 1 AND bool_and(purchased_lines = 1 AND 100.0 * purchased_lines / nullif(product_views, 0) IS NULL),
                      'SKU B: zakup bez wyświetlenia karty daje „brak podstawy”, a nie zero')
FROM mart.fact_product_funnel_daily WHERE date_key = 20261014 AND product_key = 1201;

\echo '--- Listopad: marketplace, prowizja (FR-29), niepełny koszt (FR-04), segment B2B, uzgodnienie (FR-30)'
SELECT pg_temp.expect(sum(line_net_pln) = 100.00 AND sum(commission_pln) = 10.00
                      AND array_agg(commission_pln ORDER BY order_line_id) = ARRAY[8.00, 2.00]::numeric[],
                      'MP-000777: prowizja 10 zł podzielona na 8 i 2 zł według wartości pozycji')
FROM mart.fact_sales_line WHERE order_number = 'MP-000777';
SELECT pg_temp.expect(sum(line_net_pln) FILTER (WHERE cost_status = 'pełny') - sum(cogs_pln) FILTER (WHERE cost_status = 'pełny') = 48.00
                      AND count(*) FILTER (WHERE cost_status = 'niepełny') = 1,
                      'marża tylko z kosztu pełnego (80 - 32 = 48 zł), obok 1 pozycja z kosztem niepełnym')
FROM mart.fact_sales_line WHERE order_number = 'MP-000777';
SELECT pg_temp.expect(bool_and(c.segment = 'B2B'), 'ten sam klient od 1.11 jest w segmencie B2B')
FROM mart.fact_sales_line AS f JOIN mart.dim_customer AS c USING (customer_key)
WHERE f.order_number = 'MP-000777';
SELECT pg_temp.expect(count(*) = 1 AND bool_and(r.source_amount_pln = 200 AND r.reported_amount_pln = 100 AND r.difference_pln = 100
                      AND s.net = r.reported_amount_pln),
                      'FR-30: zdublowane zamówienie daje różnicę +100 zł, a sprzedaż w raporcie zostaje 100 zł')
FROM mart.fact_source_reconciliation AS r,
     (SELECT sum(line_net_pln) AS net FROM mart.fact_sales_line WHERE order_number = 'MP-000777') AS s
WHERE r.source_record_id = 'MARKETPLACE|MP-000777';

\echo '--- Odbiorcy raportu (R-13, NFR-04)'
CREATE ROLE gb_test_cm_audio_demo NOLOGIN IN ROLE gb_category_manager;
INSERT INTO mart.security_user_category VALUES ('gb_test_cm_audio_demo', 21), ('gb_test_cm_audio_demo', 22);
SET LOCAL ROLE gb_test_cm_audio_demo;
SELECT pg_temp.expect(sum(line_net_pln) = 260.00 AND count(*) FILTER (WHERE order_line_id = 90032) = 0,
                      'category manager Audio widzi A i B (260 zł), a kabla z Akcesoriów nie')
FROM mart.fact_sales_line;
RESET ROLE;
SET LOCAL ROLE gb_marketing;
SELECT pg_temp.expect(sum(line_net_pln) = 280.00, 'marketing widzi sprzedaż netto (280 zł)') FROM mart.fact_sales_line;
SELECT pg_temp.expect_error('SELECT sum(commission_pln) FROM mart.fact_sales_line', '42501',
                            'marketing nie widzi prowizji (NFR-04)');
RESET ROLE;

\echo '--- Kontrole jakości na danych demo'
SELECT pg_temp.expect(count(*) >= 10 AND sum(violations) = 0, 'wszystkie kontrole jakości (co najmniej 10, R-07) bez naruszeń')
FROM core.quality_check();

SELECT rule_code AS kod, violations AS naruszenia, rule_name AS regula FROM core.quality_check() ORDER BY rule_code;

\echo 'Test e7_01 zakończony: wszystkie sprawdzenia OK'
ROLLBACK;
