-- Dane demonstracyjne etapu 7. DANE SYNTETYCZNE: wszystkie kody, kwoty i skróty klientów są zmyślone.
-- Przykład z etapu 4 i 5: zamówienie SKL-000123 przechodzi przez core i mart. Do tego:
--   SKL-000124  złożone bez zgody na pomiary i anulowane przed płatnością (FR-12, FR-14),
--   MP-000777   marketplace z prowizją tylko na zamówieniu, podzieloną na pozycje (FR-29), klient już w B2B,
--               zdublowane w pliku źródłowym, więc ma wiersz w uzgodnieniu dla finansów (FR-30, TC-FR-30-01),
--   15.10.2026  plik stanów W1 bez wiersza SKU B i brak pliku W2 (FR-19).
-- Plik nie ma własnej transakcji: skrypt Start wykonuje go w jednej transakcji (psql -1),
-- a test t_powtorny_import dołącza go drugi raz, żeby sprawdzić, że nic się nie zdubluje.
-- Każde polecenie jest idempotentne: ON CONFLICT DO NOTHING albo NOT EXISTS na kluczu naturalnym.

SET client_min_messages TO warning;

-- Rejestr ładowania (staging): dostawa oznaczona jako syntetyczna --------------------------------------

WITH new_run AS (
    INSERT INTO staging.load_run (source_system, status, finished_at)
    SELECT 'demo', 'succeeded', now()
    WHERE NOT EXISTS (SELECT 1 FROM staging.delivery
                      WHERE manifest_hash = encode(sha256(convert_to('demo|manifest|2026-11-05', 'UTF8')), 'hex'))
    RETURNING run_id
)
INSERT INTO staging.delivery (run_id, generator, generator_version, seed, data_date, manifest_hash, is_synthetic)
SELECT run_id, 'GB-10', 'demo-etap7', 123, date '2026-11-05',
       encode(sha256(convert_to('demo|manifest|2026-11-05', 'UTF8')), 'hex'), TRUE
FROM new_run;

SELECT run_id AS demo_run, delivery_id AS demo_delivery
FROM staging.delivery
WHERE manifest_hash = encode(sha256(convert_to('demo|manifest|2026-11-05', 'UTF8')), 'hex') \gset

INSERT INTO staging.load_file (run_id, delivery_id, source_system, file_name, file_hash, scope_code, data_date, row_count)
VALUES (:demo_run, :demo_delivery, 'marketplace', 'marketplace/orders.csv',
        encode(sha256(convert_to('demo|marketplace/orders.csv', 'UTF8')), 'hex'), '', date '2026-11-05', 2),
       (:demo_run, :demo_delivery, 'erp', 'erp/stock_W1.csv',
        encode(sha256(convert_to('demo|erp/stock_W1.csv', 'UTF8')), 'hex'), 'W1', date '2026-10-15', 1)
ON CONFLICT (source_system, file_hash) DO NOTHING;

SELECT load_file_id AS mp_orders_file
FROM staging.load_file
WHERE source_system = 'marketplace' AND file_hash = encode(sha256(convert_to('demo|marketplace/orders.csv', 'UTF8')), 'hex') \gset
SELECT load_file_id AS stock_w1_file
FROM staging.load_file
WHERE source_system = 'erp' AND file_hash = encode(sha256(convert_to('demo|erp/stock_W1.csv', 'UTF8')), 'hex') \gset

INSERT INTO staging.reject_log (run_id, load_file_id, step, source_system, table_name, record_key, kind, reason_code, reason_text)
SELECT :demo_run, v.load_file_id, 'transform', v.source_system, v.table_name, v.record_key, v.kind, v.reason_code, v.reason_text
FROM (VALUES
    (:mp_orders_file, 'marketplace', 'marketplace_orders', 'MARKETPLACE|MP-000777', 'rozbieżność', 'RZ-08',
     'identyczny wiersz zamówienia powtórzony w pliku; do core trafił jeden'),
    (:stock_w1_file, 'erp', 'erp_stock', '2026-10-15|W1|SKU-B', 'odrzucenie', 'B-05',
     'w pliku stanów brakuje wiersza aktywnego SKU'),
    (NULL, 'erp', 'erp_goods_receipts', 'PZ-0801-C', 'rozbieżność', 'RZ-09',
     'koszt przyjęcia bez transportu i cła; koszt SKU-C jest niepełny')
) AS v(load_file_id, source_system, table_name, record_key, kind, reason_code, reason_text)
WHERE NOT EXISTS (SELECT 1 FROM staging.reject_log AS r
                  WHERE r.run_id = :demo_run AND r.record_key = v.record_key AND r.reason_code = v.reason_code);

