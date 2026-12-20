"""Testy integracyjne GB-14/16 na wydzielonej bazie PostgreSQL 17 (migracje 001–010).

Uruchomienie (konfiguracja libpq konta administracyjnego testowej instancji):

    $env:GB16_INTEGRATION = '1'
    python -m unittest etl.tests.test_integration_gb16 -v

Test tworzy nową bazę gadgetbox_gb16_it_<losowe>, importuje rolą gb_loader
i usuwa bazę na końcu (GB16_KEEP_DB=1 ją zostawia). GB16_EVIDENCE=<plik>
zapisuje wyniki do dowodu odbioru. Bez GB16_INTEGRATION testy są pomijane.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

from etl.config.contracts import resolve
from etl.extract.delivery import inspect_delivery
from etl.tests import dbsetup
from etl.tests.fixture_gb16 import gb11_files, gb12_files, write_big_delivery, write_delivery

ROOT = Path(__file__).resolve().parents[2]
ENABLED = os.environ.get("GB16_INTEGRATION") == "1"
GB10_SAMPLE = ROOT / "GB-10_generator/dane_sample"
GB11_SAMPLE = Path(os.environ.get("GB16_GB11_SAMPLE", ROOT / "GB-11_generator/raporty/przyklad"))
DAY = "2026-10-15"


@unittest.skipUnless(ENABLED, "Ustaw GB16_INTEGRATION=1 i konfigurację libpq bazy testowej.")
class IntegrationGb16(unittest.TestCase):
    evidence = {}

    @classmethod
    def setUpClass(cls):
        cls.db = f"{dbsetup.DISPOSABLE}{uuid.uuid4().hex[:10]}"
        cls.migrations = dbsetup.create(cls.db)
        os.environ["PGDATABASE"] = cls.db
        os.environ["PGOPTIONS"] = "-c role=gb_loader"
        from etl.staging.importer import connect
        cls.connect = staticmethod(connect)
        cls.admin = dbsetup.admin(cls.db)
        cls.conn = connect()
        cls.temp = tempfile.TemporaryDirectory(prefix="gb16_it_")
        cls.root = Path(cls.temp.name)
        cls.baseline = cls.core_mart()
        cls.evidence.update(database=cls.db, migrations=cls.migrations,
                            server=cls.admin.execute("SELECT version()").fetchone()[0])

    @classmethod
    def tearDownClass(cls):
        target = os.environ.get("GB16_EVIDENCE")
        if target:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            Path(target).write_text(json.dumps(cls.evidence, ensure_ascii=False, indent=2,
                                               default=str) + "\n", encoding="utf-8")
        cls.conn.close()
        cls.admin.close()
        cls.temp.cleanup()
        if os.environ.get("GB16_KEEP_DB") != "1":
            dbsetup.drop(cls.db)

    # ------------------------------------------------------------ pomocnicze
    @classmethod
    def core_mart(cls):
        tables = cls.admin.execute(
            """SELECT format('%I.%I', schemaname, tablename) FROM pg_tables
            WHERE schemaname IN ('core','mart') ORDER BY 1""").fetchall()
        return {t: cls.admin.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for (t,) in tables}

    def q(self, sql, args=()):
        return self.admin.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.admin.execute(sql, args).fetchone()[0]

    def deliver(self, name, generator, files, day=DAY, **kwargs):
        return write_delivery(self.root / name, day, generator, files, **kwargs)

    def run_import(self, directory, conn=None, **kwargs):
        from etl.staging.importer import import_delivery
        return import_delivery(conn or self.conn, directory, **kwargs)

    def assert_balanced(self, report):
        """Rejestr = raport, odczytane = przyjęte + odrzucone, zapis = staging."""
        for count in report["counts"]:
            row = self.q("""SELECT rows_read, rows_accepted, rows_rejected FROM staging.load_count
                         WHERE run_id=%s AND step='import' AND table_name=%s""",
                         (count["run_id"], count["table"]))[0]
            self.assertEqual(row, (count["rows_read"], count["rows_accepted"], count["rows_rejected"]))
            self.assertEqual(row[0], row[1] + row[2])
        for item in report["files"]:
            if item["status"] != "loaded":
                continue
            staged = self.one(f"SELECT count(*) FROM staging.{item['table']} WHERE load_file_id=%s",
                              (item["load_file_id"],))
            rejected = self.one("SELECT count(*) FROM staging.reject_log WHERE load_file_id=%s",
                                (item["load_file_id"],))
            self.assertEqual((staged, rejected), (item["rows_accepted"], item["rows_rejected"]))
            self.assertEqual(item["rows_read"], item["manifest_rows"])
            # Pochodzenie: run_id wiersza = run_id pliku, row_no 1..n bez luk wśród przyjętych.
            bad = self.one(
                f"""SELECT count(*) FROM staging.{item['table']} s JOIN staging.load_file f
                USING (load_file_id) WHERE s.load_file_id=%s AND s.run_id<>f.run_id""",
                (item["load_file_id"],))
            self.assertEqual(bad, 0)

    def control_cases(self, run_ids):
        """control_cases.csv kontra reject_log: T wykryte, B/RZ nie odrzucone technicznie."""
        cases = self.q("""SELECT source_system, file_name, record_key, expected_code
                       FROM staging.control_case WHERE run_id = ANY(%s)""", (list(run_ids),))
        result = {"cases": len(cases), "t_detected": [], "t_missing": [], "b_rz_kept": [],
                  "b_rz_rejected": []}
        for source, file_name, key, expected in cases:
            spec = (resolve(f"{source}/{file_name}") or (None,))[0]
            table = spec.table if spec else None
            found = self.q("""SELECT reason_code, reason_text FROM staging.reject_log
                           WHERE run_id = ANY(%s) AND source_system=%s AND table_name=%s
                           AND record_key=%s AND step='import'""",
                           (list(run_ids), source, table, key))
            entry = {"source": source, "file": file_name, "expected": expected,
                     "found": sorted({c for c, _ in found})}
            if expected.startswith("T-"):
                bucket = "t_detected" if any(c == expected for c, _ in found) else "t_missing"
            else:
                bucket = "b_rz_rejected" if found else "b_rz_kept"
                if found:
                    entry["reason"] = sorted({t.split(": ", 1)[-1] for _, t in found})
            result[bucket].append(entry)
        return result

    # ------------------------------------------------------------ testy
    def test_01_gb10_sample_regression(self):
        """C: import trzech dostaw GB-10 v1.3.0 (regresja GB-14) z rozliczeniem."""
        reports = [self.run_import(d) for d in sorted((GB10_SAMPLE / "dostawy").iterdir())]
        self.assertEqual([r["status"] for r in reports], ["succeeded"] * 3)
        for r in reports:
            self.assert_balanced(r)
        totals = [sum(c[k] for r in reports for c in r["counts"])
                  for k in ("rows_read", "rows_accepted", "rows_rejected")]
        # Wynik GB-14 na tej samej próbce po pominięciu identycznych plików.
        self.assertEqual(totals[0], totals[1] + totals[2])
        skipped = [f for f in reports[2]["files"] if f["status"] == "skipped_file"]
        self.assertTrue(skipped and all(f["different_occurrence"] for f in skipped))
        runs = {run for r in reports for run in r["run_ids"].values()}
        controls = self.control_cases(runs)
        self.assertEqual(controls["t_missing"], [])
        # Znana wada danych GB-10 (review PR #9, P1-3): B/RZ marketplace bez customer_ref.
        for item in controls["b_rz_rejected"]:
            self.assertEqual((item["source"], item["file"], item["found"]),
                             ("marketplace", "orders.csv", ["T-03"]), item)
            self.assertEqual(item["reason"], ["Puste wymagane pole: customer_ref."])
        self.evidence["gb10_sample"] = {
            "rows_read_accepted_rejected": totals,
            "skipped_identical_files_2026_12_01": len(skipped),
            "control_cases": {k: (len(v) if isinstance(v, list) else v) for k, v in controls.items()},
            "b_rz_rejected_by_gb10_defect": controls["b_rz_rejected"],
            "run_ids": [r["run_ids"] for r in reports]}

    @unittest.skipUnless(GB11_SAMPLE.is_dir(), "Brak próbki GB-11 (PR #10).")
    def test_02_gb11_sample_delivery(self):
        """B/G: rzeczywiste dostawy przykładowe GB-11: scope_code, liczności, przypadki kontrolne."""
        reports = [self.run_import(d) for d in sorted(GB11_SAMPLE.iterdir())]
        self.assertEqual([r["status"] for r in reports], ["succeeded", "succeeded"])
        for r in reports:
            self.assert_balanced(r)
            self.assertEqual(r["generator"], "GB-11")
        first = reports[0]
        stock = [f for f in first["files"] if f["table"] == "erp_stock"]
        self.assertEqual(sorted(f["scope_code"] for f in stock), ["W1", "W2", "W3"])
        scopes = self.q("""SELECT scope_code, row_count FROM staging.load_file
                        WHERE delivery_id=%s AND file_name LIKE 'erp/stock_%%' ORDER BY 1""",
                        (first["delivery_id"],))
        self.assertEqual([s for s, _ in scopes], ["W1", "W2", "W3"])
        count = next(c for c in first["counts"] if c["table"] == "erp_stock")
        self.assertEqual(count["rows_read"], sum(f["rows_read"] for f in stock))
        # Wiersz stanu ma kod magazynu zgodny z load_file.scope_code.
        self.assertEqual(self.one(
            """SELECT count(*) FROM staging.erp_stock s JOIN staging.load_file f USING (load_file_id)
            WHERE f.delivery_id=%s AND s.warehouse_code<>f.scope_code""", (first["delivery_id"],)), 0)
        runs = {run for r in reports for run in r["run_ids"].values()}
        controls = self.control_cases(runs)
        self.assertEqual(controls["t_missing"], [])
        self.assertEqual(len(controls["t_detected"]), 3)
        self.assertEqual(controls["b_rz_rejected"], [])
        # Pusty plik JSONL z manifestu: zarejestrowany plik z 0 wierszy, nie brak dostawy.
        empty = next(f for f in first["files"] if f["file"] == "carrier/shipment_status.jsonl")
        self.assertEqual((empty["status"], empty["rows_read"]), ("loaded", 0))
        # Wierność danych: JSON boolean -> 'true'/'false', kwota tekstowa bez zmian, null -> NULL.
        flags = self.q("""SELECT DISTINCT has_consent FROM staging.web_sessions
                       WHERE run_id=%s ORDER BY 1""", (first["run_ids"]["web"],))
        self.assertEqual(flags, [("false",), ("true",)])
        self.assertGreater(self.one("""SELECT count(*) FROM staging.web_sessions
                                    WHERE run_id=%s AND utm_source IS NULL""", (first["run_ids"]["web"],)), 0)
        cost = self.one("""SELECT cost_net_pln FROM staging.carrier_shipment_status
                        WHERE run_id=%s AND row_no=1""", (reports[1]["run_ids"]["carrier"],))
        self.assertEqual(cost, "8.30")
        self.evidence["gb11_sample"] = {
            "run_ids": [r["run_ids"] for r in reports],
            "counts": [r["counts"] for r in reports], "control_cases": controls}

    def test_03_all_gb16_sources_fixture(self):
        """B: wszystkie 18 tabel GB-16, metadane pochodzenia, NULL kontra zero."""
        r11 = self.run_import(self.deliver("all11", "GB-11", gb11_files("ALL", DAY)))
        r12 = self.run_import(self.deliver("all12", "GB-12", gb12_files("ALL", DAY)))
        self.assertEqual((r11["status"], r12["status"]), ("succeeded", "succeeded"))
        self.assert_balanced(r11)
        self.assert_balanced(r12)
        tables = {c["table"] for c in r11["counts"] + r12["counts"]} - {"control_case"}
        self.assertEqual(len(tables), 18)
        for r in (r11, r12):
            self.assertEqual(sorted(r["run_ids"]), r["sources"])
            first_run = r["run_ids"][sorted(r["run_ids"])[0]]
            self.assertEqual(self.one("SELECT run_id FROM staging.delivery WHERE delivery_id=%s",
                                      (r["delivery_id"],)), first_run)
            files = self.q("""SELECT source_system, run_id FROM staging.load_file
                           WHERE delivery_id=%s""", (r["delivery_id"],))
            self.assertTrue(all(r["run_ids"][s] == run for s, run in files))
            statuses = self.q("SELECT DISTINCT status FROM staging.load_run WHERE run_id = ANY(%s)",
                              (list(r["run_ids"].values()),))
            self.assertEqual(statuses, [("succeeded",)])
        self.assertEqual(r12["sources_not_delivered"], [])
        self.assertIn("erp", r11["sources"])
        # NULL, zero i brak klucza w JSON: '0', '0.00' i NULL pozostają rozróżnione.
        self.assertEqual(self.q("SELECT item_count, order_number FROM staging.web_carts WHERE cart_id='C-ALL-1'"),
                         [("0", None)])
        self.assertEqual(self.q("SELECT cost_net_pln FROM staging.ads_campaign_costs WHERE campaign_code='K-ALL'"),
                         [("0.00",)])
        self.assertEqual(self.q("""SELECT cost_net_pln, delivered_at, shipped_at FROM staging.carrier_shipment_status
                             WHERE shipment_id='P-ALL-2'"""), [(None, None, None)])
        # Polskie znaki, cytowanie i dane osobowe pozostają w staging (ADR-006).
        self.assertEqual(self.one("SELECT campaign_name FROM staging.ads_campaigns WHERE campaign_code='K-ALL'"),
                         'Jesień, "wyprzedaż"')
        self.assertEqual(self.one("""SELECT contact_name FROM staging.rma_cases
                                  WHERE case_number='RMA-ALL-1' AND channel_code='SHOP'"""), "Zażółć Gęślą")
        # Zgoda analityczna zachowana na sesji i zdarzeniu.
        self.assertEqual(self.q("""SELECT has_consent, count(*) FROM staging.web_events
                             WHERE event_id LIKE 'E-ALL-%%' GROUP BY 1 ORDER BY 1"""),
                         [("false", 1), ("true", 2)])
        # Pusty kanał planu jako NULL (plan całej firmy).
        self.assertEqual(self.q("""SELECT channel_code FROM staging.plan_sales_plan
                             WHERE plan_version='budzet-ALL' ORDER BY row_no"""), [("SHOP",), (None,)])
        self.evidence["all_sources_fixture"] = {"gb11": r11["counts"], "gb12": r12["counts"]}

    def test_04_technical_rejects(self):
        """A/D/G: kody T-02–T-05 w reject_log z kluczem, numerem wiersza i plikiem."""
        files = gb11_files("REJ", DAY)
        files["web/events.jsonl"] += [
            '{"event_id": "E-REJ-bad", ',
            {"event_id": "E-REJ-5", "session_id": "S-REJ-1", "event_at": f"{DAY}T10:00:00+02:00",
             "has_consent": True},
            {"event_id": "E-REJ-6", "session_id": "S-REJ-1", "event_type": "refund",
             "event_at": f"{DAY}T10:00:00+02:00", "has_consent": True},
            {"event_id": "E-REJ-7", "session_id": "S-REJ-1", "event_type": "checkout",
             "event_at": f"{DAY}T10:00:00+02:00", "has_consent": "tak"},
        ]
        files["erp/shipment_lines.csv"] += [{"shipment_id": "P-REJ-1", "line_no": "01", "quantity": "9"}]
        files["erp/stock_W2.csv"].append({**files["erp/stock_W2.csv"][0], "sku_code": "SKU-REJ-C",
                                          "warehouse_code": "W9"})
        files["carrier/shipment_status.jsonl"].append(
            {**files["carrier/shipment_status.jsonl"][0], "response_at": f"{DAY}T20:00:00+02:60"})
        report = self.run_import(self.deliver("rej", "GB-11", files))
        self.assertEqual(report["status"], "succeeded")
        self.assert_balanced(report)
        rows = self.q("""SELECT table_name, record_key, reason_code, reason_text FROM staging.reject_log
                      WHERE run_id = ANY(%s) ORDER BY table_name, reject_id""",
                      (list(report["run_ids"].values()),))
        got = sorted((t, k, c) for t, k, c, _ in rows)
        self.assertEqual(got, sorted([
            # Klucz źródłowy jest surowy (jak w control_cases), także z błędnym przesunięciem.
            ("carrier_shipment_status", f"P-REJ-1|{DAY}T20:00:00+02:60", "T-02"),
            ("erp_shipment_lines", "P-REJ-1|01", "T-04"),
            ("erp_shipment_lines", "P-REJ-1|1", "T-04"),
            ("erp_stock", f"{DAY}|W9|SKU-REJ-C", "T-05"),
            ("web_events", "E-REJ-5", "T-03"),
            ("web_events", "E-REJ-6", "T-05"),
            ("web_events", "E-REJ-7", "T-02"),
            ("web_events", "row:4", "T-02"),
        ]))
        self.assertTrue(all(text.startswith("wiersz ") for *_, text in rows))
        self.assertTrue(all(row[3] for row in rows))
        # Odrzucone rekordy nie trafiły do staging; poprawne tak.
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-REJ-%%'"), 3)
        self.assertEqual(self.one("SELECT count(*) FROM staging.erp_shipment_lines WHERE shipment_id='P-REJ-1'"), 0)
        self.assertEqual(self.one("SELECT count(*) FROM staging.erp_stock WHERE warehouse_code='W9'"), 0)
        self.evidence["technical_rejects"] = got

    def test_05_idempotence(self):
        """E: manifest, plik, różne dni, puste pliki, wiele plików stanów."""
        first = self.deliver("idem1", "GB-11", gb11_files("IDM", DAY))
        r1 = self.run_import(first)
        self.assertEqual(r1["status"], "succeeded")
        before = self.one("SELECT count(*) FROM staging.erp_stock")
        # 1. Ponowny import ukończonego manifestu: no-op.
        r2 = self.run_import(first)
        self.assertEqual((r2["status"], r2["delivery_id"]), ("skipped_manifest", r1["delivery_id"]))
        self.assertEqual(self.one("SELECT count(*) FROM staging.erp_stock"), before)
        # 7. Wiele plików stanów jednej dostawy: trzy load_file, jedna pozycja load_count.
        stock = self.q("""SELECT scope_code FROM staging.load_file WHERE delivery_id=%s
                       AND file_name LIKE 'erp/stock_%%' ORDER BY 1""", (r1["delivery_id"],))
        self.assertEqual(stock, [("W1",), ("W2",), ("W3",)])
        self.assertEqual(self.q("""SELECT rows_read, rows_accepted, rows_rejected FROM staging.load_count
                             WHERE run_id=%s AND table_name='erp_stock'""", (r1["run_ids"]["erp"],)),
                         [(6, 6, 0)])
        # 2/4/5. Ten sam plik (ta sama treść) w innej dostawie i innym dniu.
        files = gb11_files("IDM2", "2026-10-16")
        same = gb11_files("IDM", DAY)
        files["erp/warehouses.csv"] = same["erp/warehouses.csv"]
        files["ads/campaigns.csv"] = same["ads/campaigns.csv"]
        # 6. Poprawne puste pliki o identycznym hashu w dwóch dostawach.
        files["erp/item_units.csv"] = []
        second = self.run_import(self.deliver("idem2", "GB-11", files, day="2026-10-16"))
        self.assertEqual(second["status"], "succeeded")
        skipped = {f["file"]: f for f in second["files"] if f["status"] == "skipped_file"}
        self.assertEqual(sorted(skipped), ["ads/campaigns.csv", "erp/warehouses.csv"])
        self.assertTrue(all(f["different_occurrence"] and f["previous_day"] == DAY
                            for f in skipped.values()))
        self.assertTrue(second["completeness_requires_review"])
        files3 = gb11_files("IDM3", "2026-10-17")
        files3["erp/item_units.csv"] = []
        third = self.run_import(self.deliver("idem3", "GB-11", files3, day="2026-10-17"))
        empty = next(f for f in third["files"] if f["file"] == "erp/item_units.csv")
        self.assertEqual((empty["status"], empty["previous_day"]), ("skipped_file", "2026-10-16"))
        # Pominięcie zostawia jawne 0/0/0 w load_count dla tabeli z manifestu.
        self.assertEqual(self.q("""SELECT rows_read, rows_accepted, rows_rejected FROM staging.load_count
                             WHERE run_id=%s AND table_name='erp_item_units'""", (third["run_ids"]["erp"],)),
                         [(0, 0, 0)])
        # 3. Ponowny import po awarii: patrz test_06 i test_08.
        # Ograniczenie modelu: wystąpienie pominiętego pliku nie ma trwałego wiersza.
        occurrences = self.one("""SELECT count(*) FROM staging.load_file
                               WHERE file_name='erp/item_units.csv' AND data_date='2026-10-17'""")
        self.assertEqual(occurrences, 0)
        # Przebieg źródła, którego wszystkie pliki pominięto (carrier), a które nie jest
        # pierwszym źródłem dostawy (ads), nie ma trwałego powiązania z dostawą.
        only = {"ads/campaign_costs.csv": gb11_files("IDM4", DAY)["ads/campaign_costs.csv"],
                "carrier/carriers.csv": gb11_files("IDM", DAY)["carrier/carriers.csv"]}
        orphan = self.run_import(self.deliver("idem4", "GB-11", only, day="2026-10-18"))
        self.assertEqual(orphan["status"], "succeeded")
        run = orphan["run_ids"]["carrier"]
        linked = self.one("""SELECT count(*) FROM staging.load_file WHERE run_id=%s""", (run,))
        linked_delivery = self.one("SELECT count(*) FROM staging.delivery WHERE run_id=%s", (run,))
        self.assertEqual((linked, linked_delivery), (0, 0))
        self.evidence["idempotence"] = {
            "repeat_manifest": r2["status"], "stock_files": [s for (s,) in stock],
            "skipped_other_day": {k: {x: v[x] for x in ("previous_day", "previous_file_id")}
                                  for k, v in skipped.items()},
            "empty_identical_hash_skipped": empty["status"],
            "limitation_occurrence_rows_for_skipped_file": occurrences,
            "limitation_unlinked_run": {"run_id": run, "load_files": linked,
                                        "delivery_rows": linked_delivery}}

    def test_06_rollback_multisource_and_retry(self):
        """E: kontrolowana awaria po zapisie części plików wieloźródłowego manifestu."""
        directory = self.deliver("rb", "GB-11", gb11_files("RB", DAY))
        delivery = inspect_delivery(directory)
        failed = self.run_import(directory, _fail_after_files=8)
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(any(f["status"] == "rolled_back" for f in failed["files"]))
        self.assertEqual(self.one("SELECT count(*) FROM staging.delivery WHERE manifest_hash=%s",
                                  (delivery.digest,)), 0)
        hashes = [f.digest for f in delivery.files]
        self.assertEqual(self.one("SELECT count(*) FROM staging.load_file WHERE file_hash = ANY(%s)",
                                  (hashes,)), 0)
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-RB-%%'"), 0)
        runs = list(failed["run_ids"].values())
        self.assertEqual(len(runs), 4)
        self.assertEqual(self.q("""SELECT DISTINCT status, finished_at IS NOT NULL FROM staging.load_run
                             WHERE run_id = ANY(%s)""", (runs,)), [("failed", True)])
        self.assertEqual(self.one("SELECT count(*) FROM staging.load_count WHERE run_id = ANY(%s)", (runs,)), 0)
        retry = self.run_import(directory)
        self.assertEqual(retry["status"], "succeeded")
        self.assert_balanced(retry)
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-RB-%%'"), 3)
        self.evidence["rollback"] = {"failed_runs": runs, "retry_runs": retry["run_ids"]}

    def test_07_critical_errors_diagnostics(self):
        """D: T-01/T-06/T-07 i błędy bez kodu: failed, diagnostyka, bez fikcyjnej dostawy."""
        results = {}
        cases = {}
        files = gb11_files("T01", DAY)
        cases["T-01"] = self.deliver("t01", "GB-11", files, headers={"erp/warehouses.csv": ["warehouse_code"]})
        d = self.deliver("t06m", "GB-11", gb11_files("T06M", DAY))
        (d / "web/carts.jsonl").unlink()
        cases["T-06 brak pliku"] = d
        cases["T-06 hash"] = self.deliver("t06h", "GB-11", gb11_files("T06H", DAY),
                                          manifest_patch=lambda m: m["files"][0].update(sha256="a" * 64))
        cases["T-06 liczność"] = self.deliver("t06c", "GB-11", gb11_files("T06C", DAY),
                                              manifest_patch=lambda m: m["files"][0].update(rows=99))
        cases["T-07"] = self.deliver("t07", "GB-11", gb11_files("T07", DAY), synthetic=False)
        d = self.deliver("t07m", "GB-11", gb11_files("T07M", DAY))
        (d / "manifest.json").unlink()
        cases["T-07 brak manifestu"] = d
        cases["bez kodu: generator"] = self.deliver("own", "GB-12", gb11_files("OWN", DAY))
        cases["bez kodu: ścieżka"] = self.deliver(
            "esc", "GB-11", gb11_files("ESC", DAY),
            manifest_patch=lambda m: m["files"][0].update(path="../../outside.csv"))
        for code in ("T-01", "T-06", "T-07"):
            case = next((GB10_SAMPLE / "testy_negatywne").glob(code + "_*"))
            cases[f"GB-10 {code}"] = next((case / "dostawy").iterdir())
        deliveries = self.one("SELECT count(*) FROM staging.delivery")
        for name, directory in cases.items():
            report = self.run_import(directory)
            self.assertEqual(report["status"], "failed", name)
            self.assertTrue(report["diagnostics_saved"], name)
            code = report["error"]["code"]
            expected = name.split()[0] if name[0] == "T" else (name.split()[1] if name.startswith("GB-10") else None)
            self.assertEqual(code, expected, name)
            runs = list(report["run_ids"].values())
            logged = self.q("""SELECT reason_code, load_file_id, record_key FROM staging.reject_log
                            WHERE run_id = ANY(%s)""", (runs,))
            self.assertEqual([c for c, *_ in logged], [code] if code else [], name)
            self.assertTrue(all(f is None for _, f, _ in logged))
            self.assertEqual(self.q("SELECT DISTINCT status FROM staging.load_run WHERE run_id = ANY(%s)",
                                    (runs,)), [("failed",)])
            results[name] = {"code": code, "runs": runs, "logged": logged}
        self.assertEqual(self.one("SELECT count(*) FROM staging.delivery"), deliveries)
        self.evidence["critical_errors"] = results

    def test_08_connection_loss_and_orphan_recovery(self):
        """E: zerwanie połączenia w transakcji danych; przebieg running zamknięty przy ponowieniu."""
        directory = self.deliver("lost", "GB-11", gb11_files("LOST", DAY))
        conn = self.connect()
        pid = conn.info.backend_pid

        def kill(index, _conn):
            if index == 6:
                self.admin.execute("SELECT pg_terminate_backend(%s)", (pid,))

        report = self.run_import(directory, conn=conn, _after_file=kill)
        conn.close()
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["diagnostics_saved"])
        runs = list(report["run_ids"].values())
        self.assertEqual(self.q("SELECT DISTINCT status FROM staging.load_run WHERE run_id = ANY(%s)", (runs,)),
                         [("running",)])
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-LOST-%%'"), 0)
        with self.connect() as fresh:
            retry = self.run_import(directory, conn=fresh)
        self.assertEqual(retry["status"], "succeeded")
        self.assertEqual(sorted(o["run_id"] for o in retry["recovered_orphan_runs"]), sorted(runs))
        self.assertEqual(self.q("SELECT DISTINCT status FROM staging.load_run WHERE run_id = ANY(%s)", (runs,)),
                         [("failed",)])
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-LOST-%%'"), 3)
        self.evidence["connection_loss"] = {"orphan_runs": runs, "retry": retry["run_ids"]}

    def test_09_process_kill_during_copy(self):
        """E: fizyczne przerwanie procesu importu w trakcie COPY i ponowienie."""
        directory, rows = write_big_delivery(self.root / "kill", DAY, "KILL", events=150_000,
                                             stock_rows=60_000, warehouses=("W1", "W2", "W3"))
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        cmd = [sys.executable, "-m", "etl", "import", "--root", str(directory.parent),
               "--from", DAY, "--to", DAY]
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        locked = None
        deadline = time.time() + 120
        while time.time() < deadline and proc.poll() is None:
            locked = self.one(
                """SELECT max(l.pid) FROM pg_locks l JOIN pg_class c ON c.oid=l.relation
                JOIN pg_stat_activity a ON a.pid=l.pid
                WHERE c.relname IN ('erp_stock','web_events') AND l.mode='RowExclusiveLock'
                AND a.datname=current_database() AND a.pid<>pg_backend_pid()""")
            if locked:
                break
            time.sleep(0.05)
        self.assertTrue(locked, "Import nie doszedł do zapisu danych przed zakończeniem.")
        proc.kill()
        proc.wait(30)
        # Serwer kończy backend zabitego klienta i wycofuje jego transakcję.
        for _ in range(600):
            if not self.one("SELECT count(*) FROM pg_stat_activity WHERE pid=%s", (locked,)):
                break
            time.sleep(0.1)
        running = self.q("SELECT run_id FROM staging.load_run WHERE status='running'")
        self.assertTrue(running)
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-KILL-%%'"), 0)
        self.assertEqual(self.one("SELECT count(*) FROM staging.erp_stock WHERE sku_code LIKE 'SKU-0%%' "
                                  "AND snapshot_date=%s", (DAY,)), 0)
        result = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True,
                                encoding="utf-8", timeout=600)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.q("SELECT run_id FROM staging.load_run WHERE status='running'"), [])
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-KILL-%%'"),
                         rows["web/events.jsonl"])
        self.assertEqual(self.one("""SELECT status FROM staging.load_run WHERE run_id=%s""", (running[0][0],)),
                         "failed")
        self.evidence["process_kill"] = {"orphan_runs": [r for (r,) in running], "rows": rows}

    def test_10_parallel_same_delivery(self):
        """E: dwa równoległe importy tej samej dostawy: jeden zapis, jeden no-op."""
        directory = self.deliver("par", "GB-11", gb11_files("PAR", DAY))
        barrier = threading.Barrier(2)
        results = []

        def worker():
            conn = self.connect()
            try:
                barrier.wait()
                results.append(self.run_import(directory, conn=conn))
            finally:
                conn.close()

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(120)
        self.assertEqual(sorted(r["status"] for r in results), ["skipped_manifest", "succeeded"])
        self.assertEqual(self.one("SELECT count(*) FROM staging.web_events WHERE event_id LIKE 'E-PAR-%%'"), 3)
        digest = inspect_delivery(directory).digest
        self.assertEqual(self.one("SELECT count(*) FROM staging.delivery WHERE manifest_hash=%s",
                                  (digest,)), 1)
        self.evidence["parallel"] = [r["status"] for r in results]

    def test_11_permissions(self):
        """B: gb_loader zapisuje tylko staging; nie zmienia ani nie usuwa wczytanych wierszy."""
        import psycopg
        denied = {}
        for name, sql in {
            "UPDATE staging": "UPDATE staging.web_events SET has_consent='true'",
            "DELETE staging": "DELETE FROM staging.web_events",
            "TRUNCATE staging": "TRUNCATE staging.web_events",
            "INSERT core": "INSERT INTO core.channel (channel_code) VALUES ('X')",
            "SELECT core": "SELECT count(*) FROM core.sales_order",
            "SELECT mart": "SELECT count(*) FROM mart.fact_sales_line",
            "UPDATE load_file": "UPDATE staging.load_file SET row_count=0",
            "DDL staging": "CREATE TABLE staging.gb16_x (a int)",
        }.items():
            with self.assertRaises(psycopg.errors.InsufficientPrivilege, msg=name):
                self.conn.execute(sql)
            denied[name] = "InsufficientPrivilege"
        self.assertEqual(self.conn.execute("SELECT current_user").fetchone()[0], "gb_loader")
        with dbsetup.admin(self.db) as reader:
            reader.execute("SET ROLE gb_reader")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                reader.execute("SELECT count(*) FROM staging.web_events")
        denied["gb_reader SELECT staging"] = "InsufficientPrivilege"
        self.evidence["permissions"] = denied

    def test_99_core_and_mart_untouched(self):
        """AC1: import nie zasila core ani mart."""
        self.assertEqual(self.core_mart(), self.baseline)
        self.evidence["core_mart_rows_unchanged"] = True


if __name__ == "__main__":
    unittest.main()
