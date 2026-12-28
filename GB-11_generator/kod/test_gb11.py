"""Regresja na wejściu sample GB-10 z repozytorium."""

import contextlib
import csv
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from audit import carrier_cost, on_time
from common import Input, sha
from generate import generate, receipt_price
from verify import verify


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.out = cls.root / "pierwszy"
        cls.src = Input(Path(__file__).resolve().parents[2] / "GB-10_generator/dane_sample")
        generate(cls.src, cls.out, 20261201, 20000)
        with contextlib.redirect_stdout(io.StringIO()):
            verify(cls.src, cls.out, False)
        cls.summary = json.loads((cls.out / "raport.json").read_bytes())
        cls.first = cls.out / "dostawy" / cls.src.start

    def test_repeat(self):
        second = self.root / "drugi"
        generate(self.src, second, 20261201, 20000)

        def hashes(root):
            return {p.relative_to(root): sha(p) for p in (root / "dostawy").rglob("*") if p.is_file()}

        self.assertEqual(hashes(self.out), hashes(second))

    def test_zero_and_missing(self):
        with (self.first / "erp/stock_W1.csv").open(encoding="utf-8") as f:
            stock = {r["sku_code"]: r["qty_physical"] for r in csv.DictReader(f)}
        self.assertEqual(stock[self.summary["zero"][2]], "0")
        self.assertNotIn(self.summary["absent"][2], stock)

    def test_order_and_cost(self):
        self.assertEqual(self.summary["example"]["order_number"], "SKL-000123")
        self.assertEqual(self.summary["example"]["sku"], ["SKU-A", "SKU-B"])
        self.assertEqual(len(self.summary["excluded_from_receipts"]), 6)
        with (self.out / "dostawy/2026-10-15/erp/goods_receipts.csv").open(encoding="utf-8") as f:
            receipt = next(r for r in csv.DictReader(f) if r["receipt_id"] == "PZ-1015-A")
        self.assertEqual((receipt["quantity"], receipt["unit_cost_pln"]), ("10", "34.00"))

    def test_no_overwrite(self):
        with self.assertRaisesRegex(ValueError, "Katalog istnieje"):
            generate(self.src, self.out, 20261201, 20000)

    def test_sha_mismatch(self):
        path = self.first / "web/events.jsonl"
        with patch("verify.sha", side_effect=lambda p: "zmiana" if p == path else sha(p)):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                verify(self.src, self.out, False)

    def test_invalid_funnel_even_when_hash_matches(self):
        path = self.first / "web/events.jsonl"
        manifest = self.first / "manifest.json"
        old = path.read_bytes()
        meta = manifest.read_bytes()
        try:
            path.write_bytes(old.replace(b'"purchase"', b'"checkout"', 1))
            manifest.write_bytes(meta.replace(sha_bytes(old), sha(path).encode()))
            with self.assertRaises(ValueError):
                verify(self.src, self.out, False)
        finally:
            path.write_bytes(old)
            manifest.write_bytes(meta)

    def test_controls(self):
        self.assertEqual(
            {r["expected_code"] for r in self.summary["controls"]},
            set(
                "B-04 B-05 B-08 B-09 B-13 B-14 B-15 RZ-01 RZ-03 RZ-05 RZ-06 RZ-08 RZ-09 T-02 T-03 T-04 T-05".split()
            ),
        )
        self.assertEqual(self.summary["negative_deliveries"], ["T-01", "T-06", "T-07"])
        self.assertEqual({r["source"] for r in self.summary["rz02_gb10"]}, {"shop", "marketplace"})
        self.assertTrue(all(r["sku"] in self.src.missing for r in self.summary["rz02_gb10"]))
        self.assertGreater(self.summary["checks"]["no_consent"], 0)
        self.assertGreaterEqual(self.summary["valid_events"], 20000)

    def damaged_input(self, mutate):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name) / "gb10"
            shutil.copytree(Path(__file__).resolve().parents[2] / "GB-10_generator/dane_sample", folder)
            path = folder / "przekazanie/GB-11_zamowienia_do_paczek.csv"
            with path.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual((rows[0]["order_number"], rows[0]["line_no"]), ("SKL-100001", "1"))
            mutate(rows)
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "Przekazanie GB-11"):
                Input(folder)

    def test_missing_first_line(self):
        self.damaged_input(lambda rows: rows.pop(0))

    def test_inconsistent_method(self):
        self.damaged_input(lambda rows: rows[0].update(delivery_method="parcel_locker"))

    def test_payment_and_shipping_times(self):
        self.damaged_input(lambda rows: rows[0].update(paid_at="", shipped_at="", delivered_at=""))

    @contextlib.contextmanager
    def changed(self, day, name, mutate):
        folder = self.out / "dostawy" / day
        path, manifest = folder / name, folder / "manifest.json"
        old, meta = path.read_bytes(), manifest.read_bytes()
        try:
            new = mutate(old)
            self.assertNotEqual(old, new)
            path.write_bytes(new)
            manifest.write_bytes(meta.replace(sha_bytes(old), sha_bytes(new)))
            self.assertIn(sha_bytes(new), manifest.read_bytes())
            yield
        finally:
            path.write_bytes(old)
            manifest.write_bytes(meta)

    def test_negative_cost_qa(self):
        def mutate(data):
            rows = [json.loads(x) for x in data.splitlines()]
            r = next(r for r in rows if r["shipment_id"] == "P-2026-08-03-1")
            self.assertEqual(r["cost_net_pln"], "20.12")
            r["cost_net_pln"] = "-99.99"
            return ("\n".join(map(json.dumps, rows)) + "\n").encode()

        with self.changed("2026-08-04", "carrier/shipment_status.jsonl", mutate):
            with self.assertRaisesRegex(ValueError, "numeric"):
                verify(self.src, self.out, False)

    def test_money_domain(self):
        for value in (
            "-99.99",
            "-0.00",
            "12",
            "1,00",
            "1.0",
            "0.000",
            1,
            2.50,
            False,
            "1000000000000.00",
            " 1.00",
            "1e2",
            "NaN",
            "",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                carrier_cost(value)
        self.assertEqual(carrier_cost("999999999999.99"), 99999999999999)
        self.assertEqual(carrier_cost("0.00"), 0)
        self.assertIsNone(carrier_cost(None))
        with self.assertRaises(ValueError):
            carrier_cost(None, billed=True)

    def test_balance_plus_1000(self):
        with self.changed(
            "2026-10-29",
            "erp/stock_W1.csv",
            lambda b: b.replace(b"GLO-AUR-00117-GRY,65,0,65,0", b"GLO-AUR-00117-GRY,1065,0,1065,0"),
        ):
            with self.assertRaisesRegex(ValueError, "Bilans"):
                verify(self.src, self.out, False)

    def test_bundle_components_and_opening(self):
        def mutate(b):
            rows = list(csv.reader(io.StringIO(b.decode())))
            row = next(r for r in rows if r[2] in self.src.bundles)
            for i in [3, 5]:
                row[i] = str(int(row[i]) + 1)
            f = io.StringIO()
            csv.writer(f, lineterminator="\n").writerows(rows)
            return f.getvalue().encode()

        with self.changed(self.src.start, "erp/stock_W1.csv", mutate):
            with self.assertRaisesRegex(ValueError, "Bilans"):
                verify(self.src, self.out, False)
        self.assertEqual(self.summary["stock_rows"], self.summary["balance"]["checked"])

    def test_zero_receipt(self):
        self.assertEqual(receipt_price(0, 3000, 3200), 3200)
        self.assertEqual(receipt_price(10, 3000, 3200), 3400)

    def test_multiparcel_cost_and_quantity(self):
        first, second = (self.summary["multi"][num] for num in ("SKL-000123", "SKL-000125"))
        self.assertEqual(first["parcels"], {"P1": {"1": 2}, "P2": {"2": 1}})
        self.assertEqual(first["costs"], {"P1": "12.00", "P2": "10.00"})
        self.assertEqual(second["parcels"], {"P3": {"1": 1}, "P4": {"1": 1, "2": 1}})
        self.assertEqual(second["cost_cents_by_line"], {"1": 1700, "2": 400})
        self.assertTrue(first["all_on_time"] and second["all_on_time"])
        with self.changed("2026-10-22", "erp/shipment_lines.csv", lambda b: b.replace(b"P4,1,1", b"P4,1,2")):
            with self.assertRaisesRegex(ValueError, "shipment_lines"):
                verify(self.src, self.out, False)

    def test_late_or_missing_package(self):
        good = dict(delivered_at="2026-10-17T10:00:00+02:00", promised_delivery_on="2026-10-17")
        for value in ("2026-10-17T23:00:00+00:00", None):
            self.assertFalse(on_time([good, dict(good, delivered_at=value)]))

    def test_incomplete_cost_required(self):
        with self.changed(
            self.src.start, "erp/goods_receipts.csv", lambda b: b.replace(b",false", b",true", 1)
        ):
            with self.assertRaisesRegex(ValueError, "Przypadki"):
                verify(self.src, self.out, False)

    def test_carrier_mismatch_needs_control(self):
        with self.changed("2026-08-04", "carrier/control_cases.csv", lambda b: b.replace(b"RZ-05", b"B-15")):
            with self.assertRaisesRegex(ValueError, "Przypadki"):
                verify(self.src, self.out, False)


def sha_bytes(data):
    import hashlib

    return hashlib.sha256(data).hexdigest().encode()


if __name__ == "__main__":
    unittest.main()
