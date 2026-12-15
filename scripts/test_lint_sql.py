import unittest
from lint_sql import normalize_psql


class NormalizePsqlTests(unittest.TestCase):
    def test_gset_terminates_statement_only_in_lint_copy(self):
        original = "SELECT 1 AS demo_run \\gset\nSELECT :demo_run;\n"
        self.assertEqual(normalize_psql(original), "SELECT 1 AS demo_run;\nSELECT :demo_run;\n")
        self.assertIn("\\gset", original)

    def test_leaves_other_psql_commands_and_ordinary_sql_untouched(self):
        original = "\\set ON_ERROR_STOP on\nSELECT 'gset';\n\\ir ../demo.sql\n"
        self.assertEqual(normalize_psql(original), original)


if __name__ == "__main__":
    unittest.main()
