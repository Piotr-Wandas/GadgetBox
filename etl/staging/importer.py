"""Atomowy import manifestu do istniejącego staging. GB-14."""
from collections import defaultdict
from datetime import datetime, timezone

from etl import __version__
from etl.extract.delivery import (DeliveryError, inspect_delivery, read_csv,
                                  recheck_manifest, source_hints)
from etl.validation.technical import validate

# Jeden klucz dla wspólnego potoku. GB-16 ma używać tej samej blokady.
LOCK = 147140016


def connect():
    import psycopg
    conn = psycopg.connect(autocommit=True)
    role, database = conn.execute("SELECT current_user, current_database()").fetchone()
    if role != "gb_loader":
        conn.close()
        raise RuntimeError("Import wymaga PGOPTIONS=-c role=gb_loader.")
    return conn


def _runs(conn, sources):
    with conn.transaction():
        return {source: conn.execute(
            "INSERT INTO staging.load_run (source_system, importer) VALUES (%s, 'GB-14') RETURNING run_id",
            (source,)).fetchone()[0] for source in sorted(sources)}


def _finish(conn, runs, status):
    for run in runs.values():
        conn.execute(
            "UPDATE staging.load_run SET status=%s, finished_at=clock_timestamp() WHERE run_id=%s",
            (status, run),
        )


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
    with conn.cursor().copy(statement) as copy:
        for number, values in accepted:
            copy.write_row((file_id, number, run, *values))


def _recover(conn):
    # Wywoływane wyłącznie pod sesyjną blokadą LOCK, na połączeniu autocommit.
    # Aktywny importer trzyma LOCK od _runs aż do zakończenia transakcji.
    return sorted(r[0] for r in conn.execute(
        """UPDATE staging.load_run SET status='failed', finished_at=clock_timestamp()
        WHERE status='running' AND importer='GB-14' RETURNING run_id"""))


def _occurrences(conn, delivery_id, delivery, report):
    records = conn.execute(
        """SELECT o.file_name, o.manifest_rows, o.skipped, o.run_id, o.load_file_id,
                  f.file_hash, f.file_name, f.data_date, f.run_id, r.source_system
        FROM staging.load_file_occurrence o
        JOIN staging.load_file f USING(load_file_id)
        JOIN staging.load_run r ON r.run_id=o.run_id
        WHERE o.delivery_id=%s ORDER BY o.file_name COLLATE "C" """, (delivery_id,)).fetchall()
    # Nie rekonstruujemy dat ani liczności dawnych pominięć sprzed migracji 012.
    if not records:
        report.update(completeness_requires_review=True, occurrence_state="legacy_unknown")
        return
    if [(r[0], r[1], r[5]) for r in records] != [(i.relative, i.count, i.digest) for i in delivery.files]:
        raise RuntimeError("Rejestr wystąpień nie odpowiada manifestowi.")
    report.update(completeness_requires_review=any(r[2] for r in records),
                  occurrence_state="recorded",
                  original_run_ids={r[9]: r[3] for r in records},
                  original_skips=[dict(file=r[0], manifest_rows=r[1], run_id=r[3],
                                       previous_file_id=r[4], previous_file=r[6],
                                       previous_day=str(r[7]), previous_run_id=r[8])
                                  for r in records if r[2]])


def _counts(conn, counts):
    for (run, table), figures in sorted(counts.items()):
        if figures[0] != figures[1] + figures[2]:
            raise RuntimeError("Niezgodne liczności przed zatwierdzeniem.")
        conn.execute(
            """INSERT INTO staging.load_count
            (run_id, step, table_name, rows_read, rows_accepted, rows_rejected, files_skipped, rows_skipped)
            VALUES (%s,'import',%s,%s,%s,%s,%s,%s)""",
            (run, table, *figures),
        )


def _failed(conn, runs, error, report):
    # Dopiero po rollback: nie przypisujemy odrzuceń do nieistniejącego load_file.
    with conn.transaction():
        if isinstance(error, DeliveryError) and error.code:
            source = error.source if error.source in runs else sorted(runs)[0]
            _reject(conn, runs[source], None, source, error.table,
                    error.key, error.code, str(error))
        _finish(conn, runs, "failed")
    rolled_back = [{"file": item["file"], "status": "rolled_back" if item["status"] == "loaded"
                    else "skipped_file", "manifest_rows": item["manifest_rows"]}
                   for item in report.get("files", [])]
    report.update(status="failed", run_ids=runs, files=rolled_back, counts=[])
    if isinstance(error, DeliveryError):
        report["error"] = {"code": error.code, "message": str(error), "file": error.key}
    else:
        # Nie wypisujemy treści wyjątków DB ani danych wejściowych.
        report["error"] = {"type": type(error).__name__,
                           "sqlstate": getattr(error, "sqlstate", None),
                           "message": "Wycofano transakcję dostawy."}
    return report


