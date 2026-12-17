-- GB-13, etap 6 projektu bazy: test schematu po migracjach 001–008.
-- Dane testowe mają kody z przedrostkiem T13, więc test działa także na bazie z danymi demo.
-- Sprawdza liczbę tabel, rekordy specjalne, kalendarz, ograniczenia (SCD2, NULLS NOT DISTINCT, wartość pozycji),
-- uprawnienia ról według stref i RLS kategorii. Dane są syntetyczne. Wszystko w transakcji, na końcu ROLLBACK.
\set ON_ERROR_STOP on
BEGIN;

-- Pomocnik: wykonuje polecenie i wymaga błędu o podanym kodzie SQLSTATE.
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

CREATE FUNCTION pg_temp.expect(p_ok boolean, p_label text) RETURNS text
LANGUAGE plpgsql AS $$
BEGIN
    IF p_ok IS NOT TRUE THEN
        RAISE EXCEPTION 'BŁĄD %', p_label;
    END IF;
    RETURN 'OK   ' || p_label;
END $$;

\echo '--- 1. Struktura'
SELECT pg_temp.expect(count(*) = 46, 'staging: 46 tabel (rejestr 6 + 40 plików kontraktu)')
FROM pg_tables WHERE schemaname = 'staging';
SELECT pg_temp.expect(count(*) = 38, 'core: 38 tabel')
FROM pg_tables WHERE schemaname = 'core';
SELECT pg_temp.expect(count(*) FILTER (WHERE tablename LIKE 'fact\_%') = 14
                      AND count(*) FILTER (WHERE tablename LIKE 'dim\_%') = 9, 'mart: 14 faktów i 9 wymiarów')
FROM pg_tables WHERE schemaname = 'mart';
SELECT pg_temp.expect(count(*) = 0, 'każda tabela core i mart ma opis (NFR-12)')
FROM pg_tables AS t
WHERE t.schemaname IN ('core', 'mart')
  AND obj_description(format('%I.%I', t.schemaname, t.tablename)::regclass, 'pg_class') IS NULL;
SELECT pg_temp.expect(count(*) = 0, 'core i mart bez kolumn z danymi osobowymi (ADR-006)')
FROM information_schema.columns
WHERE table_schema IN ('core', 'mart')
  AND column_name IN ('email', 'guest_email', 'first_name', 'last_name', 'phone', 'street', 'description',
                      'contact_name', 'contact_email', 'contact_phone', 'delivery_name', 'delivery_street');

\echo '--- 2. Rekordy specjalne i kalendarz'
SELECT pg_temp.expect(EXISTS (SELECT 1 FROM core.sku WHERE sku_id = -1), 'core.sku -1 nieznany (RZ-01)');
SELECT pg_temp.expect((SELECT count(*) FROM mart.dim_channel WHERE channel_key IN (0, -1)) = 2, 'dim_channel 0 Cała firma i -1');
SELECT pg_temp.expect((SELECT count(*) FROM mart.dim_campaign WHERE campaign_key IN (-1, -2)) = 2, 'dim_campaign -1 i -2');
SELECT pg_temp.expect((SELECT count(*) FROM core.calendar_day) = 1461, 'kalendarz 2024–2027: 1461 dni');
SELECT pg_temp.expect((SELECT count(*) FROM mart.dim_date) = 1462, 'dim_date: 1461 dni i -1');
SELECT pg_temp.expect(
    (SELECT array_agg(core.easter_sunday(y) ORDER BY y) FROM generate_series(2024, 2027) AS y)
    = ARRAY[date '2024-03-31', date '2025-04-20', date '2026-04-05', date '2027-03-28'], 'Wielkanoc 2024–2027');
SELECT pg_temp.expect((SELECT count(*) FROM core.calendar_day WHERE year = 2026 AND is_holiday) = 14,
                      '2026: 14 świąt (z Wigilią)');
SELECT pg_temp.expect((SELECT count(*) FROM core.calendar_day WHERE year = 2026 AND is_working_day) = 253,
                      '2026: 253 dni robocze (261 pon.–pt. minus 8 świąt w tygodniu)');
