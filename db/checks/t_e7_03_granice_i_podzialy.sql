-- Etap 7, test 3: przypadki z listy zespołu.
--   granica wersji kosztu i segmentu (czas warszawski), atrybucja ze zgodą,
--   pozycja w dwóch paczkach i reguła B-04, podział prowizji i rabatu co do grosza.
-- Dane syntetyczne, wszystko w transakcji zakończonej ROLLBACK.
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

\echo '--- Granica wersji kosztu: 14.10 23:59 i 15.10 00:00 w Warszawie (ADR-003, ADR-004)'
SELECT pg_temp.expect(core.warsaw_date('2026-10-14 21:59:59+00') = date '2026-10-14'
                      AND core.warsaw_date('2026-10-14 22:00:00+00') = date '2026-10-15',
                      'w październiku (CEST) dzień warszawski zmienia się o 22:00 UTC');
SELECT pg_temp.expect(count(*) = 1 AND bool_and(c.sku_cost_version_id = 101 AND c.unit_cost_pln = 30.00 AND c.cost_status = 'pełny'),
                      'zamówienie 14.10 23:59: koszt A 30 zł z wersji 101')
FROM core.sku_cost_on(201, core.warsaw_date('2026-10-14 23:59+02')) AS c;
SELECT pg_temp.expect(count(*) = 1 AND bool_and(c.sku_cost_version_id = 102 AND c.unit_cost_pln = 32.00),
                      'zamówienie 15.10 00:00: koszt A 32 zł z wersji 102')
FROM core.sku_cost_on(201, core.warsaw_date('2026-10-15 00:00+02')) AS c;
SELECT pg_temp.expect(count(*) = 1 AND bool_and(c.cost_status = 'niepełny'), 'koszt C z przyjęcia bez transportu jest niepełny (FR-04)')
FROM core.sku_cost_on(203, date '2026-11-05') AS c;
SELECT pg_temp.expect(NOT EXISTS (SELECT 1 FROM core.sku_cost_on(201, date '2026-08-31')),
                      'przed pierwszą wersją kosztu nie ma wiersza, czyli status „brak”');
SELECT pg_temp.expect(count(*) = 122 AND bool_and(n = 1),
                      'każdy dzień od 1.09 do 31.12 ma dokładnie jedną wersję kosztu A (wersje się nie nakładają)')
FROM (SELECT d, count(c.sku_cost_version_id) AS n
      FROM generate_series(date '2026-09-01', date '2026-12-31', interval '1 day') AS d
      LEFT JOIN LATERAL core.sku_cost_on(201, d::date) AS c ON TRUE
      GROUP BY d) AS x;

\echo '--- Granica segmentu klienta: 31.10 23:59 i 1.11 00:00 w Warszawie (po zmianie czasu, CET)'
SELECT pg_temp.expect(core.customer_segment_on(501, core.warsaw_date('2026-10-31 22:59+00')) = 'B2C',
                      '31.10 23:59 w Warszawie (22:59 UTC): B2C');
SELECT pg_temp.expect(core.customer_segment_on(501, core.warsaw_date('2026-10-31 23:00+00')) = 'B2B',
                      '1.11 00:00 w Warszawie (31.10 23:00 UTC): już B2B, choć w UTC to jeszcze październik');
SELECT pg_temp.expect(count(*) = 1 AND min(customer_key) = 5011,
                      'mart: 31.10 ważna jest jedna wersja klienta (5011)')
FROM mart.dim_customer WHERE customer_id = 501 AND date '2026-10-31' BETWEEN valid_from AND coalesce(valid_to, 'infinity');
SELECT pg_temp.expect(count(*) = 1 AND min(customer_key) = 5012,
                      'mart: 1.11 ważna jest jedna wersja klienta (5012)')
FROM mart.dim_customer WHERE customer_id = 501 AND date '2026-11-01' BETWEEN valid_from AND coalesce(valid_to, 'infinity');

\echo '--- Atrybucja ze zgodą (FR-14, NFR-05)'
INSERT INTO core.web_session (session_id, source_session_id, started_at, device, has_consent)
VALUES (997001, 'T7-S1', '2026-10-21 10:00+02', 'desktop', TRUE);
SELECT pg_temp.expect(core.attributed_campaign_code(7001) = 'JESIEN-26', 'sesja ze zgodą i kampanią: JESIEN-26');
SELECT pg_temp.expect(core.attributed_campaign_code(997001) = 'BRAK-KAMPANII', 'sesja ze zgodą bez kampanii: BRAK-KAMPANII');
SELECT pg_temp.expect(core.attributed_campaign_code(7002) = 'NIEPRZYPISANE', 'sesja bez zgody: NIEPRZYPISANE');
SELECT pg_temp.expect(core.attributed_campaign_code(NULL) = 'NIEPRZYPISANE', 'zamówienie bez sesji: NIEPRZYPISANE');
SELECT pg_temp.expect(count(*) = 2, 'w mart są oba rekordy specjalne kampanii (-1 i -2)')
FROM mart.dim_campaign WHERE campaign_code IN ('NIEPRZYPISANE', 'BRAK-KAMPANII');
SELECT pg_temp.expect(count(*) = 1 AND bool_and(f.session_id IS NULL AND f.campaign_key = -1),
                      'SKL-000124 w mart: bez sesji (brak zgody) i nieprzypisane')
FROM mart.fact_order AS f WHERE f.order_number = 'SKL-000124';

\echo '--- Pozycja podzielona na dwie paczki i reguła B-04'
INSERT INTO core.sales_order (order_id, channel_id, order_number, order_type, is_guest, ordered_at, paid_at,
                              current_status, run_id)
