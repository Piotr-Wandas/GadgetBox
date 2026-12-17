\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
 IF EXISTS (
   SELECT 1 FROM pg_namespace n CROSS JOIN LATERAL aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) a
   WHERE n.nspname IN ('staging','core','mart') AND a.grantee=0
 ) THEN RAISE EXCEPTION 'PUBLIC access to protected schema'; END IF;
 IF EXISTS (
   SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   CROSS JOIN LATERAL aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
   WHERE n.nspname IN ('staging','core','mart') AND c.relkind IN ('r','v','p') AND a.grantee=0
 ) THEN RAISE EXCEPTION 'PUBLIC access to protected table/view'; END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN
    ('gb_loader','gb_transform','gb_reader','gb_marketing','gb_category_manager')
    AND (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolcanlogin))
 THEN RAISE EXCEPTION 'Unexpected privileges on group roles'; END IF;
END $$;
ROLLBACK;