SELECT pg_temp.expect(count(*) = 1 AND bool_and(NOT is_working_day AND holiday_name = 'Boże Ciało'), '4.06.2026 Boże Ciało, dzień wolny')
FROM core.calendar_day WHERE date_day = date '2026-06-04';

\echo '--- 3. Ograniczenia na przykładzie zamówienia jak SKL-000123 (dane syntetyczne, kody T13)'
INSERT INTO core.category (category_code, category_name) VALUES ('T13-AUDIO', 'Audio');
INSERT INTO core.brand (brand_code, brand_name) VALUES ('T13-DEMO', 'Marka demo');
INSERT INTO core.product (product_code, product_name, category_id, brand_id)
SELECT 'T13-P-A', 'Produkt A', c.category_id, b.brand_id
FROM core.category AS c CROSS JOIN core.brand AS b
WHERE c.category_code = 'T13-AUDIO' AND b.brand_code = 'T13-DEMO';
INSERT INTO core.sku (sku_code, product_id, variant_name)
SELECT 'T13-SKU-A', product_id, 'wariant A' FROM core.product WHERE product_code = 'T13-P-A';
INSERT INTO core.sku_cost_version (sku_id, valid_from, valid_to, is_current, unit_cost_pln, is_complete)
SELECT sku_id, date '2026-09-01', date '2026-10-14', FALSE, 30.00, TRUE FROM core.sku WHERE sku_code = 'T13-SKU-A';
INSERT INTO core.sku_cost_version (sku_id, valid_from, valid_to, is_current, unit_cost_pln, is_complete)
SELECT sku_id, date '2026-10-15', NULL, TRUE, 32.00, TRUE FROM core.sku WHERE sku_code = 'T13-SKU-A';
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sku_cost_version (sku_id, valid_from, valid_to, is_current, unit_cost_pln, is_complete)
      SELECT sku_id, DATE '2026-10-10', DATE '2026-10-20', false, 31.00, true FROM core.sku WHERE sku_code = 'T13-SKU-A'$$,
    '23P01', 'SCD2: nakładające się okresy kosztu odrzucone (ADR-004)');
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sku_cost_version (sku_id, valid_from, valid_to, is_current, unit_cost_pln, is_complete)
      SELECT sku_id, DATE '2026-08-01', DATE '2026-08-31', true, 29.00, true FROM core.sku WHERE sku_code = 'T13-SKU-A'$$,
    '23514', 'SCD2: is_current musi odpowiadać pustemu valid_to');

INSERT INTO core.sales_order (channel_id, order_number, order_type, is_guest, ordered_at, paid_at, current_status,
                              basket_discount_pln, run_id)
SELECT channel_id, 'T13-000123', 'sale', FALSE, '2026-10-14 23:50+02', '2026-10-15 00:20+02', 'delivered', 20.00, 0
FROM core.channel WHERE channel_code = 'SHOP';
INSERT INTO core.sales_order_line (order_id, line_no, sku_id, source_sku_code, quantity, unit_price_net_pln,
                                   basket_discount_alloc_pln, line_net_pln, unit_cost_pln, cost_status, commission_pln, run_id)
