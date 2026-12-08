-- Sprawdzamy przypadek T-INT05-01 na syntetycznych rekordach.
-- Okna 45/90 dni oraz data złożenia zamówienia są konfiguracją tego przykładu.
BEGIN;

CREATE TEMP VIEW demo_int05 AS
WITH sales AS (
    SELECT order_line_id, sale_date, quantity, line_net_pln
    FROM mart.v_sales_line
    WHERE channel_code = 'SHOP' AND order_number = 'GB-DEMO-001' AND sku = 'GB-DEMO-SKU'
), cases AS (
    SELECT sales.order_line_id,
           count(DISTINCT rma.case_id) AS case_count,
           count(DISTINCT rma.unit_ref) FILTER (WHERE rma.case_type = 'withdrawal') AS returned_units,
           count(DISTINCT rma.unit_ref) FILTER (WHERE rma.case_type = 'complaint') AS complained_units,
           count(DISTINCT rma.unit_ref) FILTER (WHERE rma.case_type = 'complaint' AND rma.outcome = 'accepted') AS approved_units,
           CASE WHEN count(*) FILTER (WHERE rma.case_id IS NOT NULL AND rma.unit_ref IS NULL) = 0
                THEN count(DISTINCT rma.unit_ref) END AS combined_units
    FROM sales
    LEFT JOIN mart.v_rma_line AS rma ON rma.order_line_id = sales.order_line_id AND (
        (rma.case_type = 'withdrawal' AND rma.outcome = 'accepted'
            AND rma.received_on BETWEEN sales.sale_date AND sales.sale_date + 45)
        OR (rma.case_type = 'complaint'
            AND rma.opened_on BETWEEN sales.sale_date AND sales.sale_date + 90)
    )
    GROUP BY sales.order_line_id
)
SELECT sales.sale_date, sales.quantity AS sold_units, sales.line_net_pln AS sold_value_pln,
       cases.case_count, cases.returned_units, cases.complained_units, cases.approved_units,
       cases.combined_units,
       round(sales.line_net_pln * cases.returned_units / sales.quantity, 2) AS returned_value_pln,
       round(sales.line_net_pln * cases.complained_units / sales.quantity, 2) AS complained_value_pln,
       round(100.0 * cases.returned_units / sales.quantity, 2) AS returned_pct,
       round(100.0 * cases.complained_units / sales.quantity, 2) AS complained_pct,
       round(100.0 * cases.combined_units / sales.quantity, 2) AS combined_pct
FROM sales JOIN cases USING (order_line_id);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM demo_int05
        WHERE sale_date = DATE '2026-10-15' AND sold_units = 3 AND sold_value_pln = 300
          AND case_count = 2 AND returned_units = 1 AND complained_units = 1
          AND approved_units = 0 AND combined_units = 2
          AND returned_value_pln = 100 AND complained_value_pln = 100
          AND returned_pct = 33.33 AND complained_pct = 33.33 AND combined_pct = 66.67
    ) THEN
        RAISE EXCEPTION 'T-INT05-01: wynik demonstracji rozni sie od oczekiwanego';
    END IF;
END $$;

SELECT * FROM demo_int05;

ROLLBACK;