-- Core A: produkt i asortyment ----------------------------------------------------------------------

SELECT channel_id AS shop_id FROM core.channel WHERE channel_code = 'SHOP' \gset
SELECT channel_id AS mp_id FROM core.channel WHERE channel_code = 'MARKETPLACE' \gset

INSERT INTO core.category (category_id, category_code, category_name, parent_category_id, slow_moving_days)
VALUES (20, 'AUDIO', 'Audio', NULL, 90),
       (21, 'SLUCHAWKI', 'Słuchawki', 20, 90),
       (22, 'GLOSNIKI', 'Głośniki', 20, 90),
       (30, 'AKCESORIA', 'Akcesoria', NULL, 180)
ON CONFLICT DO NOTHING;

INSERT INTO core.brand (brand_id, brand_code, brand_name) VALUES (10, 'DEMO', 'Marka demo') ON CONFLICT DO NOTHING;

INSERT INTO core.product (product_id, product_code, product_name, category_id, brand_id)
VALUES (101, 'P-A', 'Słuchawki demo A', 21, 10),
       (102, 'P-B', 'Głośnik demo B', 22, 10),
       (103, 'P-C', 'Kabel demo C', 30, 10)
ON CONFLICT DO NOTHING;

INSERT INTO core.sku (sku_id, sku_code, product_id, variant_name)
VALUES (201, 'SKU-A', 101, 'Słuchawki demo A, czarne'),
       (202, 'SKU-B', 102, 'Głośnik demo B, szary'),
       (203, 'SKU-C', 103, 'Kabel demo C, 1 m')
ON CONFLICT DO NOTHING;

INSERT INTO core.sku_alias (source_system, alias_type, alias_code, sku_id)
VALUES ('shop', 'offer', 'OF-A', 201), ('shop', 'offer', 'OF-B', 202),
       ('marketplace', 'offer', 'MP-A', 201), ('marketplace', 'offer', 'MP-C', 203)
ON CONFLICT DO NOTHING;

-- Koszt A zmienia się 15.10 po nowej dostawie (10 szt. po 30 zł i 10 szt. po 34 zł dają 32 zł).
-- Koszt C pochodzi z przyjęcia bez transportu i cła, więc jest niepełny (FR-04, RZ-09).
INSERT INTO core.sku_cost_version (sku_cost_version_id, sku_id, valid_from, valid_to, is_current, unit_cost_pln, is_complete)
VALUES (101, 201, date '2026-09-01', date '2026-10-14', FALSE, 30.00, TRUE),
       (102, 201, date '2026-10-15', NULL, TRUE, 32.00, TRUE),
       (103, 202, date '2026-08-01', NULL, TRUE, 60.00, TRUE),
       (104, 203, date '2026-08-01', NULL, TRUE, 8.00, FALSE)
ON CONFLICT DO NOTHING;

INSERT INTO core.sku_price_version (sku_price_version_id, sku_id, channel_id, valid_from, valid_to, is_current, list_price_net_pln)
VALUES (301, 201, :shop_id, date '2026-09-01', NULL, TRUE, 50.00),
       (302, 202, :shop_id, date '2026-08-01', NULL, TRUE, 100.00),
       (303, 201, :mp_id, date '2026-11-01', NULL, TRUE, 80.00),
       (304, 203, :mp_id, date '2026-08-01', NULL, TRUE, 20.00)
ON CONFLICT DO NOTHING;

-- Core C: klient, ruch na stronie i kampania --------------------------------------------------------

INSERT INTO core.customer (customer_id, customer_hash, city, postal_code, first_paid_at)
VALUES (501, encode(sha256(convert_to('demo|klient|501', 'UTF8')), 'hex'), 'Kraków', '30-001', '2026-10-15 00:20+02')
ON CONFLICT DO NOTHING;

