-- T-INT05-01 na nowym modelu: wskaźnik zwrotów dla sprzedaży z października 2026 (dane syntetyczne, SKL-000123).
-- Zwrot liczymy, gdy odstąpienie zgłoszono w ciągu 45 dni od dnia sprzedaży, czyli pierwszej płatności (ADR-003, FR-26).
-- Reklamacje liczymy w oknie 90 dni. Raport czyta tylko mart.
\set ON_ERROR_STOP on
BEGIN;

CREATE TEMP VIEW demo_int05 AS
WITH sales AS (
    SELECT order_line_id, sale_date_key, quantity, line_net_pln
    FROM mart.fact_sales_line
    WHERE sale_date_key BETWEEN 20261001 AND 20261031
), rma AS (
    SELECT r.order_line_id, r.case_type, r.counted_quantity, r.original_net_value_pln, r.quantity, r.days_since_sale
    FROM mart.fact_rma_line AS r
    JOIN sales AS s USING (order_line_id)
    WHERE (r.case_type = 'withdrawal' AND r.days_since_sale <= 45)
       OR (r.case_type = 'complaint' AND r.days_since_sale <= 90)
)
SELECT (SELECT sum(sales.quantity) FROM sales) AS sold_units,
       (SELECT sum(sales.line_net_pln) FROM sales) AS sold_value_pln,
       coalesce(sum(counted_quantity) FILTER (WHERE case_type = 'withdrawal'), 0) AS returned_units,
       coalesce(sum(original_net_value_pln * counted_quantity / quantity) FILTER (WHERE case_type = 'withdrawal'), 0)
           AS returned_value_pln,
       coalesce(sum(counted_quantity) FILTER (WHERE case_type = 'complaint'), 0) AS complained_units
FROM rma;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM demo_int05
        WHERE sold_units = 3 AND sold_value_pln = 180.00
          AND returned_units = 1 AND returned_value_pln = 90.00 AND complained_units = 0
          AND round(100.0 * returned_value_pln / sold_value_pln, 2) = 50.00
          AND round(100.0 * returned_units / sold_units, 2) = 33.33
    ) THEN
        RAISE EXCEPTION 'T-INT05-01: wynik demonstracji różni się od oczekiwanego';
    END IF;
END $$;

SELECT sold_units AS sprzedane_szt, sold_value_pln AS sprzedaz_pln, returned_units AS zwrocone_szt,
       returned_value_pln AS zwroty_pln, round(100.0 * returned_value_pln / sold_value_pln, 2) AS wskaznik_zwrotow_proc,
       complained_units AS reklamowane_szt
FROM demo_int05;

\echo 'T-INT05-01 OK: wskaźnik zwrotów 90 / 180 = 50%'
ROLLBACK;
