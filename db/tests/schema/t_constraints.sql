\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
 IF EXISTS (
   SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname IN ('staging','core','mart') AND c.relkind='r'
   AND NOT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conrelid=c.oid AND k.contype='p')
 ) THEN RAISE EXCEPTION 'Missing primary key'; END IF;
 IF EXISTS (
   SELECT 1 FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
   JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname IN ('staging','core','mart') AND NOT k.convalidated
 ) THEN RAISE EXCEPTION 'Unvalidated constraint'; END IF;
 IF EXISTS (
   SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid
   JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname IN ('staging','core','mart') AND NOT i.indisvalid
 ) THEN RAISE EXCEPTION 'Invalid index'; END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid='mart.fact_product_funnel_daily'::regclass
                AND attname='purchased_lines' AND NOT attisdropped)
 OR EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid='mart.fact_product_funnel_daily'::regclass
                AND attname='units_ordered' AND NOT attisdropped)
 THEN RAISE EXCEPTION 'FR-18 funnel contract violated'; END IF;
END $$;
ROLLBACK;