-- Klient 501 był B2C do 31.10.2026, od 1.11 jest B2B (ADR-004).
INSERT INTO core.customer_segment_version (customer_segment_version_id, customer_id, valid_from, valid_to, is_current, segment)
VALUES (601, 501, date '2026-01-01', date '2026-10-31', FALSE, 'B2C'),
       (602, 501, date '2026-11-01', NULL, TRUE, 'B2B')
ON CONFLICT DO NOTHING;

INSERT INTO core.customer_channel_account (account_id, channel_id, account_hash, customer_id)
VALUES (701, :shop_id, encode(sha256(convert_to('demo|SHOP|K-501', 'UTF8')), 'hex'), 501),
       (702, :mp_id, encode(sha256(convert_to('demo|MARKETPLACE|kupujacy-501', 'UTF8')), 'hex'), 501)
ON CONFLICT DO NOTHING;

INSERT INTO core.campaign (campaign_id, campaign_code, platform, campaign_name, source, medium)
VALUES (801, 'JESIEN-26', 'google_ads', 'Jesień 2026', 'search', 'cpc')
ON CONFLICT DO NOTHING;

INSERT INTO core.campaign_cost (campaign_id, cost_date, cost_net_pln, run_id)
SELECT 801, d::date, 50.00, :demo_run
FROM generate_series(date '2026-10-13', date '2026-10-15', interval '1 day') AS d
ON CONFLICT DO NOTHING;

INSERT INTO core.web_session (session_id, source_session_id, started_at, device, traffic_source, medium, campaign_id, has_consent)
VALUES (7001, '7001', '2026-10-14 23:30+02', 'desktop', 'search', 'cpc', 801, TRUE),
       (7002, '7002', '2026-10-20 17:50+02', 'mobile', NULL, NULL, NULL, FALSE)
ON CONFLICT DO NOTHING;

INSERT INTO core.web_event (source_event_id, session_id, event_type, event_at, sku_id, has_consent)
VALUES ('E-7001-1', 7001, 'session_start', '2026-10-14 23:30+02', NULL, TRUE),
       ('E-7001-2', 7001, 'product_view', '2026-10-14 23:35+02', 201, TRUE),
       ('E-7001-3', 7001, 'add_to_cart', '2026-10-14 23:40+02', 201, TRUE),
       ('E-7001-4', 7001, 'checkout', '2026-10-14 23:45+02', NULL, TRUE),
       ('E-9001', 7001, 'purchase', '2026-10-14 23:50:05+02', NULL, TRUE),
       -- sesja bez zgody: generator wysyła tylko session_start bez UTM (NFR-05)
       ('E-7002-1', 7002, 'session_start', '2026-10-20 17:50+02', NULL, FALSE)
ON CONFLICT (source_event_id) DO NOTHING;

-- Core B: sprzedaż ----------------------------------------------------------------------------------

INSERT INTO core.sales_order (order_id, channel_id, order_number, order_type, is_guest, customer_id, session_id,
                              ordered_at, paid_at, current_status, basket_discount_pln, shipping_fee_pln,
                              source_commission_pln, unassigned_commission_pln, run_id)
VALUES (9001, :shop_id, 'SKL-000123', 'sale', FALSE, 501, 7001,
        '2026-10-14 23:50+02', '2026-10-15 00:20+02', 'delivered', 20.00, 0.00, NULL, 0.00, :demo_run),
       (9002, :shop_id, 'SKL-000124', 'sale', TRUE, NULL, 7002,
        '2026-10-20 18:00+02', NULL, 'cancelled', 0.00, 0.00, NULL, 0.00, :demo_run),
       (9003, :mp_id, 'MP-000777', 'sale', FALSE, 501, NULL,
        '2026-11-05 10:00+01', '2026-11-05 10:05+01', 'paid', 0.00, 0.00, 10.00, 0.00, :demo_run)
ON CONFLICT DO NOTHING;

-- Płatności są brutto, z VAT 23% (kontrakt, etap 5).
INSERT INTO core.sales_payment (order_id, source_payment_id, confirmed_at, amount_pln, run_id)
VALUES (9001, 'PAY-9001', '2026-10-15 00:20+02', 221.40, :demo_run),
       (9003, 'MP-PAY-777', '2026-11-05 10:05+01', 123.00, :demo_run)
ON CONFLICT DO NOTHING;

