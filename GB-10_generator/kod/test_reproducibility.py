#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test powtarzalności GB-10 v1.1: dwa uruchomienia z tym samym seedem muszą dać bajt w bajt te same pliki
(dostawy, testy negatywne, przekazanie, model wewnętrzny, manifesty); inny seed musi dać inne dane.

Użycie: python test_reproducibility.py [--preset sample] [--report reproducibility_report.md]
Kod wyjścia 0 = zaliczony.
"""
import argparse
import hashlib
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_sales  # noqa: E402


def tree(root):
    out = {}
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()
            out[os.path.relpath(p, root).replace(os.sep, "/")] = h
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="sample")
    ap.add_argument("--report", default="reproducibility_report.md")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="gb10_")
    out = {n: os.path.join(tmp, n) for n in ("run1", "run2", "other")}
    try:
        generate_sales.main(["--preset", a.preset, "--out", out["run1"]])
        generate_sales.main(["--preset", a.preset, "--out", out["run2"]])
        generate_sales.main(["--preset", a.preset, "--seed", "999", "--out", out["other"]])
        t1, t2, t3 = tree(out["run1"]), tree(out["run2"]), tree(out["other"])
        same = [k for k in t1 if t2.get(k) == t1[k]]
        diff = [k for k in t1 if t2.get(k) != t1[k]]
        data3 = [k for k in t1 if k.endswith(".csv") and t3.get(k) != t1[k]]
        ok = not diff and set(t1) == set(t2) and len(data3) > 0
        L = ["# Test powtarzalności GB-10 v1.1\n",
             f"Preset: `{a.preset}`. Uruchomienia 1 i 2: te same parametry i seed. Uruchomienie 3: inny seed (kontrola działania seeda).\n",
             f"- Plików w drzewie wyjściowym: **{len(t1)}** (dostawy, testy negatywne, przekazanie, model wewnętrzny, manifesty).",
             f"- Identyczny SHA-256 w uruchomieniach 1 i 2: **{len(same)}/{len(t1)}**.",
             f"- Zbiór ścieżek identyczny: **{'tak' if set(t1) == set(t2) else 'nie'}**.",
             f"- Przy innym seedzie różni się plików CSV: **{len(data3)}**.",
             f"- Wynik: **{'ZALICZONY' if ok else 'NIEZALICZONY'}**.\n"]
        if diff:
            L += ["## Różniące się pliki\n"] + [f"- {k}" for k in diff[:50]]
        open(a.report, "w", encoding="utf-8").write("\n".join(L).rstrip("\n") + "\n")
        print("\n".join(L))
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
