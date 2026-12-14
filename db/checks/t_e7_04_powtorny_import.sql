-- Etap 7, test 4: powtórny import tej samej dostawy niczego nie dubluje (NFR-07, idempotencja).
-- Liczymy wiersze i sumy kwot we wszystkich tabelach core, mart i staging, wczytujemy dane demo drugi raz
-- i porównujemy. Dane syntetyczne, wszystko w transakcji zakończonej ROLLBACK.
\set ON_ERROR_STOP on
BEGIN;

CREATE FUNCTION pg_temp.table_counts() RETURNS TABLE (table_name text, row_count bigint)
LANGUAGE plpgsql AS $$
DECLARE
    r record;
BEGIN
    FOR r IN
        SELECT n.nspname, c.relname
        FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p') AND n.nspname IN ('core', 'mart', 'staging')
    LOOP
        table_name := r.nspname || '.' || r.relname;
        EXECUTE format('SELECT count(*) FROM %I.%I', r.nspname, r.relname) INTO row_count;
        RETURN NEXT;
    END LOOP;
END $$;

CREATE TEMP TABLE before_counts AS SELECT * FROM pg_temp.table_counts();
CREATE TEMP TABLE before_sums AS
SELECT (SELECT sum(line_net_pln) FROM core.sales_order_line) AS core_net,
       (SELECT sum(line_net_pln) FROM mart.fact_sales_line) AS mart_net,
       (SELECT sum(net_amount_pln) FROM mart.fact_sales_correction) AS corrections,
       (SELECT sum(cost_net_pln) FROM mart.fact_campaign_cost) AS campaign_cost;

\echo '--- Drugi import tej samej dostawy demo'
\ir ../demo/001_dane_demo.sql
\set ON_ERROR_STOP on

CREATE FUNCTION pg_temp.expect(p_ok boolean, p_label text) RETURNS text
LANGUAGE plpgsql AS $$
BEGIN
    IF p_ok IS NOT TRUE THEN
        RAISE EXCEPTION 'BŁĄD %', p_label;
    END IF;
    RETURN 'OK   ' || p_label;
END $$;

SELECT pg_temp.expect(count(*) = 0,
                      'po drugim imporcie liczba wierszy bez zmian we wszystkich tabelach'
                      || coalesce(': ' || string_agg(b.table_name || ' ' || b.row_count || ' -> ' || a.row_count, ', '), ''))
FROM before_counts AS b JOIN pg_temp.table_counts() AS a USING (table_name)
WHERE a.row_count <> b.row_count;
SELECT pg_temp.expect(b.core_net = a.core_net AND b.mart_net = a.mart_net AND b.corrections = a.corrections
                      AND b.campaign_cost = a.campaign_cost,
                      'sumy sprzedaży, korekt i kosztu kampanii bez zmian')
FROM before_sums AS b,
     (SELECT (SELECT sum(line_net_pln) FROM core.sales_order_line) AS core_net,
             (SELECT sum(line_net_pln) FROM mart.fact_sales_line) AS mart_net,
             (SELECT sum(net_amount_pln) FROM mart.fact_sales_correction) AS corrections,
             (SELECT sum(cost_net_pln) FROM mart.fact_campaign_cost) AS campaign_cost) AS a;
SELECT pg_temp.expect(count(*) = 1, 'dostawa demo zarejestrowana raz (ten sam manifest_hash)')
FROM staging.delivery WHERE generator_version = 'demo-etap7';
SELECT pg_temp.expect(sum(violations) = 0, 'kontrole jakości po drugim imporcie: 0 naruszeń')
FROM core.quality_check();

\echo 'Test e7_04 zakończony: wszystkie sprawdzenia OK'
ROLLBACK;