INSERT INTO core.sales_order_status (order_id, status_code, changed_at, run_id)
VALUES (9001, 'placed', '2026-10-14 23:50+02', :demo_run),
       (9001, 'paid', '2026-10-15 00:20+02', :demo_run),
       (9001, 'shipped', '2026-10-15 13:10+02', :demo_run),
       (9001, 'delivered', '2026-10-17 11:00+02', :demo_run),
       (9002, 'placed', '2026-10-20 18:00+02', :demo_run),
       (9002, 'cancelled', '2026-10-20 18:30+02', :demo_run),
       (9003, 'placed', '2026-11-05 10:00+01', :demo_run),
       (9003, 'paid', '2026-11-05 10:05+01', :demo_run)
ON CONFLICT DO NOTHING;

-- Pozycje liczymy tak jak transformacja: rabat koszykowy i prowizja zamówienia dzielone co do grosza
-- (core.allocate_amount), koszt z wersji ważnej w dniu złożenia w czasie warszawskim (core.sku_cost_on).
WITH src (order_line_id, order_id, line_no, sku_id, source_sku_code, quantity, unit_price_net_pln, line_commission_pln) AS (
    VALUES (90011, 9001, 1, 201, 'OF-A', 2, 50.00, 0.00),
           (90012, 9001, 2, 202, 'OF-B', 1, 100.00, 0.00),
           (90021, 9002, 1, 202, 'OF-B', 1, 100.00, 0.00),
           (90031, 9003, 1, 201, 'MP-A', 1, 80.00, NULL),   -- marketplace podał prowizję tylko na zamówieniu
           (90032, 9003, 2, 203, 'MP-C', 1, 20.00, NULL)
), alloc AS (
    SELECT o.order_id,
           core.allocate_amount(o.basket_discount_pln, array_agg(s.quantity * s.unit_price_net_pln ORDER BY s.line_no)) AS basket,
           core.allocate_amount(o.source_commission_pln, array_agg(s.quantity * s.unit_price_net_pln ORDER BY s.line_no)) AS commission
    FROM src AS s
    JOIN core.sales_order AS o USING (order_id)
    GROUP BY o.order_id, o.basket_discount_pln, o.source_commission_pln
)
INSERT INTO core.sales_order_line (order_line_id, order_id, line_no, sku_id, source_sku_code, quantity, unit_price_net_pln,
                                   product_discount_pln, basket_discount_alloc_pln, line_net_pln, unit_cost_pln,
                                   cost_status, commission_pln, run_id)
SELECT s.order_line_id, s.order_id, s.line_no, s.sku_id, s.source_sku_code, s.quantity, s.unit_price_net_pln,
       0.00, a.basket[s.line_no], s.quantity * s.unit_price_net_pln - a.basket[s.line_no],
       c.unit_cost_pln, coalesce(c.cost_status, 'brak'),
       coalesce(s.line_commission_pln, a.commission[s.line_no]), :demo_run
FROM src AS s
JOIN alloc AS a USING (order_id)
JOIN core.sales_order AS o USING (order_id)
LEFT JOIN LATERAL core.sku_cost_on(s.sku_id, core.warsaw_date(o.ordered_at)) AS c ON TRUE
ON CONFLICT DO NOTHING;

INSERT INTO core.cart (cart_id, source_cart_id, session_id, order_id, created_at, item_count)
VALUES (7101, 'C-7001', 7001, 9001, '2026-10-14 23:40+02', 3)
ON CONFLICT DO NOTHING;

INSERT INTO core.sales_plan (plan_month, channel_id, plan_version, net_plan_pln)
VALUES (date '2026-10-01', :shop_id, 'budzet-2026', 150000.00),
       (date '2026-10-01', NULL, 'budzet-2026', 200000.00)
ON CONFLICT DO NOTHING;

-- Core D: magazyn i logistyka -----------------------------------------------------------------------

INSERT INTO core.warehouse (warehouse_id, warehouse_code, warehouse_name)
VALUES (901, 'W1', 'Magazyn demo W1'), (902, 'W2', 'Magazyn demo W2')
ON CONFLICT DO NOTHING;

INSERT INTO core.goods_receipt (receipt_id, source_receipt_id, warehouse_id, sku_id, received_on, quantity, unit_cost_pln, is_cost_complete)
VALUES (1601, 'PZ-0801-B', 901, 202, date '2026-08-01', 5, 60.00, TRUE),
       (1602, 'PZ-0801-C', 901, 203, date '2026-08-01', 50, 8.00, FALSE),
       (1603, 'PZ-0901-A', 901, 201, date '2026-09-01', 10, 30.00, TRUE),
       (1604, 'PZ-1015-A', 901, 201, date '2026-10-15', 10, 34.00, TRUE)
