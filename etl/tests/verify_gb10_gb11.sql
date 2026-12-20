-- GB-16: spójność danych GB-10 i GB-11 w staging (tylko odczyt, bez PII).
-- To nie są reguły importu: braki odpowiadają kodom B transformacji (GB-18).
-- Oczekiwane: zera albo wyłącznie przypadki kontrolne z control_case.
--   $env:PGOPTIONS = '-c role=gb_transform'
--   psql -X -w -P pager=off -f etl/tests/verify_gb10_gb11.sql

\echo '== S1. Paczki WMS bez zamówienia GB-10 w kanale (B-01/B-16)'
-- Złączenia równościowe (hash anti join): staging nie ma indeksów na kluczach biznesowych.
WITH orders AS (
    SELECT 'SHOP' AS channel_code, order_number FROM staging.shop_orders
    UNION
    SELECT 'MARKETPLACE', order_number FROM staging.marketplace_orders
)
SELECT
    s.channel_code,
    count(*) AS paczki,
    count(*) FILTER (WHERE o.order_number IS NULL) AS bez_zamowienia
FROM staging.erp_shipments AS s
LEFT JOIN orders AS o ON o.channel_code = s.channel_code AND o.order_number = s.order_number
GROUP BY s.channel_code
ORDER BY s.channel_code;

\echo '== S2. Pozycje paczek bez pozycji zamówienia tego samego zamówienia (B-16)'
WITH lines AS (
    SELECT 'SHOP' AS channel_code, order_number, line_no FROM staging.shop_order_lines
    UNION
    SELECT 'MARKETPLACE', order_number, line_no FROM staging.marketplace_order_lines
)
SELECT
    count(*) AS pozycje_paczek,
    count(*) FILTER (WHERE l.order_number IS NULL) AS bez_pozycji
FROM staging.erp_shipment_lines AS sl
INNER JOIN staging.erp_shipments AS s ON sl.shipment_id = s.shipment_id
LEFT JOIN lines AS l
    ON l.channel_code = s.channel_code AND l.order_number = s.order_number AND l.line_no = sl.line_no;

\echo '== S3. SKU w stanach, przyjęciach i numerach seryjnych spoza katalogu GB-10 (B-12)'
WITH used AS (
    SELECT DISTINCT 'erp_stock' AS tabela, sku_code FROM staging.erp_stock
    UNION ALL
    SELECT DISTINCT 'erp_goods_receipts', sku_code FROM staging.erp_goods_receipts
    UNION ALL
    SELECT DISTINCT 'erp_item_units', sku_code FROM staging.erp_item_units
),
catalog AS (SELECT DISTINCT sku_code FROM staging.erp_skus)
SELECT
    u.tabela,
    count(*) AS sku,
    count(*) FILTER (WHERE k.sku_code IS NULL) AS spoza_katalogu
FROM used AS u
LEFT JOIN catalog AS k ON k.sku_code = u.sku_code
GROUP BY u.tabela
ORDER BY u.tabela;

\echo '== S4. Zakupy WWW bez zamówienia sklepu i oferty zdarzeń spoza sklepu (atrybucja, RZ-01)'
WITH purchases AS (
    SELECT e.order_number FROM staging.web_events AS e WHERE e.event_type = 'purchase'
),
offers AS (
    SELECT DISTINCT e.offer_code FROM staging.web_events AS e WHERE e.offer_code IS NOT NULL
)
SELECT
    (SELECT count(*) FROM purchases) AS zakupy,
    (
        SELECT count(*) FROM purchases AS p
        WHERE NOT EXISTS (SELECT 1 FROM staging.shop_orders AS o WHERE o.order_number = p.order_number)
    ) AS zakupy_bez_zamowienia,
    (SELECT count(*) FROM offers) AS oferty,
    (
        SELECT count(*) FROM offers AS f
        WHERE NOT EXISTS (SELECT 1 FROM staging.shop_offers AS s WHERE s.offer_code = f.offer_code)
    ) AS oferty_spoza_sklepu;

\echo '== S5. Odpowiedzi przewoźnika bez paczki WMS (B-15) i kampanie sesji spoza słownika (RZ-03)'
SELECT
    (SELECT count(*) FROM staging.carrier_shipment_status) AS odpowiedzi,
    (
        SELECT count(*) FROM staging.carrier_shipment_status AS c
        WHERE NOT EXISTS (SELECT 1 FROM staging.erp_shipments AS s WHERE s.shipment_id = c.shipment_id)
    ) AS bez_paczki,
    (
        SELECT count(DISTINCT w.utm_campaign) FROM staging.web_sessions AS w
        WHERE w.utm_campaign IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM staging.ads_campaigns AS a WHERE a.campaign_code = w.utm_campaign)
    ) AS kampanie_spoza_slownika;

\echo '== S6. Zdarzenia i koszyki bez sesji (B-13), koszty kampanii spoza słownika (B-14)'
SELECT
    (
        SELECT count(*) FROM staging.web_events AS e
        WHERE NOT EXISTS (SELECT 1 FROM staging.web_sessions AS s WHERE s.session_id = e.session_id)
    ) AS zdarzenia_bez_sesji,
    (
        SELECT count(*) FROM staging.web_carts AS c
        WHERE NOT EXISTS (SELECT 1 FROM staging.web_sessions AS s WHERE s.session_id = c.session_id)
    ) AS koszyki_bez_sesji,
    (
        SELECT count(*) FROM staging.ads_campaign_costs AS c
        WHERE NOT EXISTS (SELECT 1 FROM staging.ads_campaigns AS a WHERE a.campaign_code = c.campaign_code)
    ) AS koszty_bez_kampanii;