SELECT o.order_id, 1, s.sku_id, 'OF-A', 2, 50.00, 10.00, 90.00, 30.00, 'pełny', 0, 0
FROM core.sales_order AS o, core.sku AS s WHERE o.order_number = 'T13-000123' AND s.sku_code = 'T13-SKU-A';
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sales_order_line (order_id, line_no, sku_id, source_sku_code, quantity, unit_price_net_pln,
                                         basket_discount_alloc_pln, line_net_pln, cost_status, run_id)
      SELECT order_id, 2, -1, 'OF-X', 1, 100.00, 10.00, 100.00, 'brak', 0 FROM core.sales_order WHERE order_number = 'T13-000123'$$,
    '23514', 'wartość pozycji musi równać się cena × ilość − rabaty (FR-01)');
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sales_order_line (order_id, line_no, sku_id, source_sku_code, quantity, unit_price_net_pln,
                                         basket_discount_alloc_pln, line_net_pln, cost_status, run_id)
      SELECT order_id, 2, -1, 'OF-X', 1, 100.00, 10.00, 90.00, 'pełny', 0 FROM core.sales_order WHERE order_number = 'T13-000123'$$,
    '23514', 'koszt „pełny” wymaga kwoty kosztu; brak kosztu to status „brak” (FR-04, NFR-11)');
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sales_order (channel_id, order_number, order_type, is_guest, ordered_at, current_status, run_id)
      SELECT channel_id, 'T13-000123', 'sale', true, now(), 'placed', 0 FROM core.channel WHERE channel_code = 'SHOP'$$,
    '23505', 'klucz naturalny zamówienia: kanał + numer (L-01)');
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sales_order (channel_id, order_number, order_type, is_guest, ordered_at, current_status, run_id)
      SELECT channel_id, 'WYM-1', 'exchange', true, now(), 'placed', 0 FROM core.channel WHERE channel_code = 'SHOP'$$,
    '23514', 'zamówienie wymiany wymaga sprawy RMA (K-07)');

INSERT INTO core.sales_plan (plan_month, channel_id, plan_version, net_plan_pln)
VALUES (date '2026-10-01', NULL, 'T13-budzet', 100000.00);
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sales_plan (plan_month, channel_id, plan_version, net_plan_pln)
      VALUES (DATE '2026-10-01', NULL, 'T13-budzet', 1.00)$$,
    '23505', 'NULLS NOT DISTINCT: drugi plan całej firmy z tą samą wersją odrzucony (K-17)');
SELECT pg_temp.expect_error(
    $$INSERT INTO core.sales_plan (plan_month, channel_id, plan_version, net_plan_pln)
      VALUES (DATE '2026-10-15', NULL, 'T13-budzet', 1.00)$$,
    '23514', 'miesiąc planu to pierwszy dzień miesiąca (B-11)');
SELECT pg_temp.expect_error(
    $$INSERT INTO mart.fact_stock_file (date_key, warehouse_key, file_status, row_count) VALUES (20261015, -1, 'brak', 0)$$,
    '23514', 'brak pliku stanów nie może mieć 0 wierszy: brak danych ≠ zero (FR-19)');
SELECT pg_temp.expect_error(
    $$INSERT INTO mart.fact_order (order_id, order_number, order_type, order_date_key, sale_date_key, channel_key,
          customer_key, campaign_key, is_paid, is_cancelled_before_payment, unassigned_commission_pln, run_id)
      VALUES (991002, 'T13-000124', 'sale', 20261014, 20261015, -1, -1, -1, false, false, 0, 0)$$,
    '23514', 'fact_order: nieopłacone zamówienie ma datę sprzedaży -1 (FR-12)');
INSERT INTO mart.fact_source_reconciliation (month_date_key, channel_key, record_type, source_record_id,
    source_amount_pln, reported_amount_pln, difference_pln, reason_code, reason_text, run_id)
VALUES (20261001, -1, 'zamówienie', 'SHOP|T13-000125', 240.00, 120.00, 120.00, 'RZ-08', 'zdublowany wiersz zamówienia', 0);
SELECT pg_temp.expect_error(
    $$INSERT INTO mart.fact_source_reconciliation (month_date_key, channel_key, record_type, source_record_id,
          source_amount_pln, reported_amount_pln, difference_pln, reason_code, reason_text, run_id)
      VALUES (20261001, -1, 'zamówienie', 'SHOP|T13-000126', 240.00, 120.00, -120.00, 'RZ-08', 'x', 0)$$,
    '23514', 'FR-30: różnica = źródło − raport');
SELECT pg_temp.expect_error(
    $$INSERT INTO staging.reject_log (run_id, step, source_system, table_name, record_key, kind, reason_code, reason_text)
      VALUES (1, 'import', 'shop', 'orders', 'X', 'rozbieżność', 'T-02', 'x')$$,
    '23514', 'reject_log: błąd techniczny T-xx jest zawsze odrzuceniem na imporcie');

