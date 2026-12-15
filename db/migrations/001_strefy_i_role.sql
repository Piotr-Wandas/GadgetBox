-- Etap 6 projektu bazy (GB-13): strefy i role.
-- Strefy według ADR-002, role według ADR-002 i ADR-006, RLS według R-13.
-- Role są grupami bez logowania. Konta osób i kont testowych dostają członkostwo w tych grupach.
-- Migracja jest idempotentna: można ją uruchomić wiele razy.
BEGIN;
SET LOCAL client_min_messages TO warning;

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS mart;

COMMENT ON SCHEMA staging IS 'Strefa staging: kopia plików źródłowych 1:1 z run_id; jedyne miejsce z danymi osobowymi (ADR-002, ADR-006)';
COMMENT ON SCHEMA core IS 'Strefa core: dane oczyszczone i powiązane, klucze zastępcze, SCD2, bez danych osobowych (ADR-002)';
COMMENT ON SCHEMA mart IS 'Strefa mart: fakty i wymiary dla raportu BI (ADR-002)';

-- Okresy wersji SCD2 nie mogą na siebie nachodzić (ADR-004): ograniczenie EXCLUDE potrzebuje btree_gist.
CREATE EXTENSION IF NOT EXISTS btree_gist;

DO $$
DECLARE
    r record;
BEGIN
    FOR r IN SELECT * FROM (VALUES
        ('gb_loader',           'Import: zapis do staging (GB-14)'),
        ('gb_transform',        'Transformacja: odczyt staging, zapis core i mart (GB-16, GB-18)'),
        ('gb_reader',           'Raport: odczyt całego mart (zarząd, finanse, logistyka, obsługa klienta)'),
        ('gb_category_manager', 'Raport: odczyt mart ograniczony do własnych kategorii (R-13, RLS)'),
        ('gb_marketing',        'Raport: odczyt mart bez kosztu zakupu i marży (NFR-04)')
    ) AS v(role_name, role_comment)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r.role_name) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', r.role_name);
        END IF;
        EXECUTE format('COMMENT ON ROLE %I IS %L', r.role_name, r.role_comment);
    END LOOP;
END $$;

-- Category manager widzi to samo co gb_reader, ale polityki RLS zawężają wiersze do jego kategorii.
GRANT gb_reader TO gb_category_manager;

-- Nikt poza właścicielem nie tworzy obiektów w schemacie public i nie zagląda do stref bez nadania.
REVOKE CREATE ON SCHEMA public FROM public;
REVOKE ALL ON SCHEMA staging, core, mart FROM public;

COMMIT;
