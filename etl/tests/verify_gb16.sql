-- GB-16: zapytania kontrolne importu do staging (tylko odczyt, bez PII).
-- Uruchomienie na bazie testowej po imporcie, rolą gb_transform (czyta staging, core i mart):
--   $env:PGOPTIONS = '-c role=gb_transform'
--   psql -X -w -P pager=off -f etl/tests/verify_gb16.sql
-- Każde zapytanie ma w komentarzu wynik oczekiwany dla poprawnego importu.

\echo '== K1. Dostawy per generator (oczekiwane: GB-10 3 dni, GB-11 731 dni dla pełnych danych)'
SELECT
    d.generator,
    d.generator_version,
    d.seed,
    count(*) AS dostawy,
    min(d.data_date) AS od,
    max(d.data_date) AS do,
    bool_and(d.is_synthetic) AS syntetyczne
FROM staging.delivery AS d
GROUP BY d.generator, d.generator_version, d.seed
ORDER BY d.generator;

\echo '== K2. Przebiegi per źródło i status (oczekiwane: brak running)'
SELECT
    r.source_system,
    r.status,
    count(*) AS przebiegi,
    count(*) FILTER (WHERE r.finished_at IS NULL) AS bez_konca
FROM staging.load_run AS r
GROUP BY r.source_system, r.status
ORDER BY r.source_system, r.status;

\echo '== K3. Mapowanie plików na dostawy i tabele (pliki, wiersze z manifestu, zakresy)'
SELECT
    d.generator,
    f.source_system,
    regexp_replace(f.file_name, 'stock_[^/]+[.]csv$', 'stock_<kod>.csv') AS plik,
    count(*) AS pliki,
    sum(f.row_count) AS wiersze_manifestu,
    count(DISTINCT f.scope_code) FILTER (WHERE f.scope_code <> '') AS zakresy
FROM staging.load_file AS f
INNER JOIN staging.delivery AS d ON f.delivery_id = d.delivery_id
GROUP BY d.generator, f.source_system, plik
ORDER BY d.generator, f.source_system, plik;

\echo '== K4. Rozliczenie load_count: odczytane = przyjęte + odrzucone (oczekiwane: niezgodne = 0)'
SELECT
    c.table_name,
    sum(c.rows_read) AS odczytane,
    sum(c.rows_accepted) AS przyjete,
    sum(c.rows_rejected) AS odrzucone,
    count(*) FILTER (WHERE c.rows_read <> c.rows_accepted + c.rows_rejected) AS niezgodne
FROM staging.load_count AS c
WHERE c.step = 'import'
GROUP BY c.table_name
ORDER BY c.table_name;

\echo '== K5. Przyjęte w load_count = wiersze w tabeli staging (oczekiwane: roznica = 0)'
WITH staged AS (
    SELECT
        t.table_name::text AS table_name,
        (xpath('/row/n/text()', query_to_xml(
            format('SELECT count(*) AS n FROM staging.%I', t.table_name), false, true, ''
        )))[1]::text::bigint AS wiersze
    FROM information_schema.tables AS t
    WHERE t.table_schema = 'staging'
        AND t.table_name NOT IN ('load_run', 'delivery', 'load_file', 'load_count', 'reject_log')
)

SELECT
    s.table_name,
    s.wiersze,
    coalesce(sum(c.rows_accepted), 0) AS przyjete,
    s.wiersze - coalesce(sum(c.rows_accepted), 0) AS roznica
FROM staged AS s
LEFT JOIN staging.load_count AS c ON s.table_name = c.table_name AND c.step = 'import'
GROUP BY s.table_name, s.wiersze
ORDER BY s.table_name;

\echo '== K6. Kody odrzuceń importu (tylko T-01..T-07, step=import, kind=odrzucenie)'
SELECT
    l.source_system,
    l.table_name,
    l.reason_code,
    count(*) AS rekordy,
    count(*) FILTER (WHERE l.load_file_id IS NULL) AS bez_pliku
FROM staging.reject_log AS l
GROUP BY l.source_system, l.table_name, l.reason_code
ORDER BY l.source_system, l.table_name, l.reason_code;

\echo '== K7. Brak duplikacji: manifest i plik najwyżej raz (oczekiwane: 0, 0)'
SELECT
    (
        SELECT count(*) FROM (
            SELECT d.manifest_hash FROM staging.delivery AS d
            GROUP BY d.manifest_hash HAVING count(*) > 1
        ) AS x
    ) AS powtorzone_manifesty,
    (
        SELECT count(*) FROM (
            SELECT f.source_system, f.file_hash FROM staging.load_file AS f
            GROUP BY f.source_system, f.file_hash HAVING count(*) > 1
        ) AS y
    ) AS powtorzone_pliki;

\echo '== K8. Rollback: nieudane przebiegi bez zatwierdzonych plików i liczności (oczekiwane: 0, 0, 0)'
SELECT
    count(f.load_file_id) AS pliki_failed,
    count(c.run_id) AS licznosci_failed,
    count(d.delivery_id) AS dostawy_failed
