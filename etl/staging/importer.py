"""Atomowy import manifestu do istniejącego staging. GB-14 (CSV), GB-16 (CSV i JSONL).

Jeden manifest = jedna transakcja danych. Dla każdego źródła manifestu powstaje
load_run zatwierdzany przed transakcją danych (etl-architecture.md, 4).
"""
import time
from collections import defaultdict
from datetime import datetime, timezone

from etl import __version__
from etl.config.contracts import GENERATORS, all_contracts
from etl.extract.delivery import DeliveryError, inspect_delivery, load_bytes, recheck_manifest, records, source_hints
from etl.validation.technical import validate_records

# Jeden klucz dla wspólnego potoku. Każdy zapis load_run (import, przyszła
# transformacja) musi trzymać tę blokadę, dopóki ma przebieg running. Dzięki temu
# przebieg running zastany po jej uzyskaniu jest osierocony (zerwane połączenie,
# zabity proces) i można go bezpiecznie zamknąć jako failed.
LOCK = 147140016

# Źródła, które generator może dostarczyć według GB-09 (raport "niedostarczone").
GENERATOR_SOURCES = {g: sorted({s.source for s in all_contracts().values()
                                if g in s.generators and s.table != "control_case"})
                     for g in GENERATORS}


def connect():
    import psycopg
    conn = psycopg.connect(autocommit=True)
    role, _database = conn.execute("SELECT current_user, current_database()").fetchone()
    if role != "gb_loader":
        conn.close()
        raise RuntimeError("Import wymaga PGOPTIONS=-c role=gb_loader.")
    return conn


def _runs(conn, sources):
    with conn.transaction():
        return {source: conn.execute(
            "INSERT INTO staging.load_run (source_system) VALUES (%s) RETURNING run_id",
            (source,)).fetchone()[0] for source in sorted(sources)}


def _finish(conn, runs, status):
    for run in runs.values():
        conn.execute(
            "UPDATE staging.load_run SET status=%s, finished_at=clock_timestamp() WHERE run_id=%s",
            (status, run),
        )


def recover_orphans(conn):
    """Zamyka przebiegi running bez żywego właściciela. Wymaga trzymanej blokady LOCK."""
    with conn.transaction():
        rows = conn.execute(
            """UPDATE staging.load_run SET status='failed', finished_at=clock_timestamp()
            WHERE status='running' RETURNING run_id, source_system, started_at""").fetchall()
    return [{"run_id": r[0], "source": r[1], "started_at": r[2].isoformat()} for r in rows]


def _reject(conn, run, file_id, source, table, key, code, reason):
    conn.execute(
        """INSERT INTO staging.reject_log
        (run_id, load_file_id, step, source_system, table_name, record_key, kind, reason_code, reason_text)
        VALUES (%s,%s,'import',%s,%s,%s,'odrzucenie',%s,%s)""",
        (run, file_id, source, table, key, code, reason),
    )


def _copy(conn, spec, file_id, run, accepted):
    from psycopg import sql
    columns = ("load_file_id", "row_no", "run_id") + spec.target_columns
    statement = sql.SQL("COPY staging.{} ({}) FROM STDIN").format(
        sql.Identifier(spec.table), sql.SQL(", ").join(map(sql.Identifier, columns)))
    written = 0
    with conn.cursor().copy(statement) as copy:
        for number, values in accepted:
            copy.write_row((file_id, number, run, *values))
            written += 1
    return written


def _copy_rejects(conn, run, file_id, spec, rejected):
    # Numer wiersza w opisie: reject_log nie ma kolumny row_no (DDL 002).
    columns = ("run_id", "load_file_id", "step", "source_system", "table_name",
               "record_key", "kind", "reason_code", "reason_text")
    with conn.cursor().copy(
            "COPY staging.reject_log ({}) FROM STDIN".format(", ".join(columns))) as copy:
        for item in rejected:
            copy.write_row((run, file_id, "import", spec.source, spec.table, item.key,
                            "odrzucenie", item.code, f"wiersz {item.row_no}: {item.reason}"[:500]))


def _counts(conn, counts):
    for (run, table), figures in sorted(counts.items()):
        if figures[0] != figures[1] + figures[2]:
            raise RuntimeError("Niezgodne liczności przed zatwierdzeniem.")
        conn.execute(
            """INSERT INTO staging.load_count
            (run_id, step, table_name, rows_read, rows_accepted, rows_rejected)
            VALUES (%s,'import',%s,%s,%s,%s)""",
            (run, table, *figures),
        )


