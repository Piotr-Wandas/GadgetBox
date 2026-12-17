\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout = '10s';
EXPLAIN (ANALYZE, BUFFERS) SELECT sale_date_key, channel_key, sum(line_net_pln)
FROM mart.fact_sales_line GROUP BY sale_date_key, channel_key;
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM core.quality_check();
ROLLBACK;
