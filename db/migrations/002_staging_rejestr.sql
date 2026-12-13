-- Etap 6 projektu bazy (GB-13): rejestr ładowania w staging (ADR-005, K-09).
BEGIN;
SET LOCAL client_min_messages TO WARNING;

CREATE TABLE IF NOT EXISTS staging.load_run (
    run_id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_system   varchar(40)  NOT NULL,
    started_at      timestamptz  NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    status          varchar(20)  NOT NULL DEFAULT 'running'
                    CHECK (status IN ('running', 'succeeded', 'failed')),
    CHECK (finished_at IS NULL OR finished_at >= started_at),
    CHECK ((status = 'running') = (finished_at IS NULL))
);

-- Dostawa z manifestu: dzień danych i znacznik danych syntetycznych (kontrakt, etap 5).
CREATE TABLE IF NOT EXISTS staging.delivery (
    delivery_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id             bigint       NOT NULL REFERENCES staging.load_run(run_id),
    generator          varchar(40)  NOT NULL CHECK (generator IN ('GB-10', 'GB-11', 'GB-12')),
    generator_version  varchar(40)  NOT NULL,
    seed               bigint       NOT NULL,
    data_date          date         NOT NULL,
    manifest_hash      char(64)     NOT NULL UNIQUE CHECK (manifest_hash ~ '^[0-9a-f]{64}$'),
    is_synthetic       boolean      NOT NULL CHECK (is_synthetic),
    loaded_at          timestamptz  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS staging.load_file (
    load_file_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id         bigint        NOT NULL REFERENCES staging.load_run(run_id),
    delivery_id    bigint        NOT NULL REFERENCES staging.delivery(delivery_id),
    source_system  varchar(40)   NOT NULL,
    file_name      varchar(200)  NOT NULL,
    file_hash      char(64)      NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    scope_code     varchar(40)   NOT NULL DEFAULT '',
    data_date      date          NOT NULL,
    row_count      integer       NOT NULL CHECK (row_count >= 0),
    UNIQUE (source_system, file_hash)
);

CREATE TABLE IF NOT EXISTS staging.load_count (
    run_id         bigint       NOT NULL REFERENCES staging.load_run(run_id),
    step           varchar(20)  NOT NULL CHECK (step IN ('import', 'transform')),
    table_name     varchar(80)  NOT NULL,
    rows_read      integer      NOT NULL CHECK (rows_read >= 0),
    rows_accepted  integer      NOT NULL CHECK (rows_accepted >= 0),
    rows_rejected  integer      NOT NULL CHECK (rows_rejected >= 0),
    PRIMARY KEY (run_id, step, table_name),
    -- odczytane = przyjęte + odrzucone (ADR-005, GB-14); rozbieżności są wśród przyjętych
    CHECK (rows_read = rows_accepted + rows_rejected)
);

CREATE TABLE IF NOT EXISTS staging.reject_log (
    reject_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id         bigint        NOT NULL REFERENCES staging.load_run(run_id),
    load_file_id   bigint        REFERENCES staging.load_file(load_file_id),
    step           varchar(20)   NOT NULL CHECK (step IN ('import', 'transform')),
    source_system  varchar(40)   NOT NULL,
    table_name     varchar(80)   NOT NULL,
    record_key     varchar(200)  NOT NULL,
    kind           varchar(20)   NOT NULL CHECK (kind IN ('odrzucenie', 'rozbieżność')),
    reason_code    varchar(10)   NOT NULL CHECK (reason_code ~ '^(T|B|RZ)-[0-9]{2}$'),
    reason_text    varchar(500)  NOT NULL,
    logged_at      timestamptz   NOT NULL DEFAULT now(),
    -- błędy techniczne odrzuca import, a rozbieżności oznacza transformacja (katalog błędów, etap 5)
    CHECK (reason_code NOT LIKE 'T-%' OR (step = 'import' AND kind = 'odrzucenie')),
    CHECK (reason_code NOT LIKE 'B-%' OR (step = 'transform' AND kind = 'odrzucenie')),
    CHECK (reason_code NOT LIKE 'RZ-%' OR (step = 'transform' AND kind = 'rozbieżność'))
);

CREATE INDEX IF NOT EXISTS reject_log_run_idx ON staging.reject_log (run_id);
CREATE INDEX IF NOT EXISTS reject_log_reason_idx ON staging.reject_log (reason_code);
CREATE INDEX IF NOT EXISTS load_file_run_idx ON staging.load_file (run_id);

-- Celowe błędy wypisane przez generator (control_cases.csv). Test w etapie 7 porównuje je z reject_log.
CREATE TABLE IF NOT EXISTS staging.control_case (
    load_file_id   bigint       NOT NULL REFERENCES staging.load_file(load_file_id),
    row_no         integer      NOT NULL,
    run_id         bigint       NOT NULL REFERENCES staging.load_run(run_id),
    source_system  text,
    file_name      text,
    record_key     text,
    expected_code  text,
    PRIMARY KEY (load_file_id, row_no)
);

COMMENT ON TABLE staging.load_run IS 'Jeden wiersz to uruchomienie ładowania jednego źródła (run_id, ADR-005)';
COMMENT ON TABLE staging.delivery IS 'Jeden wiersz to dostawa z manifestu: generator, ziarno, dzień danych; tylko dane syntetyczne (T-07)';
COMMENT ON TABLE staging.load_file IS 'Jeden wiersz to dostarczony plik; ten sam skrót drugi raz nie zostanie wczytany (NFR-03, K-09)';
COMMENT ON TABLE staging.load_count IS 'Jeden wiersz to liczności tabeli w kroku przebiegu: odczytane = przyjęte + odrzucone (ADR-005)';
COMMENT ON TABLE staging.reject_log IS 'Jeden wiersz to odrzucony rekord albo rozbieżność z kodem z katalogu błędów (etap 5, ADR-005)';
COMMENT ON TABLE staging.control_case IS 'Jeden wiersz to celowy błąd zgłoszony przez generator w control_cases.csv';
COMMENT ON COLUMN staging.load_file.scope_code IS 'Zakres pliku, np. kod magazynu dla pliku stanów; pusty, gdy plik obejmuje całe źródło';
COMMENT ON COLUMN staging.reject_log.record_key IS 'Klucz naturalny rekordu ze źródła, np. SHOP|SKL-000123|2 albo 2026-10-15|W1|SKU-B';
COMMENT ON COLUMN staging.reject_log.kind IS 'odrzucenie: rekord nie trafił dalej; rozbieżność: rekord przyjęty z oznaczeniem';

COMMIT;