ON CONFLICT DO NOTHING;

-- 15.10: W1 przysłał plik z jednym wierszem (bez SKU B), W2 nie przysłał pliku (FR-19).
INSERT INTO core.stock_file (stock_file_id, warehouse_id, snapshot_date, load_file_id, row_count)
VALUES (1501, 901, date '2026-10-15', :stock_w1_file, 1)
ON CONFLICT DO NOTHING;
INSERT INTO core.stock_snapshot (stock_file_id, sku_id, qty_physical, qty_reserved, qty_available, qty_damaged)
VALUES (1501, 201, 10, 2, 8, 0)
ON CONFLICT DO NOTHING;

INSERT INTO core.carrier (carrier_id, carrier_code, carrier_name)
VALUES (1701, 'KURIER-1', 'Kurier demo 1'), (1702, 'KURIER-2', 'Kurier demo 2')
ON CONFLICT DO NOTHING;

-- P2 wyszła dzień później z W2, bo w W1 zabrakło SKU B.
INSERT INTO core.shipment (shipment_id, source_shipment_id, order_id, warehouse_id, carrier_id, delivery_method, split_reason,
                           shipped_at, delivered_at, promised_delivery_on, region, shipment_cost_pln)
VALUES (1801, 'P1', 9001, 901, 1701, 'courier', NULL,
        '2026-10-15 13:10+02', '2026-10-16 12:00+02', date '2026-10-17', '12', 12.00),
       (1802, 'P2', 9001, 902, 1702, 'parcel_locker', 'stock_split',
        '2026-10-16 09:00+02', '2026-10-17 11:00+02', date '2026-10-17', '12', 10.00)
ON CONFLICT DO NOTHING;

INSERT INTO core.shipment_line (shipment_id, order_line_id, quantity)
VALUES (1801, 90011, 2), (1802, 90012, 1)
ON CONFLICT DO NOTHING;

-- Core E: zwrot SKU B ---------------------------------------------------------------------------------

INSERT INTO core.return_reason (reason_id, reason_code, reason_name, is_quality)
VALUES (1901, 'ZMIANA-ZDANIA', 'Zmiana zdania', FALSE)
ON CONFLICT DO NOTHING;

INSERT INTO core.rma_case (rma_case_id, channel_id, source_case_id, order_id, case_type, source_type_code, reported_at)
VALUES (3001, :shop_id, '3001', 9001, 'withdrawal', 'ODSTAPIENIE', '2026-10-20 10:00+02')
ON CONFLICT DO NOTHING;

INSERT INTO core.rma_line (rma_line_id, rma_case_id, line_no, order_line_id, quantity, resolution_code, fulfilment_method,
                           reported_reason_id, verified_reason_id, source_reason_code, reported_on, verified_on, decided_on,
                           returned_to_sale_on)
VALUES (30011, 3001, 1, 90012, 1, 'refund', 'bank_transfer', 1901, 1901, 'ZMIANA-ZDANIA',
        date '2026-10-20', date '2026-10-24', date '2026-10-24', date '2026-10-24')
ON CONFLICT DO NOTHING;

INSERT INTO core.rma_status (rma_case_id, status_code, changed_at)
VALUES (3001, 'reported', '2026-10-20 10:00+02'),
       (3001, 'received', '2026-10-22 12:00+02'),
       (3001, 'in_verification', '2026-10-23 09:00+02'),
       (3001, 'decided', '2026-10-24 10:00+02'),
       (3001, 'closed', '2026-10-24 15:00+02')
ON CONFLICT DO NOTHING;

-- Korekta ma dzień decyzji w sprawie (decided_on). Towar wrócił do zapasu, więc odwraca też koszt (FR-08).
INSERT INTO core.sales_correction (correction_id, order_line_id, rma_line_id, approved_on, quantity, net_amount_pln,
                                   cost_amount_pln, returned_to_stock)
VALUES (4001, 90012, 30011, date '2026-10-24', 1, -90.00, -60.00, TRUE)
ON CONFLICT DO NOTHING;