\echo '--- 4. Uprawnienia ról według stref (ADR-002, ADR-006)'
SET LOCAL ROLE gb_reader;
SELECT pg_temp.expect_error('SELECT 1 FROM core.sales_order LIMIT 1', '42501', 'gb_reader nie czyta core');
SELECT pg_temp.expect_error('SELECT 1 FROM staging.shop_customers LIMIT 1', '42501', 'gb_reader nie czyta staging (dane osobowe)');
SELECT pg_temp.expect((SELECT count(*) FROM mart.fact_sales_line) >= 0, 'gb_reader czyta mart');
SELECT pg_temp.expect_error('DELETE FROM mart.fact_sales_line', '42501', 'gb_reader nie zmienia mart');
RESET ROLE;

SET LOCAL ROLE gb_marketing;
SELECT pg_temp.expect((SELECT count(line_net_pln) FROM mart.fact_sales_line) >= 0, 'gb_marketing czyta sprzedaż netto');
SELECT pg_temp.expect_error('SELECT cogs_pln FROM mart.fact_sales_line', '42501', 'gb_marketing nie czyta kosztu (NFR-04)');
SELECT pg_temp.expect_error('SELECT unit_cost_pln FROM mart.dim_product', '42501', 'gb_marketing nie czyta kosztu SKU (NFR-04)');
SELECT pg_temp.expect_error('SELECT unassigned_commission_pln FROM mart.fact_order', '42501',
                            'gb_marketing nie czyta prowizji zamówienia (NFR-04)');
RESET ROLE;

SET LOCAL ROLE gb_loader;
-- Próbny import: rola zapisuje rejestr, wiersz pliku i liczności, a potem zamyka przebieg (GB-13, GB-14).
INSERT INTO staging.load_run (source_system) VALUES ('shop') RETURNING run_id AS t13_run \gset
INSERT INTO staging.delivery (run_id, generator, generator_version, seed, data_date, manifest_hash, is_synthetic)
VALUES (:t13_run, 'GB-10', 'T13', 1, date '2026-10-14', encode(sha256('T13-manifest'), 'hex'), TRUE)
RETURNING delivery_id AS t13_delivery \gset
INSERT INTO staging.load_file (run_id, delivery_id, source_system, file_name, file_hash, data_date, row_count)
VALUES (:t13_run, :t13_delivery, 'shop', 'shop/orders.csv', encode(sha256('T13-orders'), 'hex'), date '2026-10-14', 2)
RETURNING load_file_id AS t13_file \gset
INSERT INTO staging.shop_orders (load_file_id, row_no, run_id, order_number, order_type, ordered_at, order_net_pln)
VALUES (:t13_file, 1, :t13_run, 'T13-000200', 'sale', '2026-10-14T23:50:00+02:00', '180.00');
INSERT INTO staging.reject_log (run_id, load_file_id, step, source_system, table_name, record_key, kind, reason_code, reason_text)
VALUES (:t13_run, :t13_file, 'import', 'shop', 'shop_orders', 'wiersz 2', 'odrzucenie', 'T-02', 'zły typ pola');
INSERT INTO staging.load_count (run_id, step, table_name, rows_read, rows_accepted, rows_rejected)
VALUES (:t13_run, 'import', 'shop_orders', 2, 1, 1);
UPDATE staging.load_run SET finished_at = now(), status = 'succeeded' WHERE run_id = :t13_run;
SELECT pg_temp.expect(count(*) = 1 AND bool_and(o.order_number = 'T13-000200' AND r.status = 'succeeded' AND c.rows_read = 2),
                      'gb_loader zapisuje próbny rekord w staging, rejestr i liczności, po czym zamyka przebieg')
