"""Pomiar wydajności importu GB-16: pełne dostawy generatorów i duże pliki syntetyczne.

Uruchamia publiczne CLI w tym samym procesie, aby zmierzyć szczytową pamięć.
Wymaga konfiguracji libpq z rolą gb_loader (jak `python -m etl import`).

    python -m etl.tests.performance deliveries --root data/gb10_full/dostawy \
        --root data/gb11_full/dostawy --from 2024-12-01 --to 2026-12-01 --out data/perf.json
    python -m etl.tests.performance synthetic --events 1000000 --stock-rows 500000 \
        --warehouses 5 --out data/perf_big.json
"""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path


def peak_rss_mb():
    """Szczytowa pamięć procesu (Windows: PeakWorkingSetSize, Linux: ru_maxrss)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        query = kernel32.K32GetProcessMemoryInfo
        query.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        query.restype = wintypes.BOOL
        if not query(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return None
        return round(counters.PeakWorkingSetSize / 2**20, 1)
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def _import(root, start, end, report):
    from etl.__main__ import main
    began = time.perf_counter()
    code = main(["import", "--root", str(root), "--from", start, "--to", end, "--report", str(report)])
    elapsed = time.perf_counter() - began
    deliveries = json.loads(report.read_text(encoding="utf-8"))
    summary = json.loads(report.with_name(report.stem + ".summary.json").read_text(encoding="utf-8"))
    preflight = sum(d.get("preflight_s", 0) for d in deliveries)
    validate = sum(f.get("validate_s", 0) for d in deliveries for f in d.get("files", []))
    write = sum(f.get("write_s", 0) for d in deliveries for f in d.get("files", []))
    return {"root": str(root), "exit_code": code, "elapsed_s": round(elapsed, 2),
            "preflight_s": round(preflight, 2), "validate_s": round(validate, 2),
            "write_s": round(write, 2), "summary": summary,
            "rows_per_s": round(summary["rows_read"] / elapsed, 1) if elapsed else None}


def deliveries(args):
    results = []
    for index, root in enumerate(args.root):
        report = args.out.with_name(f"{args.out.stem}_{index}_{Path(root).parent.name}.json")
        results.append(_import(Path(root), args.start, args.end, report))
    return {"mode": "deliveries", "runs": results,
            "total_elapsed_s": round(sum(r["elapsed_s"] for r in results), 2),
            "total_rows_read": sum(r["summary"]["rows_read"] for r in results)}


def synthetic(args):
    from etl.tests.fixture_gb16 import write_big_delivery
    with tempfile.TemporaryDirectory(prefix="gb16_perf_", dir=args.workdir) as temp:
        began = time.perf_counter()
        warehouses = tuple(f"W{i}" for i in range(1, args.warehouses + 1))
        directory, rows = write_big_delivery(Path(temp), args.day, args.tag, args.events,
                                             args.stock_rows, warehouses)
        generated = time.perf_counter() - began
        size = sum(p.stat().st_size for p in directory.rglob("*") if p.is_file())
        result = _import(directory.parent, args.day, args.day, args.out.with_name(args.out.stem + "_import.json"))
        result["root"] = "<katalog tymczasowy>"  # bez ścieżki konta użytkownika w raporcie
    return {"mode": "synthetic", "rows": rows, "bytes": size, "generate_s": round(generated, 2),
            "run": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    full = sub.add_parser("deliveries")
    full.add_argument("--root", action="append", required=True)
    full.add_argument("--from", dest="start", required=True)
    full.add_argument("--to", dest="end", required=True)
    full.add_argument("--out", type=Path, required=True)
    big = sub.add_parser("synthetic")
    big.add_argument("--events", type=int, default=1_000_000)
    big.add_argument("--stock-rows", type=int, default=500_000)
    big.add_argument("--warehouses", type=int, default=5)
    big.add_argument("--day", default="2026-12-15")
    big.add_argument("--tag", default="PERF")
    big.add_argument("--workdir", type=Path, default=None)
    big.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = deliveries(args) if args.mode == "deliveries" else synthetic(args)
    result["peak_rss_mb"] = peak_rss_mb()
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, ensure_ascii=False))
    sys.exit(0 if all(r.get("exit_code", 0) == 0 for r in result.get("runs", [result.get("run", {})])) else 1)