-- Core F: kompletność źródeł --------------------------------------------------------------------------

INSERT INTO core.source_completeness (source_system, channel_id, complete_through, updated_run_id)
VALUES ('shop', :shop_id, date '2026-10-31', :demo_run),
       ('marketplace', :mp_id, date '2026-11-05', :demo_run),
       ('erp', NULL, date '2026-10-15', :demo_run)
ON CONFLICT DO NOTHING;

-- Mart: wymiary ------------------------------------------------------------------------------------

INSERT INTO mart.dim_channel (channel_key, channel_code, channel_name)
VALUES (101, 'SHOP', 'Sklep internetowy'), (102, 'MARKETPLACE', 'Marketplace')
ON CONFLICT DO NOTHING;

INSERT INTO mart.dim_campaign (campaign_key, campaign_code, platform, campaign_name, source, medium)
VALUES (801, 'JESIEN-26', 'google_ads', 'Jesień 2026', 'search', 'cpc')
ON CONFLICT DO NOTHING;

INSERT INTO mart.dim_warehouse (warehouse_key, warehouse_code, warehouse_name)
VALUES (901, 'W1', 'Magazyn demo W1'), (902, 'W2', 'Magazyn demo W2')
ON CONFLICT DO NOTHING;

INSERT INTO mart.dim_carrier (carrier_key, carrier_code, carrier_name)
VALUES (1701, 'KURIER-1', 'Kurier demo 1'), (1702, 'KURIER-2', 'Kurier demo 2')
ON CONFLICT DO NOTHING;

INSERT INTO mart.dim_return_reason (reason_key, reason_code, reason_name, is_quality)
VALUES (1901, 'ZMIANA-ZDANIA', 'Zmiana zdania', FALSE)
ON CONFLICT DO NOTHING;

-- Produkt A ma dwie wersje kosztu, więc dwa wiersze SCD2 (ADR-004).
INSERT INTO mart.dim_product (product_key, sku_id, sku_code, sku_name, product_name, brand_name, category_id,
                              category_name, subcategory_name, is_bundle, is_seasonal, is_active, unit_cost_pln,
                              valid_from, valid_to, is_current)
VALUES (1101, 201, 'SKU-A', 'Słuchawki demo A, czarne', 'Słuchawki demo A', 'Marka demo', 21, 'Audio', 'Słuchawki',
        FALSE, FALSE, TRUE, 30.00, date '2026-09-01', date '2026-10-14', FALSE),
       (1102, 201, 'SKU-A', 'Słuchawki demo A, czarne', 'Słuchawki demo A', 'Marka demo', 21, 'Audio', 'Słuchawki',
        FALSE, FALSE, TRUE, 32.00, date '2026-10-15', NULL, TRUE),
       (1201, 202, 'SKU-B', 'Głośnik demo B, szary', 'Głośnik demo B', 'Marka demo', 22, 'Audio', 'Głośniki',
        FALSE, FALSE, TRUE, 60.00, date '2026-08-01', NULL, TRUE),
       (1301, 203, 'SKU-C', 'Kabel demo C, 1 m', 'Kabel demo C', 'Marka demo', 30, 'Akcesoria', NULL,
        FALSE, FALSE, TRUE, 8.00, date '2026-08-01', NULL, TRUE)
ON CONFLICT DO NOTHING;

INSERT INTO mart.dim_customer (customer_key, customer_id, segment, city, postal_code, valid_from, valid_to, is_current)
VALUES (5011, 501, 'B2C', 'Kraków', '30-001', date '2026-01-01', date '2026-10-31', FALSE),
       (5012, 501, 'B2B', 'Kraków', '30-001', date '2026-11-01', NULL, TRUE)
ON CONFLICT DO NOTHING;

-- Mart: fakty sprzedaży i zamówień ----------------------------------------------------------------------

-- SKL-000123: sprzedaż 15.10 (dzień płatności), koszt A z wersji 14.10 (30 zł, nie 32 zł), klient jeszcze B2C.
-- MP-000777: klient już B2B, koszt C niepełny, prowizja 10 zł podzielona na 8 i 2 zł.
INSERT INTO mart.fact_sales_line (order_line_id, order_id, order_number, sale_date_key, order_date_key, product_key,
                                  customer_key, channel_key, campaign_key, promotion_key, is_first_order, quantity,
                                  gross_value_pln, product_discount_pln, basket_discount_pln, line_net_pln,
                                  unit_cost_pln, cogs_pln, cost_status, commission_pln, shipment_cost_pln, run_id)
