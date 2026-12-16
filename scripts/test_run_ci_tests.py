import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
from run_ci_tests import Runner


class RunnerTests(unittest.TestCase):
    def test_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = Runner(Path(tmp))
            self.assertTrue(runner.case("success", lambda: "ok"))
            self.assertFalse(runner.case("failure", lambda: (_ for _ in ()).throw(RuntimeError("bad"))))
            with patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": ""}):
                self.assertEqual(runner.write_report(), 1)
            suite = ET.parse(Path(tmp) / "junit.xml").getroot()
            self.assertEqual(suite.get("tests"), "2")
            self.assertEqual(suite.get("failures"), "1")
            self.assertEqual(suite.find(".//failure").text, "bad")

    def test_migrations_reject_gap_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            migrations = root / "db/migrations"
            migrations.mkdir(parents=True)
            runner = Runner(root)
            for name in ("001_first.sql", "003_gap.sql"):
                (migrations / name).touch()
            with self.assertRaises(RuntimeError):
                runner.files(root, "migrations")
            (migrations / "003_gap.sql").unlink()
            (migrations / "001_duplicate.sql").touch()
            with self.assertRaises(RuntimeError):
                runner.files(root, "migrations")

    @patch("run_ci_tests.pull_image", side_effect=RuntimeError("registry unavailable"))
    def test_image_failure_stops_before_database_start(self, pull):
        runner = Runner(Path("."))
        with patch.object(runner, "start") as start:
            runner.execute()
        pull.assert_called_once_with(runner.image)
        start.assert_not_called()
        self.assertEqual([(r[0], r[1]) for r in runner.results],
                         [("postgresql 17 image pull", "FAIL")])

    def test_schema_idempotence_failure(self):
        with self.assertRaises(RuntimeError):
            Runner.assert_equal(["one"], ["two"])


if __name__ == "__main__":
    unittest.main()
