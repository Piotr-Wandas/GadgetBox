#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Testy regresyjne GB-10 (defekty DEF-01..DEF-05 z przeglądu Ownera projektu).

Każdy test generuje próbkę do katalogu tymczasowego, w razie potrzeby celowo psuje dostawę
(i przelicza manifest, żeby błąd nie był maskowany przez T-06), a potem sprawdza, czy walidator
reaguje tak, jak powinien. Użycie: python test_regression.py   (kod wyjścia 0 = wszystkie zaliczone)
"""
import csv
import hashlib
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_sales  # noqa: E402
import verify_contract  # noqa: E402


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


def write(path, header, data):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, header, lineterminator="\n")
        w.writeheader()
        w.writerows(data)


def remanifest(day_dir):
    mp = os.path.join(day_dir, "manifest.json")
    m = json.load(open(mp, encoding="utf-8"))
    for f in m["files"]:
        raw = open(os.path.join(day_dir, f["path"]), "rb").read()
        f["sha256"], f["rows"] = hashlib.sha256(raw).hexdigest(), max(raw.count(b"\n") - 1, 0)
    json.dump(m, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def check(rep, fragment):
    hit = [r for r in rep.rows if fragment in r[1]]
    assert hit, f"brak kontroli zawierającej: {fragment}"
    return all(r[2] for r in hit)


def gen(base, name, *extra):
    out = os.path.join(base, name)
    generate_sales.main(["--preset", "sample", "--out", out, *extra])
    return out


def t_clean(base):
    rep, _ = verify_contract.run(gen(base, "clean"))
    return not rep.failed, f"{len(rep.rows) - len(rep.failed)}/{len(rep.rows)}"


def t_def03(base):
    """Aktualizacja istniejącego zamówienia w późniejszej dostawie, bez ponownego wysłania pozycji."""
    out = gen(base, "def03")
    days = sorted(os.listdir(os.path.join(out, "dostawy")))
    h, first = rows(os.path.join(out, "dostawy", days[0], "shop", "orders.csv"))
    o = next(r for r in first if r["order_number"].startswith("SKL-1"))
    last = os.path.join(out, "dostawy", days[-1])
    h2, cur = rows(os.path.join(last, "shop", "orders.csv"))
    net = int(o["order_net_pln"].replace(".", "")) + 100
    upd = dict(o, order_net_pln=f"{net // 100}.{net % 100:02d}", updated_at=f"{days[-1]}T10:00:00+01:00")
    write(os.path.join(last, "shop", "orders.csv"), h2, cur + [upd])
    remanifest(last)
    rep, st = verify_contract.run(out)
    found = ("shop", "orders.csv", o["order_number"], "RZ-07") in st["observed_set"]
    return found and bool(rep.failed), f"{o['order_number']}: RZ-07 wykryty={found}, walidacja niezaliczona={bool(rep.failed)}"


def t_def04(base):
    """Usunięcie przypadków RZ-02 z control_cases.csv musi oblać walidację."""
    out = gen(base, "def04")
    d0 = os.path.join(out, "dostawy", sorted(os.listdir(os.path.join(out, "dostawy")))[0])
    for src in ("shop", "marketplace"):
        p = os.path.join(d0, src, "control_cases.csv")
        h, data = rows(p)
        write(p, h, [r for r in data if r["expected_code"] != "RZ-02"])
    remanifest(d0)
    rep, _ = verify_contract.run(out)
    ok = not check(rep, "RZ-02: przypadki istnieją")
    return ok and bool(rep.failed), f"kontrola RZ-02 niezaliczona={ok}"


def t_def01_02(base):
    """Zerowa korekta albo korekta bez rabatu koszyka w przekazaniu do GB-12 musi zostać wykryta."""
    out = gen(base, "def01")
    rep, _ = verify_contract.run(out)
    clean = check(rep, "kwota dodatnia") and check(rep, "suma korekt netto")
    p = os.path.join(out, "przekazanie", "GB-12_sprawy_do_wygenerowania.csv")
    h, data = rows(p)
    pcs = [r for r in data if r["case_type"] == "payment_correction"]
    pcs[0]["correction_net_pln"] = "0.00"
    write(p, h, data)
    rep2, _ = verify_contract.run(out)
    caught = not check(rep2, "kwota dodatnia") and not check(rep2, "suma korekt netto")
    return clean and caught, f"czyste dane OK={clean}, zepsuta korekta wykryta={caught} (korekt: {len(pcs)})"


def t_def05(base):
    """Niestandardowy, krótki okres: walidacja w całości zaliczona, jest co najmniej jedna zmiana SCD2."""
    out = gen(base, "def05", "--start", "2026-09-01", "--end", "2026-09-30")
    rep, _ = verify_contract.run(out)
    return not rep.failed and check(rep, "klienci zmieniający segment"), f"{len(rep.rows) - len(rep.failed)}/{len(rep.rows)}"


def t_t06(base):
    """Zmiana pliku bez przeliczenia manifestu: walidator zgłasza T-06."""
    out = gen(base, "t06")
    d = os.path.join(out, "dostawy", sorted(os.listdir(os.path.join(out, "dostawy")))[-1])
    with open(os.path.join(d, "shop", "orders.csv"), "a", encoding="utf-8") as f:
        f.write("\n")
    rep, _ = verify_contract.run(out)
    return bool(rep.failed), "dostawa ze zmienionym plikiem odrzucona"


TESTS = [("dane czyste: wszystkie kontrole zaliczone", t_clean),
         ("DEF-01/02: korekty płatności GB-12 (FR-01, kwoty dodatnie)", t_def01_02),
         ("DEF-03: RZ-07 na stanie skumulowanym po dostawie przyrostowej", t_def03),
         ("DEF-04: RZ-02 bez przypadków kontrolnych = niezaliczone", t_def04),
         ("DEF-05: niestandardowy okres 2026-09-01..2026-09-30", t_def05),
         ("T-06: zmieniony plik bez przeliczenia manifestu", t_t06)]


def main():
    base = tempfile.mkdtemp(prefix="gb10_reg_")
    ok_all = True
    try:
        for name, fn in TESTS:
            try:
                ok, det = fn(base)
            except AssertionError as e:
                ok, det = False, f"wyjątek: {e}"
            ok_all &= ok
            print(("  OK   " if ok else "  BŁĄD ") + f"{name}  → {det}")
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print("Wynik:", "ZALICZONY" if ok_all else "NIEZALICZONY")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