VALUES (90011, 9001, 'SKL-000123', 20261015, 20261014, 1101, 5011, 101, 801, -1, TRUE, 2,
        100.00, 0.00, 10.00, 90.00, 30.00, 60.00, 'pełny', 0.00, 12.00, :demo_run),
       (90012, 9001, 'SKL-000123', 20261015, 20261014, 1201, 5011, 101, 801, -1, TRUE, 1,
        100.00, 0.00, 10.00, 90.00, 60.00, 60.00, 'pełny', 0.00, 10.00, :demo_run),
       (90031, 9003, 'MP-000777', 20261105, 20261105, 1102, 5012, 102, -1, -1, FALSE, 1,
        80.00, 0.00, 0.00, 80.00, 32.00, 32.00, 'pełny', 8.00, NULL, :demo_run),
       (90032, 9003, 'MP-000777', 20261105, 20261105, 1301, 5012, 102, -1, -1, FALSE, 1,
        20.00, 0.00, 0.00, 20.00, 8.00, 8.00, 'niepełny', 2.00, NULL, :demo_run)
ON CONFLICT DO NOTHING;

-- SKL-000124: złożone w sesji bez zgody, więc nieprzypisane i bez sesji w fakcie; anulowane przed płatnością.
INSERT INTO mart.fact_order (order_id, order_number, order_type, order_date_key, sale_date_key, channel_key, customer_key,
                             campaign_key, session_id, is_paid, is_cancelled_before_payment, source_commission_pln,
                             unassigned_commission_pln, run_id)
VALUES (9001, 'SKL-000123', 'sale', 20261014, 20261015, 101, 5011, 801, 7001, TRUE, FALSE, NULL, 0.00, :demo_run),
       (9002, 'SKL-000124', 'sale', 20261020, -1, 101, -1, -1, NULL, FALSE, TRUE, NULL, 0.00, :demo_run),
       (9003, 'MP-000777', 'sale', 20261105, 20261105, 102, 5012, -1, NULL, TRUE, FALSE, 10.00, 0.00, :demo_run)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_sales_correction (correction_id, order_line_id, approval_date_key, sale_date_key, product_key,
                                        customer_key, channel_key, quantity, net_amount_pln, cogs_reversal_pln,
                                        returned_to_stock)
VALUES (4001, 90012, 20261024, 20261015, 1201, 5011, 101, 1, -90.00, -60.00, TRUE)
ON CONFLICT DO NOTHING;

-- Mart: logistyka, magazyn, ruch, plan i zwroty -------------------------------------------------------

-- Płatność 15.10 o 00:20 (granica to 14:00 włącznie): P1 wyszła tego samego dnia, P2 dzień później. Obie na czas (FR-21).
-- Dni robocze do doręczenia liczymy od dnia płatności: 16.10 (piątek) i 17.10 (sobota, niepracująca) dają po 1 dniu.
INSERT INTO mart.fact_shipment (shipment_id, order_id, channel_key, warehouse_key, carrier_key, order_date_key,
                                ship_date_key, delivery_date_key, promised_date_key, region, delivery_method,
                                shipped_by_cutoff, is_on_time, working_days_to_delivery, shipment_cost_pln, units)
VALUES (1801, 9001, 101, 901, 1701, 20261014, 20261015, 20261016, 20261017, '12', 'courier', TRUE, TRUE, 1, 12.00, 2),
       (1802, 9001, 101, 902, 1702, 20261014, 20261016, 20261017, 20261017, '12', 'parcel_locker', FALSE, TRUE, 1, 10.00, 1)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_stock_file (date_key, warehouse_key, file_status, row_count, missing_rows)
VALUES (20261015, 901, 'dostarczony', 1, 1),
       (20261015, 902, 'brak', NULL, NULL)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_stock_daily (date_key, warehouse_key, product_key, qty_physical, qty_reserved, qty_available,
                                   qty_damaged, unit_cost_pln, stock_value_pln, is_available)