SELECT 997101, channel_id, 'T7-000001', 'sale', TRUE, '2026-10-21 10:00+02', '2026-10-21 10:05+02', 'paid', 0
FROM core.channel WHERE channel_code = 'SHOP';
INSERT INTO core.sales_payment (order_id, source_payment_id, confirmed_at, amount_pln, run_id)
VALUES (997101, 'T7-PAY-1', '2026-10-21 10:05+02', 100.00, 0);
INSERT INTO core.sales_order_line (order_line_id, order_id, line_no, sku_id, source_sku_code, quantity, unit_price_net_pln,
                                   line_net_pln, unit_cost_pln, cost_status, run_id)
VALUES (9971011, 997101, 1, 202, 'OF-B', 2, 50.00, 100.00, 60.00, 'pełny', 0);
INSERT INTO core.shipment (shipment_id, source_shipment_id, order_id, warehouse_id, carrier_id, delivery_method, shipped_at)
VALUES (997201, 'T7-P1', 997101, 901, 1701, 'courier', '2026-10-21 12:00+02'),
       (997202, 'T7-P2', 997101, 902, 1702, 'parcel_locker', '2026-10-22 09:00+02'),
       (997203, 'T7-P3', 997101, 901, 1701, 'courier', '2026-10-22 10:00+02');

INSERT INTO core.shipment_line (shipment_id, order_line_id, quantity) VALUES (997201, 9971011, 1);
INSERT INTO core.shipment_line (shipment_id, order_line_id, quantity) VALUES (997202, 9971011, 1);
SELECT pg_temp.expect(sum(quantity) = 2 AND count(*) = 2, 'pozycja 2 szt. w dwóch paczkach po 1 szt. przyjęta')
FROM core.shipment_line WHERE order_line_id = 9971011;
SELECT pg_temp.expect_error(
    $$INSERT INTO core.shipment_line (shipment_id, order_line_id, quantity) VALUES (997203, 9971011, 1)$$,
    '23514', 'B-04: trzecia paczka z tą samą pozycją odrzucona (3 > 2)');
SELECT pg_temp.expect_error(
    $$UPDATE core.shipment_line SET quantity = 2 WHERE shipment_id = 997202 AND order_line_id = 9971011$$,
    '23514', 'B-04: zwiększenie ilości w drugiej paczce odrzucone (1 + 2 > 2)');
UPDATE core.shipment_line SET quantity = 1 WHERE shipment_id = 997202 AND order_line_id = 9971011;
SELECT pg_temp.expect(TRUE, 'zmiana wiersza na tę samą ilość przechodzi (stara wersja wiersza nie jest liczona)');
SELECT pg_temp.expect(count(*) = 1 AND bool_and(violations = 0), 'kontrola B-04 po dwóch paczkach: 0 naruszeń')
FROM core.quality_check() WHERE rule_code = 'B-04';

\echo '--- Podział kwot co do grosza (FR-01, FR-29)'
SELECT pg_temp.expect(core.allocate_amount(10.00, ARRAY[80.00, 20.00]) = ARRAY[8.00, 2.00]::numeric[],
                      'prowizja 10 zł na pozycje 80 i 20 zł: 8 i 2 zł (FR-29)');
SELECT pg_temp.expect(core.allocate_amount(20.00, ARRAY[100.00, 100.00]) = ARRAY[10.00, 10.00]::numeric[],
                      'rabat koszykowy SKL-000123: 20 zł na dwie pozycje po 100 zł = 10 i 10 zł');
SELECT pg_temp.expect(core.allocate_amount(10.00, ARRAY[1, 1, 1]) = ARRAY[3.34, 3.33, 3.33]::numeric[],
                      '10 zł na trzy równe pozycje: 3,34 + 3,33 + 3,33 (grosz trafia do pierwszej)');
SELECT pg_temp.expect(core.allocate_amount(0.01, ARRAY[1, 1, 1]) = ARRAY[0.01, 0.00, 0.00]::numeric[],
                      '1 grosz na trzy pozycje: cały w pierwszej');
SELECT pg_temp.expect(core.allocate_amount(0.05, ARRAY[1, 2, 7]) = ARRAY[0.01, 0.01, 0.03]::numeric[],
                      '5 groszy w proporcji 1:2:7 (0,5 + 1 + 3,5): 1 + 1 + 3, remis reszt wygrywa pierwsza pozycja');
SELECT pg_temp.expect(core.allocate_amount(10.00, ARRAY[0, 0]) IS NULL,
                      'pozycje o wartości 0: brak podziału, kwota zostaje nieprzypisana');
SELECT pg_temp.expect(bool_and((SELECT sum(x) FROM unnest(a) AS x) = total), '500 losowych podziałów sumuje się co do grosza')
FROM (SELECT total, core.allocate_amount(total, weights) AS a
      FROM (SELECT g, round((random() * 500)::numeric, 2) AS total,
                   array_agg(round((random() * 300 + 0.01)::numeric, 2)) AS weights
            FROM generate_series(1, 500) AS g, generate_series(1, 1 + (g % 6)) AS k
            GROUP BY g) AS r) AS t;
SELECT pg_temp.expect(sum(l.commission_pln) + max(o.unassigned_commission_pln) = max(o.source_commission_pln),
                      'MP-000777 w core: prowizja pozycji + nieprzypisana = 10,00 zł ze źródła')
FROM core.sales_order AS o JOIN core.sales_order_line AS l USING (order_id)
WHERE o.order_number = 'MP-000777';

\echo 'Test e7_03 zakończony: wszystkie sprawdzenia OK'
ROLLBACK;