def import_delivery(conn, directory, *, _fail_after_files=None):
    """Import jednej dostawy. _fail_after_files tylko dla testu rollback."""
    report = {"day": directory.name, "etl_version": __version__,
              "started_at": datetime.now(timezone.utc).isoformat(),
              "files": [], "counts": []}
    runs = {}
    if not conn.autocommit or conn.info.transaction_status != 0:
        raise RuntimeError("Wymagane osobne połączenie autocommit poza transakcją.")
    conn.execute("SELECT pg_advisory_lock(%s)", (LOCK,))
    try:
        report["recovered_run_ids"] = _recover(conn)
        try:
            delivery = inspect_delivery(directory)
        except DeliveryError as exc:
            runs = _runs(conn, set(source_hints(directory)) | ({exc.source} if exc.source != "manifest" else set()))
            return _failed(conn, runs, exc, report)
        report.update(manifest_hash=delivery.digest, generator=delivery.generator,
                      generator_version=delivery.version, seed=delivery.seed)
        previous = conn.execute(
            """SELECT d.delivery_id, r.run_id, r.status
            FROM staging.delivery d JOIN staging.load_run r ON r.run_id=d.run_id
            WHERE d.manifest_hash=%s""", (delivery.digest,)).fetchone()
        if previous:
            if previous[2] != "succeeded":
                raise RuntimeError("Manifest istnieje, lecz jego przebieg nie jest succeeded.")
            report.update(status="skipped_manifest", delivery_id=previous[0],
                          previous_run_id=previous[1], run_ids={})
            _occurrences(conn, previous[0], delivery, report)
            return report
        runs = _runs(conn, {f.spec.source for f in delivery.files})
        counts = defaultdict(lambda: [0, 0, 0, 0, 0])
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
                    # Kontrola bajtów i liczności także dla pomijanego pliku.
                    header, rows = read_csv(item)
                    existing = conn.execute(
                        """SELECT f.load_file_id, f.file_name, f.data_date, f.run_id, r.status, f.row_count
                        FROM staging.load_file f JOIN staging.load_run r ON r.run_id=f.run_id
                        WHERE f.source_system=%s AND f.file_hash=%s""",
                        (spec.source, item.digest)).fetchone()
                    info = {"file": item.relative, "hash": item.digest,
                            "manifest_rows": item.count, "run_id": run, "table": spec.table}
                    if existing:
                        if existing[4] != "succeeded" and existing[3] != run:
                            raise RuntimeError("Plik z niezatwierdzonego przebiegu.")
                        if existing[5] != item.count:
                            raise RuntimeError("Liczność poprzedniego pliku nie odpowiada manifestowi.")
                        file_id = existing[0]
                        total[3] += 1
                        total[4] += item.count
                        info.update(rows_skipped=item.count, status="skipped_file", previous_file_id=existing[0],
                                    previous_file=existing[1], previous_day=str(existing[2]),
                                    previous_run_id=existing[3],
                                    different_occurrence=(
                                        existing[1] != item.relative or existing[2] != delivery.day))
                    else:
                        result = validate(spec, header, rows)
                        file_id = conn.execute(
                            """INSERT INTO staging.load_file
                            (run_id,delivery_id,source_system,file_name,file_hash,scope_code,data_date,row_count)
                            VALUES (%s,%s,%s,%s,%s,'',%s,%s) RETURNING load_file_id""",
                            (run, delivery_id, spec.source, item.relative, item.digest,
                             delivery.day, item.count)).fetchone()[0]
                        _copy(conn, spec, file_id, run, result.accepted)
                        for rejected in result.rejected:
                            _reject(conn, run, file_id, spec.source, spec.table,
                                    rejected.key, rejected.code, rejected.reason)
                        figures = (result.count, len(result.accepted), len(result.rejected))
                        from psycopg import sql
                        actual = conn.execute(
                            sql.SQL("SELECT count(*) FROM staging.{} WHERE load_file_id=%s").format(
                                sql.Identifier(spec.table)), (file_id,)).fetchone()[0]
                        logged = conn.execute(
                            "SELECT count(*) FROM staging.reject_log WHERE load_file_id=%s",
                            (file_id,)).fetchone()[0]
                        if (actual, logged) != figures[1:]:
                            raise RuntimeError("Niezgodny zapis staging lub reject_log.")
                        for j, value in enumerate(figures):
                            total[j] += value
                        info.update(status="loaded", load_file_id=file_id,
                                    rows_read=figures[0], rows_accepted=figures[1],
                                    rows_rejected=figures[2])
                    conn.execute(
                        """INSERT INTO staging.load_file_occurrence
                        (delivery_id,file_name,run_id,table_name,load_file_id,manifest_rows,skipped)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                        (delivery_id, item.relative, run, spec.table, file_id, item.count, bool(existing)))
                    report["files"].append(info)
                    if _fail_after_files == index:
                        raise RuntimeError("Kontrolowana awaria testowa.")
                recheck_manifest(delivery)
                _counts(conn, counts)
                _occurrences(conn, delivery_id, delivery, report)
                if report["occurrence_state"] != "recorded":
                    raise RuntimeError("Brak wystąpień dostawy.")
                _finish(conn, runs, "succeeded")
            report.update(status="succeeded", delivery_id=delivery_id, run_ids=runs,
                          counts=[{"run_id": run, "table": table,
                                   "rows_read": figures[0], "rows_accepted": figures[1],
                                   "rows_rejected": figures[2], "files_skipped": figures[3],
                                   "rows_skipped": figures[4], "rows_observed": figures[0] + figures[4]}
                                  for (run, table), figures in sorted(counts.items())])
            return report
        except Exception as exc:
            for field in ("completeness_requires_review", "occurrence_state", "original_skips", "original_run_ids"):
                report.pop(field, None)
            return _failed(conn, runs, exc, report)
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