FROM staging.load_run AS r
LEFT JOIN staging.load_file AS f ON r.run_id = f.run_id
LEFT JOIN staging.load_count AS c ON r.run_id = c.run_id
LEFT JOIN staging.delivery AS d ON r.run_id = d.run_id
WHERE r.status = 'failed';

\echo '== K9. Metadane magazynowe: pliki stanów per magazyn (dni, wiersze, kod wiersza = scope_code)'
SELECT
    f.scope_code AS magazyn,
    count(*) AS pliki,
    count(DISTINCT f.data_date) AS dni,
    sum(f.row_count) AS wiersze_manifestu,
    (
        SELECT count(*) FROM staging.erp_stock AS s
        INNER JOIN staging.load_file AS g ON s.load_file_id = g.load_file_id
        WHERE g.scope_code = f.scope_code
            AND (s.warehouse_code <> g.scope_code OR s.snapshot_date <> g.data_date::text)
    ) AS niezgodne_wiersze
FROM staging.load_file AS f
WHERE f.file_name LIKE 'erp/stock\_%'
GROUP BY f.scope_code
ORDER BY f.scope_code;

\echo '== K10. Powiązania run_id i load_file_id wierszy staging (oczekiwane: niezgodne = 0)'
SELECT
    t.table_name,
    (xpath('/row/n/text()', query_to_xml(format(
        'SELECT count(*) AS n FROM staging.%I AS s JOIN staging.load_file AS f '
        'USING (load_file_id) WHERE s.run_id <> f.run_id', t.table_name
    ), false, true, '')))[1]::text::bigint AS niezgodne
FROM information_schema.tables AS t
WHERE t.table_schema = 'staging'
    AND t.table_name NOT IN ('load_run', 'delivery', 'load_file', 'load_count', 'reject_log')
ORDER BY t.table_name;

\echo '== K11. Przypadki kontrolne a reject_log (T: wykryte; B/RZ: brak odrzucenia technicznego)'
SELECT
    cc.source_system,
    cc.file_name,
    cc.expected_code,
    count(*) AS przypadki,
    count(*) FILTER (WHERE EXISTS (
        SELECT 1 FROM staging.reject_log AS l
        INNER JOIN staging.load_file AS f ON l.load_file_id = f.load_file_id
        WHERE l.source_system = cc.source_system
            AND l.record_key = cc.record_key
            AND f.delivery_id = cf.delivery_id
            AND l.reason_code = cc.expected_code
    )) AS wykryte_tym_kodem,
    count(*) FILTER (WHERE EXISTS (
        SELECT 1 FROM staging.reject_log AS l
        INNER JOIN staging.load_file AS f ON l.load_file_id = f.load_file_id
        WHERE l.source_system = cc.source_system
            AND l.record_key = cc.record_key
            AND f.delivery_id = cf.delivery_id
    )) AS odrzucone_technicznie
FROM staging.control_case AS cc
INNER JOIN staging.load_file AS cf ON cc.load_file_id = cf.load_file_id
GROUP BY cc.source_system, cc.file_name, cc.expected_code
ORDER BY cc.source_system, cc.file_name, cc.expected_code;

\echo '== K12. Import nie zasila core ani mart (oczekiwane: tylko wiersze słownikowe z migracji)'
SELECT
    t.table_schema,
    count(*) AS tabele,
    sum((xpath('/row/n/text()', query_to_xml(
        format('SELECT count(*) AS n FROM %I.%I', t.table_schema, t.table_name), false, true, ''
    )))[1]::text::bigint) AS wiersze
FROM information_schema.tables AS t
WHERE t.table_schema IN ('core', 'mart') AND t.table_type = 'BASE TABLE'
GROUP BY t.table_schema
ORDER BY t.table_schema;

\echo '== K13. Ograniczenie modelu: przebiegi succeeded bez load_file i bez delivery (pominięte identyczne pliki)'
-- Nie jest to błąd importu: UNIQUE (source_system, file_hash) w load_file nie pozwala zapisać
-- kolejnego wystąpienia identycznego pliku (np. pustego JSONL). Wynik > 0 dokumentuje brak
-- trwałego powiązania przebiegu z dostawą; propozycja migracji w etl/evidence/GB-16-odbior.md.
SELECT
    r.source_system,
    count(*) AS przebiegi_bez_powiazania,
    min(r.started_at)::date AS od,
    max(r.started_at)::date AS do
FROM staging.load_run AS r
WHERE r.status = 'succeeded'
    AND NOT EXISTS (SELECT 1 FROM staging.load_file AS f WHERE f.run_id = r.run_id)
    AND NOT EXISTS (SELECT 1 FROM staging.delivery AS d WHERE d.run_id = r.run_id)
GROUP BY r.source_system
ORDER BY r.source_system;
