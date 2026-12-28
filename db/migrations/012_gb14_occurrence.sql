-- GB-14. Zachowujemy UNIQUE (source_system, file_hash) i bilans ADR-005.
BEGIN;
SET LOCAL client_min_messages TO warning;

ALTER TABLE staging.load_run ADD COLUMN IF NOT EXISTS importer varchar(40);
ALTER TABLE staging.load_count
    ADD COLUMN IF NOT EXISTS files_skipped integer NOT NULL DEFAULT 0 CHECK (files_skipped >= 0),
    ADD COLUMN IF NOT EXISTS rows_skipped integer NOT NULL DEFAULT 0 CHECK (rows_skipped >= 0);

CREATE TABLE IF NOT EXISTS staging.load_file_occurrence (
    delivery_id bigint NOT NULL REFERENCES staging.delivery (delivery_id),
    file_name varchar(200) NOT NULL,
    run_id bigint NOT NULL REFERENCES staging.load_run (run_id),
    table_name varchar(80) NOT NULL,
    load_file_id bigint NOT NULL REFERENCES staging.load_file (load_file_id),
    manifest_rows integer NOT NULL CHECK (manifest_rows >= 0),
    skipped boolean NOT NULL,
    PRIMARY KEY (delivery_id, file_name)
);
CREATE INDEX IF NOT EXISTS load_occurrence_run_idx ON staging.load_file_occurrence (run_id);
GRANT SELECT, INSERT ON staging.load_file_occurrence TO gb_loader;
GRANT SELECT ON staging.load_file_occurrence TO gb_transform;

COMMENT ON COLUMN staging.load_run.importer IS 'Właściciel przebiegu. Tylko GB-14 wznawia własne przebiegi pod blokadą 147140016';
COMMENT ON COLUMN staging.load_count.rows_skipped IS 'Wiersze pominiętych kopii. Wiersze zweryfikowane fizycznie = rows_read + rows_skipped';
COMMENT ON COLUMN staging.load_count.files_skipped IS 'Liczba pominiętych kopii, także pustych';
COMMENT ON TABLE staging.load_file_occurrence IS 'Wystąpienie pliku w manifeście. Dzień z delivery, źródło z load_run, treść przez load_file_id';
COMMENT ON COLUMN staging.load_file_occurrence.skipped IS 'TRUE oznacza ponowne wystąpienie i wymaga sprawdzenia kompletności przed publikacją';
COMMIT;