VALUES (20261015, 901, 1102, 10, 2, 8, 0, 32.00, 320.00, TRUE)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_goods_receipt (receipt_id, date_key, warehouse_key, product_key, quantity, unit_cost_pln)
VALUES (1601, 20260801, 901, 1201, 5, 60.00),
       (1602, 20260801, 901, 1301, 50, 8.00),
       (1603, 20260901, 901, 1101, 10, 30.00),
       (1604, 20261015, 901, 1102, 10, 34.00)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_web_session (session_id, date_key, campaign_key, device, traffic_source, medium, has_consent,
                                   reached_product_view, reached_add_to_cart, reached_checkout, placed_order, event_count)
VALUES (7001, 20261014, 801, 'desktop', 'search', 'cpc', TRUE, TRUE, TRUE, TRUE, TRUE, 5),
       (7002, 20261020, -1, 'mobile', '(brak)', '(brak)', FALSE, FALSE, FALSE, FALSE, FALSE, 1)
ON CONFLICT DO NOTHING;

-- Kupione pozycje, a nie sztuki: 2 szt. SKU A to jedna pozycja (FR-18). SKU B kupiono bez wyświetlenia karty.
INSERT INTO mart.fact_product_funnel_daily (date_key, product_key, product_views, add_to_cart, purchased_lines)
VALUES (20261014, 1101, 1, 1, 1),
       (20261014, 1201, 0, 0, 1)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_cart (cart_id, created_date_key, item_count, is_converted, is_abandoned)
VALUES (7101, 20261014, 3, TRUE, FALSE)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_campaign_cost (date_key, campaign_key, cost_net_pln)
VALUES (20261013, 801, 50.00), (20261014, 801, 50.00), (20261015, 801, 50.00)
ON CONFLICT DO NOTHING;

INSERT INTO mart.fact_sales_plan (month_date_key, channel_key, plan_version, net_plan_pln)
VALUES (20261001, 101, 'budzet-2026', 150000.00),
       (20261001, 0, 'budzet-2026', 200000.00)
ON CONFLICT DO NOTHING;

-- Zgłoszenie 20.10, czyli 5 dni po sprzedaży; zwrot policzony w całości (1 z 1 szt.).
INSERT INTO mart.fact_rma_line (rma_line_id, rma_case_id, case_type, order_line_id, report_date_key, verify_date_key,
                                sale_date_key, product_key, customer_key, channel_key, reported_reason_key,
                                verified_reason_key, resolution_code, fulfilment_method, serial_number, quantity,
                                counted_quantity, original_net_value_pln, days_since_sale)
VALUES (30011, 3001, 'withdrawal', 90012, 20261020, 20261024, 20261015, 1201, 5011, 101, 1901, 1901,
        'refund', 'bank_transfer', NULL, 1, 1, 90.00, 5)
ON CONFLICT DO NOTHING;

-- Uzgodnienie dla finansów (FR-30): MP-000777 występuje w pliku dwa razy, raport liczy je raz.
INSERT INTO mart.fact_source_reconciliation (month_date_key, channel_key, record_type, source_record_id, source_amount_pln,
                                             reported_amount_pln, difference_pln, reason_code, reason_text, run_id,
                                             load_file_id, row_no)
SELECT 20261101, 102, 'zamówienie', 'MARKETPLACE|MP-000777', 200.00, 100.00, 100.00, 'RZ-08',
       'identyczny wiersz zamówienia powtórzony w pliku', :demo_run, :mp_orders_file, 2
WHERE NOT EXISTS (SELECT 1 FROM mart.fact_source_reconciliation
                  WHERE source_record_id = 'MARKETPLACE|MP-000777' AND reason_code = 'RZ-08');

-- Liczniki identity za danymi demo, żeby kolejne wstawienia z domyślnym kluczem nie trafiły na zajęty numer.
DO $$
DECLARE
    r record;
BEGIN
    FOR r IN
        SELECT c.table_schema, c.table_name, c.column_name,
               pg_get_serial_sequence(format('%I.%I', c.table_schema, c.table_name), c.column_name) AS seq
        FROM information_schema.columns AS c
        WHERE c.table_schema IN ('core', 'mart') AND c.is_identity = 'YES'
    LOOP
        EXECUTE format('SELECT setval(%L, greatest((SELECT coalesce(max(%I), 0) FROM %I.%I), 1))',
                       r.seq, r.column_name, r.table_schema, r.table_name);
    END LOOP;
END $$;