FROM staging.load_run AS r JOIN staging.shop_orders AS o USING (run_id) JOIN staging.load_count AS c USING (run_id)
WHERE r.run_id = :t13_run;
SELECT pg_temp.expect_error($$UPDATE staging.shop_orders SET order_net_pln = '0.00'$$, '42501',
                            'gb_loader nie zmienia wczytanych wierszy');
SELECT pg_temp.expect_error('DELETE FROM staging.reject_log', '42501', 'gb_loader nie usuwa wpisów z rejestru odrzuceń');
SELECT pg_temp.expect_error('CREATE TABLE staging.t13_x (id integer)', '42501', 'gb_loader nie tworzy tabel');
SELECT pg_temp.expect_error('SELECT 1 FROM core.sales_order LIMIT 1', '42501', 'gb_loader nie ma dostępu do core');
SELECT pg_temp.expect_error($$INSERT INTO mart.dim_promotion (promotion_code, promotion_name) VALUES ('X', 'X')$$,
                            '42501', 'gb_loader nie zapisuje mart');
RESET ROLE;

SET LOCAL ROLE gb_transform;
SELECT pg_temp.expect_error('INSERT INTO staging.shop_orders (load_file_id, row_no, run_id) VALUES (1, 1, 1)',
                            '42501', 'gb_transform nie zapisuje plików staging');
INSERT INTO core.brand (brand_code, brand_name) VALUES ('T-BRAND', 'Zapis transformacji');
SELECT pg_temp.expect(EXISTS (SELECT 1 FROM core.brand WHERE brand_code = 'T-BRAND'), 'gb_transform zapisuje core (klucz identity)');
RESET ROLE;

\echo '--- 5. RLS kategorii (R-13)'
CREATE ROLE gb_test_cm_audio NOLOGIN IN ROLE gb_category_manager;
INSERT INTO mart.dim_product (product_key, sku_id, sku_code, sku_name, product_name, brand_name, category_id,
                              category_name, is_bundle, is_seasonal, is_active, valid_from, is_current)
VALUES (991001, 991, 'T13-SKU-A', 'A', 'Produkt A', 'Marka', 99010, 'Audio', FALSE, FALSE, TRUE, date '2026-01-01', TRUE),
       (991002, 992, 'T13-SKU-T', 'T', 'Produkt T', 'Marka', 99020, 'Telefony', FALSE, FALSE, TRUE, date '2026-01-01', TRUE);
INSERT INTO mart.fact_sales_line (order_line_id, order_id, order_number, sale_date_key, order_date_key, product_key,
    customer_key, channel_key, campaign_key, promotion_key, is_first_order, quantity, gross_value_pln,
    product_discount_pln, basket_discount_pln, line_net_pln, cost_status, commission_pln, run_id)
VALUES (991001, 991001, 'T13-1', 20261015, 20261014, 991001, -1, -1, -1, -1, TRUE, 1, 100, 0, 0, 100, 'brak', 0, 0),
       (991002, 991002, 'T13-2', 20261015, 20261015, 991002, -1, -1, -1, -1, TRUE, 1, 200, 0, 0, 200, 'brak', 0, 0);
INSERT INTO mart.security_user_category VALUES ('gb_test_cm_audio', 99010);

SET LOCAL ROLE gb_test_cm_audio;
SELECT pg_temp.expect((SELECT sum(line_net_pln) FROM mart.fact_sales_line WHERE order_number LIKE 'T13-%') = 100,
                      'category manager Audio widzi tylko sprzedaż Audio (100 z 300 zł)');
SELECT pg_temp.expect((SELECT count(*) FROM mart.dim_product WHERE product_key > 0) = 1,
                      'category manager Audio widzi tylko produkty Audio');
RESET ROLE;
SET LOCAL ROLE gb_reader;
SELECT pg_temp.expect((SELECT sum(line_net_pln) FROM mart.fact_sales_line WHERE order_number LIKE 'T13-%') = 300, 'gb_reader (zarząd) widzi całą sprzedaż');
RESET ROLE;

\echo 'Test schematu GB-13 zakończony: wszystkie sprawdzenia OK'
ROLLBACK;
