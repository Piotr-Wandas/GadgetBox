\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout = '60s';
-- Synthetic query workload; not a production volume ETL benchmark.
CREATE TEMP TABLE benchmark_sales AS
SELECT g AS row_id, s.sale_date_key, s.channel_key, s.line_net_pln
FROM mart.fact_sales_line AS s CROSS JOIN generate_series(1, 25000) AS g;
ANALYZE benchmark_sales;
EXPLAIN (ANALYZE, BUFFERS) SELECT sale_date_key, channel_key, sum(line_net_pln)
FROM benchmark_sales GROUP BY sale_date_key, channel_key;
ROLLBACK;
