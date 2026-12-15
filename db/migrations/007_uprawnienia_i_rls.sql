-- Etap 6 projektu bazy (GB-13): uprawnienia ról według stref (ADR-002, ADR-006),
-- RLS kategorii dla category managera (R-13) i odczyt bez kosztu zakupu i marży dla marketingu (NFR-04).
-- Migracja jest idempotentna i nadaje uprawnienia także tabelom dodanym przez wcześniejsze migracje.
BEGIN;
SET LOCAL client_min_messages TO warning;

DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO gb_loader, gb_transform, gb_reader, gb_category_manager, gb_marketing',
                   current_database());
END $$;

-- staging: import zapisuje, transformacja czyta i dopisuje do rejestru. Raport nie ma dostępu (ADR-006).
GRANT USAGE ON SCHEMA staging TO gb_loader, gb_transform;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA staging TO gb_loader;
GRANT UPDATE (finished_at, status) ON staging.load_run TO gb_loader, gb_transform;
GRANT SELECT ON ALL TABLES IN SCHEMA staging TO gb_transform;
GRANT INSERT ON staging.load_run, staging.load_count, staging.reject_log TO gb_transform;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA staging TO gb_loader, gb_transform;
ALTER DEFAULT PRIVILEGES IN SCHEMA staging GRANT SELECT, INSERT ON TABLES TO gb_loader;
ALTER DEFAULT PRIVILEGES IN SCHEMA staging GRANT SELECT ON TABLES TO gb_transform;

-- core: tylko transformacja.
GRANT USAGE ON SCHEMA core TO gb_transform;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA core TO gb_transform;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA core TO gb_transform;
GRANT EXECUTE ON FUNCTION core.easter_sunday(integer) TO gb_transform;
ALTER DEFAULT PRIVILEGES IN SCHEMA core GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO gb_transform;

-- mart: transformacja zapisuje, raport czyta.
GRANT USAGE ON SCHEMA mart TO gb_transform, gb_reader, gb_marketing;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA mart TO gb_transform;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA mart TO gb_transform;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO gb_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA mart GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO gb_transform;
ALTER DEFAULT PRIVILEGES IN SCHEMA mart GRANT SELECT ON TABLES TO gb_reader;

-- Marketing: wszystkie kolumny mart poza kosztem zakupu i składnikami marży netto (NFR-04).
-- Uprawnienia na poziomie kolumn, więc zapytanie o koszt kończy się błędem uprawnień, a nie pustą wartością.
-- security_user_category też: polityki RLS na faktach czytają ją w imieniu pytającego.
DO $$
DECLARE
    r record;
    cols text;
BEGIN
    FOR r IN
        SELECT c.oid, c.relname
        FROM pg_class AS c
        JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname = 'mart' AND c.relkind IN ('r', 'v')
    LOOP
        SELECT string_agg(quote_ident(a.attname), ', ' ORDER BY a.attnum) INTO cols
        FROM pg_attribute AS a
        WHERE a.attrelid = r.oid AND a.attnum > 0 AND NOT a.attisdropped
          AND a.attname NOT IN ('unit_cost_pln', 'cogs_pln', 'cogs_reversal_pln', 'stock_value_pln',
                                'commission_pln', 'shipment_cost_pln', 'source_commission_pln',
                                'unassigned_commission_pln');
        EXECUTE format('REVOKE ALL ON mart.%I FROM gb_marketing', r.relname);
        EXECUTE format('GRANT SELECT (%s) ON mart.%I TO gb_marketing', cols, r.relname);
    END LOOP;
END $$;

-- RLS kategorii (R-13). Polityki działają dla każdego, kto nie jest właścicielem tabeli.
-- Osoba z rolą gb_category_manager widzi tylko produkty z kategorii przypisanych jej w security_user_category;
-- pozostali czytelnicy widzą wszystko. Transformacja zapisuje bez ograniczeń.

ALTER TABLE mart.security_user_category ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS odczyt_wlasnych ON mart.security_user_category;
CREATE POLICY odczyt_wlasnych ON mart.security_user_category FOR SELECT
    USING (report_user = current_user OR NOT pg_has_role(current_user, 'gb_category_manager', 'MEMBER'));
DROP POLICY IF EXISTS transformacja ON mart.security_user_category;
CREATE POLICY transformacja ON mart.security_user_category FOR ALL TO gb_transform USING (TRUE) WITH CHECK (TRUE);

ALTER TABLE mart.dim_product ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS kategorie_uzytkownika ON mart.dim_product;
CREATE POLICY kategorie_uzytkownika ON mart.dim_product FOR SELECT
    USING (NOT pg_has_role(current_user, 'gb_category_manager', 'MEMBER')
           OR EXISTS (SELECT 1 FROM mart.security_user_category AS s
                      WHERE s.category_id = dim_product.category_id AND s.report_user = current_user));
DROP POLICY IF EXISTS transformacja ON mart.dim_product;
CREATE POLICY transformacja ON mart.dim_product FOR ALL TO gb_transform USING (TRUE) WITH CHECK (TRUE);

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['fact_sales_line', 'fact_sales_correction', 'fact_stock_daily', 'fact_goods_receipt',
                             'fact_product_funnel_daily', 'fact_rma_line']
    LOOP
        EXECUTE format('ALTER TABLE mart.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('DROP POLICY IF EXISTS kategorie_uzytkownika ON mart.%I', t);
        -- dim_product ma własną politykę, więc złączenie z nią zostawia tylko produkty z kategorii użytkownika
        EXECUTE format($p$
            CREATE POLICY kategorie_uzytkownika ON mart.%1$I FOR SELECT
            USING (NOT pg_has_role(current_user, 'gb_category_manager', 'MEMBER')
                   OR EXISTS (SELECT 1 FROM mart.dim_product AS p WHERE p.product_key = %1$I.product_key))
        $p$, t);
        EXECUTE format('DROP POLICY IF EXISTS transformacja ON mart.%I', t);
        EXECUTE format('CREATE POLICY transformacja ON mart.%I FOR ALL TO gb_transform USING (true) WITH CHECK (true)', t);
    END LOOP;
END $$;

COMMIT;
