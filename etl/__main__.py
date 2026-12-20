"""Publiczny interfejs CLI GadgetBox: polecenia import (GB-14/16) i validate."""
import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

from etl.extract.delivery import DeliveryError, check_file, inspect_delivery, records
from etl.validation.technical import validate_records


def _args(argv=None):
    parser = argparse.ArgumentParser(prog="python -m etl")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("import", "validate"):
        p = sub.add_parser(name, help="Import do staging" if name == "import" else "Kontrola lokalna bez bazy")
        p.add_argument("--root", required=True, type=Path,
                       help="Katalog dostaw jednego generatora (podkatalogi RRRR-MM-DD)")
        p.add_argument("--from", dest="start", required=True, type=date.fromisoformat)
        p.add_argument("--to", dest="end", required=True, type=date.fromisoformat)
        p.add_argument("--report", type=Path, help="Raport JSON bez PII")
    return parser.parse_args(argv)


def directories(args):
    if not args.root.is_dir() or args.start > args.end:
        raise ValueError("Niepoprawny katalog lub zakres dat.")
    result = []
    for path in args.root.iterdir():
        if not path.is_dir():
            continue
        try:
            day = date.fromisoformat(path.name)
        except ValueError:
            continue
        if day.isoformat() == path.name and args.start <= day <= args.end:
            result.append(path)
    if not result:
        raise ValueError("Brak dostaw w podanym przedziale.")
    return sorted(result)


def preview(directory):
    try:
        delivery = inspect_delivery(directory)
    except DeliveryError as exc:
        return {"day": directory.name, "status": "failed",
                "error": {"code": exc.code, "message": str(exc), "file": exc.key}}
    files = []
    for item in delivery.files:
        result = validate_records(item.spec, records(item, check_file(item)),
                                  scope=item.scope, day=delivery.day)
        codes = {}
        for reject in result.rejected:
            codes[reject.code] = codes.get(reject.code, 0) + 1
        files.append({"file": item.relative, "table": item.spec.table, "scope_code": item.scope,
                      "rows_read": result.count, "rows_accepted": result.accepted_count,
                      "rows_rejected": len(result.rejected), "reject_codes": codes})
    return {"day": directory.name, "status": "validated", "generator": delivery.generator,
            "generator_version": delivery.version, "seed": delivery.seed, "files": files}


def summary(reports, elapsed):
    """Rozliczenie przebiegu CLI: dostawy, pliki i rekordy per tabela."""
    statuses, files, tables = {}, {}, {}
    for report in reports:
        statuses[report["status"]] = statuses.get(report["status"], 0) + 1
        for item in report.get("files", []):
            state = item.get("status", "validated")
            files[state] = files.get(state, 0) + 1
        for count in report.get("counts", []):
            figures = tables.setdefault(count["table"], [0, 0, 0])
            for j, name in enumerate(("rows_read", "rows_accepted", "rows_rejected")):
                figures[j] += count[name]
    read = sum(f[0] for f in tables.values())
    return {"deliveries": statuses, "files": files,
            "tables": {t: dict(zip(("rows_read", "rows_accepted", "rows_rejected"), f))
                       for t, f in sorted(tables.items())},
            "rows_read": read, "elapsed_s": round(elapsed, 3),
            "rows_per_s": round(read / elapsed, 1) if elapsed and read else None}


def main(argv=None):
    args = _args(argv)
    reports = []
    started = time.perf_counter()
    try:
        paths = directories(args)
        if args.command == "import":
            from etl.staging.importer import connect, import_delivery
            with connect() as conn:
                for path in paths:
                    result = import_delivery(conn, path)
                    reports.append(result)
                    print(path.name, result["status"], result.get("run_ids", {}))
                    if result["status"] == "failed":
                        print("  błąd:", json.dumps(result.get("error"), ensure_ascii=False))
                        break
        else:
            for path in paths:
                result = preview(path)
                reports.append(result)
                print(path.name, result["status"])
    except Exception as exc:  # noqa: BLE001 - raport bez DSN i danych
        # Nie wypisujemy DSN, surowych danych ani komunikatu bazy z wartościami.
        print("Błąd:", type(exc).__name__, getattr(exc, "sqlstate", "") or "")
        if isinstance(exc, ValueError) and str(exc) in (
                "Niepoprawny katalog lub zakres dat.", "Brak dostaw w podanym przedziale."):
            print(str(exc))
        if isinstance(exc, RuntimeError) and str(exc).startswith("Import wymaga"):
            print(str(exc))
        reports.append({"status": "failed", "error": {"type": type(exc).__name__,
                                                        "sqlstate": getattr(exc, "sqlstate", None)}})
    total = summary(reports, time.perf_counter() - started)
    print("Podsumowanie:", json.dumps({k: total[k] for k in ("deliveries", "files", "rows_read",
                                                             "elapsed_s", "rows_per_s")},
                                      ensure_ascii=False))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        # Format GB-14 bez zmian (lista dostaw); podsumowanie w osobnym pliku obok.
        args.report.write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
        side = args.report.with_name(args.report.stem + ".summary.json")
        side.write_text(json.dumps(total, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Raport:", args.report, side)
    return 1 if any(r["status"] == "failed" for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