def _failed(conn, runs, error, report):
    # Dopiero po rollback: nie przypisujemy odrzuceń do nieistniejącego load_file.
    try:
        with conn.transaction():
            if isinstance(error, DeliveryError) and error.code and runs:
                source = error.source if error.source in runs else sorted(runs)[0]
                _reject(conn, runs[source], None, source, error.table,
                        error.key, error.code, str(error))
            _finish(conn, runs, "failed")
        report["diagnostics_saved"] = True
    except Exception as exc:  # noqa: BLE001 - utrata połączenia: zostaje running
        # Przebieg pozostaje running; zamknie go recover_orphans() przy kolejnym imporcie.
        report["diagnostics_saved"] = False
        report["diagnostics_error"] = {"type": type(exc).__name__,
                                       "sqlstate": getattr(exc, "sqlstate", None)}
    rolled_back = [{"file": item["file"], "status": "rolled_back" if item["status"] == "loaded"
                    else "skipped_file", "manifest_rows": item["manifest_rows"]}
                   for item in report.get("files", [])]
    report.update(status="failed", run_ids=runs, files=rolled_back, counts=[])
    if isinstance(error, DeliveryError):
        report["error"] = {"code": error.code, "message": str(error), "file": error.key,
                           "source": error.source}
    else:
        # Nie wypisujemy treści wyjątków DB ani danych wejściowych.
        report["error"] = {"type": type(error).__name__,
                           "sqlstate": getattr(error, "sqlstate", None),
                           "message": "Wycofano transakcję dostawy."}
    return report


def _existing(conn, item):
    return conn.execute(
        """SELECT f.load_file_id, f.file_name, f.data_date, f.run_id, r.status, f.scope_code
        FROM staging.load_file f JOIN staging.load_run r ON r.run_id=f.run_id
        WHERE f.source_system=%s AND f.file_hash=%s""",
        (item.spec.source, item.digest)).fetchone()


def _load_file(conn, delivery, delivery_id, run, item, raw, info):
    """Walidacja (przejście 1) i zapis przyjętych rekordów (przejście 2) z tych samych bajtów."""
    from psycopg import sql
    spec = item.spec
    started = time.perf_counter()
    result = validate_records(spec, records(item, raw), scope=item.scope, day=delivery.day)
    validated = time.perf_counter()
    file_id = conn.execute(
        """INSERT INTO staging.load_file
        (run_id,delivery_id,source_system,file_name,file_hash,scope_code,data_date,row_count)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING load_file_id""",
        (run, delivery_id, spec.source, item.relative, item.digest, item.scope,
         delivery.day, item.count)).fetchone()[0]
    rejected_rows = result.rejected_rows
    written = _copy(conn, spec, file_id, run,
                    ((r.row_no, spec.target_row(r.values)) for r in records(item, raw)
                     if r.row_no not in rejected_rows))
    if result.rejected:
        _copy_rejects(conn, run, file_id, spec, result.rejected)
    figures = (result.count, result.accepted_count, len(result.rejected))
    # Potwierdzenie zapisu zapytaniem do bazy, nie tylko licznikiem klienta.
    actual = conn.execute(
        sql.SQL("SELECT count(*) FROM staging.{} WHERE load_file_id=%s").format(
            sql.Identifier(spec.table)), (file_id,)).fetchone()[0]
    logged = conn.execute(
        "SELECT count(*) FROM staging.reject_log WHERE run_id=%s AND load_file_id=%s",
        (run, file_id)).fetchone()[0]
    if (actual, logged) != figures[1:] or written != figures[1] or figures[0] != item.count:
        raise RuntimeError("Niezgodny zapis staging lub reject_log.")
    codes = defaultdict(int)
    for reject in result.rejected:
        codes[reject.code] += 1
    info.update(status="loaded", load_file_id=file_id, rows_read=figures[0],
                rows_accepted=figures[1], rows_rejected=figures[2], reject_codes=dict(codes),
                validate_s=round(validated - started, 4),
                write_s=round(time.perf_counter() - validated, 4))
    return figures


