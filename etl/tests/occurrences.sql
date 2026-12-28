-- GB-15/16/18. Wykonać rolą gb_transform lub gb_loader.
-- Brak wystąpienia oczekiwanego pliku blokuje przesunięcie daty kompletności.
SELECT d.data_date, d.delivery_id, r.source_system, o.run_id, o.file_name,
    o.manifest_rows, o.skipped, f.load_file_id, f.data_date AS original_day,
    CASE
        WHEN o.delivery_id IS NULL THEN 'legacy_unknown'
        WHEN r.status <> 'succeeded' THEN 'blocked'
        WHEN o.skipped AND o.manifest_rows = 0 THEN 'review_empty_copy'
        WHEN o.skipped THEN 'review_copy'
        WHEN o.manifest_rows = 0 THEN 'empty'
        ELSE 'loaded'
    END AS file_state
FROM staging.delivery AS d
LEFT JOIN staging.load_file_occurrence AS o ON o.delivery_id = d.delivery_id
LEFT JOIN staging.load_run AS r ON r.run_id = o.run_id
LEFT JOIN staging.load_file AS f ON f.load_file_id = o.load_file_id
WHERE d.generator = 'GB-10'
ORDER BY d.data_date, d.delivery_id, o.file_name;

-- Osobno na przebieg i tabelę. Nie mnożymy sum przez liczbę wystąpień.
WITH totals AS (
    SELECT run_id, table_name, sum(manifest_rows) AS declared,
        count(*) FILTER (WHERE skipped) AS copies,
        coalesce(sum(manifest_rows) FILTER (WHERE skipped), 0) AS skipped_rows
    FROM staging.load_file_occurrence
    GROUP BY run_id, table_name
)
SELECT t.run_id, t.table_name, t.declared, c.rows_read, c.rows_accepted, c.rows_rejected,
    c.files_skipped, c.rows_skipped,
    c.run_id IS NOT NULL AND t.declared = c.rows_read + c.rows_skipped
    AND c.rows_read = c.rows_accepted + c.rows_rejected
    AND t.copies = c.files_skipped AND t.skipped_rows = c.rows_skipped AS balanced
FROM totals AS t
LEFT JOIN staging.load_count AS c ON c.run_id = t.run_id AND c.table_name = t.table_name AND c.step = 'import'
ORDER BY t.run_id, t.table_name;
