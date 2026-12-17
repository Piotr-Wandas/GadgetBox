\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
 IF (SELECT net_plan_pln FROM mart.fact_sales_plan
     WHERE month_date_key=20261001 AND channel_key=101 AND plan_version='budzet-2026')
    IS DISTINCT FROM 150000.00 THEN RAISE EXCEPTION 'Demo sales plan changed'; END IF;
 IF (SELECT sum(line_net_pln) FROM mart.fact_sales_line
     WHERE sale_date_key BETWEEN 20261001 AND 20261031 AND channel_key=101)
    IS DISTINCT FROM 180.00 THEN RAISE EXCEPTION 'Demo monthly channel sales changed'; END IF;
 IF (SELECT qty_available FROM mart.fact_stock_daily
     WHERE date_key=20261015 AND warehouse_key=901 AND product_key=1102)
    IS DISTINCT FROM 8 THEN RAISE EXCEPTION 'Demo available stock changed'; END IF;
 IF (SELECT stock_value_pln FROM mart.fact_stock_daily
     WHERE date_key=20261015 AND warehouse_key=901 AND product_key=1102)
    IS DISTINCT FROM 320.00 THEN RAISE EXCEPTION 'Demo inventory value changed'; END IF;
END $$;
ROLLBACK;