def import_delivery(conn, directory, *, _fail_after_files=None, _after_file=None):
    """Import jednej dostawy.

    _fail_after_files i _after_file służą wyłącznie testom awarii (wyjątek albo
    zerwanie połączenia po zapisie części plików w otwartej transakcji).
    """
    clock = time.perf_counter()
    report = {"day": directory.name, "etl_version": __version__,
              "started_at": datetime.now(timezone.utc).isoformat(),
              "files": [], "counts": []}
    runs = {}
    conn.execute("SELECT pg_advisory_lock(%s)", (LOCK,))
    try:
        orphans = recover_orphans(conn)
        if orphans:
            report["recovered_orphan_runs"] = orphans
        try:
            preflight = time.perf_counter()
            delivery = inspect_delivery(directory)
            report["preflight_s"] = round(time.perf_counter() - preflight, 4)
        except DeliveryError as exc:
            runs = _runs(conn, set(source_hints(directory)) | ({exc.source} if exc.source != "manifest" else set()))
            return _failed(conn, runs, exc, report)
        report.update(manifest_hash=delivery.digest, generator=delivery.generator,
                      generator_version=delivery.version, seed=delivery.seed,
                      sources=delivery.sources,
                      sources_not_delivered=sorted(
                          set(GENERATOR_SOURCES[delivery.generator]) - set(delivery.sources)))
        previous = conn.execute(
            """SELECT d.delivery_id, r.run_id, r.status
            FROM staging.delivery d JOIN staging.load_run r ON r.run_id=d.run_id
            WHERE d.manifest_hash=%s""", (delivery.digest,)).fetchone()
        if previous:
            if previous[2] != "succeeded":
                raise RuntimeError("Manifest istnieje, lecz jego przebieg nie jest succeeded.")
            report.update(status="skipped_manifest", delivery_id=previous[0],
                          previous_run_id=previous[1], run_ids={})
            return report
        runs = _runs(conn, set(delivery.sources))
        counts = defaultdict(lambda: [0, 0, 0])
        try:
            with conn.transaction():
                recheck_manifest(delivery)
                delivery_id = conn.execute(
                    """INSERT INTO staging.delivery
                    (run_id, generator, generator_version, seed, data_date, manifest_hash, is_synthetic)
                    VALUES (%s,%s,%s,%s,%s,%s,true) RETURNING delivery_id""",
                    (runs[sorted(runs)[0]], delivery.generator, delivery.version,
                     delivery.seed, delivery.day, delivery.digest)).fetchone()[0]
                for index, item in enumerate(delivery.files, 1):
                    spec = item.spec
                    run = runs[spec.source]
                    total = counts[(run, spec.table)]
                    # Ponowna kontrola SHA-256 w transakcji, także dla pomijanego pliku. Te same
                    # bajty co w preflight mają tę samą liczność i nagłówek (sprawdzone przed zapisem).
                    raw = load_bytes(item)
                    existing = _existing(conn, item)
                    info = {"file": item.relative, "hash": item.digest, "scope_code": item.scope,
                            "manifest_rows": item.count, "run_id": run, "table": spec.table,
                            "source": spec.source}
                    if existing:
                        if existing[4] != "succeeded" and existing[3] != run:
                            raise RuntimeError("Plik z niezatwierdzonego przebiegu.")
                        info.update(status="skipped_file", previous_file_id=existing[0],
                                    previous_file=existing[1], previous_day=str(existing[2]),
                                    previous_run_id=existing[3], previous_scope_code=existing[5],
                                    different_occurrence=(
                                        existing[1] != item.relative or existing[2] != delivery.day
                                        or existing[5] != item.scope))
                        if info["different_occurrence"]:
                            report["completeness_requires_review"] = True
                    else:
                        figures = _load_file(conn, delivery, delivery_id, run, item, raw, info)
                        for j, value in enumerate(figures):
                            total[j] += value
                    report["files"].append(info)
                    if _after_file is not None:
                        _after_file(index, conn)
                    if _fail_after_files == index:
                        raise RuntimeError("Kontrolowana awaria testowa.")
                recheck_manifest(delivery)
                _counts(conn, counts)
                _finish(conn, runs, "succeeded")
            report.update(status="succeeded", delivery_id=delivery_id, run_ids=runs,
                          counts=[{"run_id": run, "table": table,
                                   "rows_read": figures[0], "rows_accepted": figures[1],
                                   "rows_rejected": figures[2]}
                                  for (run, table), figures in sorted(counts.items())])
            return report
        except Exception as exc:  # noqa: BLE001 - każdy błąd wycofuje całą dostawę
            report.pop("completeness_requires_review", None)
            return _failed(conn, runs, exc, report)
    finally:
        try:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))
        except Exception:  # noqa: BLE001 - zerwane połączenie zwalnia blokadę samo
            report["lock_released_by_disconnect"] = True
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        report["elapsed_s"] = round(time.perf_counter() - clock, 4)
