#!/usr/bin/env python3
"""Run GadgetBox checks in a disposable PostgreSQL 17 Docker container."""
import argparse
import csv
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET

from pull_ci_image import pull_image

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = "'staging','core','mart'"
REQUIRED = {"t_e7_01_raport_skl000123.sql", "t_e7_02_kontrole_jakosci.sql",
            "t_e7_03_granice_i_podzialy.sql", "t_e7_04_powtorny_import.sql",
            "t_e7_05_to_samo_sku.sql", "t_gb13_schemat.sql", "t_int05_01.sql"}
CATALOG = f"""
SELECT n.nspname||'.'||c.relname, a.attname,
       format_type(a.atttypid,a.atttypmod), a.attnotnull
FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname IN ({SCHEMAS}) AND c.relkind IN ('r','p')
AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2
"""
SCHEMA_CATALOG = f"""
SELECT jsonb_build_array('column', n.nspname,c.relname,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,
                         coalesce(pg_get_expr(d.adbin,d.adrelid),''),a.attidentity,a.attgenerated)::text
FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace
LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
WHERE n.nspname IN ({SCHEMAS}) AND c.relkind IN ('r','p','v') AND a.attnum>0 AND NOT a.attisdropped
UNION ALL
SELECT jsonb_build_array('constraint',n.nspname,c.relname,k.conname,pg_get_constraintdef(k.oid))::text
FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname IN ({SCHEMAS})
UNION ALL
SELECT jsonb_build_array('index',schemaname,tablename,indexname,indexdef)::text FROM pg_indexes WHERE schemaname IN ({SCHEMAS})
UNION ALL
SELECT jsonb_build_array('policy',schemaname,tablename,policyname,roles,cmd,qual,with_check)::text
FROM pg_policies WHERE schemaname IN ({SCHEMAS})
ORDER BY 1
"""


def run(cmd, *, timeout=180, check=True):
    result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(f"exit {result.returncode}: {result.stdout}")
    return result.stdout


class Runner:
    def __init__(self, report, base=None):
        self.report = report
        self.base = base
        self.container = "gadgetbox-ci-" + uuid.uuid4().hex[:12]
        self.results = []
        self.database = "gadgetbox_ci"
        self.image = os.getenv("GADGETBOX_POSTGRES_IMAGE", "postgres:17")

    def docker(self, *args, **kwargs):
        return run(["docker", *args], **kwargs)

    def start(self):
        args = ["run", "--pull=never", "--rm", "-d", "--name", self.container, "--network", "none",
                "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "-e", "POSTGRES_DB=gadgetbox_ci",
                "-v", f"{ROOT}:/repo:ro"]
        if self.base:
            args += ["-v", f"{self.base}:/base:ro"]
        self.docker(*args, self.image, timeout=120)
        for _ in range(60):
            try:
                self.docker("exec", self.container, "pg_isready", "-U", "postgres", "-d", self.database)
                # The image's initialization server accepts socket connections temporarily;
                # TCP must be available on loopback before running tests.
                self.docker("exec", self.container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                if self.psql("-Atc", "SHOW server_version_num").strip().startswith("17"):
                    return
            except RuntimeError:
                pass
            time.sleep(1)
        raise RuntimeError("PostgreSQL 17 did not become ready")

    def psql(self, *args):
        return self.docker("exec", "-w", "/repo", self.container, "psql", "-X", "-w",
                           "-U", "postgres", "-d", self.database, "-v", "ON_ERROR_STOP=1",
                           "-P", "pager=off", *args)

    def case(self, name, fn):
        start = time.monotonic()
        try:
            output = fn() or ""
            status = "PASS"
        except Exception as exc:
            output, status = str(exc), "FAIL"
        elapsed = time.monotonic() - start
        self.results.append((name, status, elapsed, str(output)))
        print(f"{status} {name} ({elapsed:.2f}s)", flush=True)
        if status == "FAIL":
            print(output, flush=True)
        return status == "PASS"

    def files(self, root, kind):
        files = sorted((root / "db" / kind).glob("*.sql"))
        if not files:
            raise RuntimeError(f"No {kind} files in {root}")
        if kind == "migrations":
            nums = []
            for item in files:
                match = re.fullmatch(r"(\d{3,})_[\w-]+\.sql", item.name)
                if not match:
                    raise RuntimeError(f"Invalid migration filename: {item.name}")
                nums.append(int(match[1]))
            if nums != sorted(set(nums)) or nums != list(range(1, len(nums)+1)):
                raise RuntimeError(f"Migration numbers must be unique and consecutive: {nums}")
        return files

    def apply(self, root, kind):
        prefix = "/repo" if root == ROOT else "/base"
        for path in self.files(root, kind):
            name = f"{prefix}/{path.relative_to(root).as_posix()}"
            self.psql(*(["-1"] if kind == "demo" else []), "-f", name)
        return f"Executed {kind} from {prefix}"

    def schema(self):
        return self.psql("-Atc", SCHEMA_CATALOG).strip().splitlines()

    def row_counts(self):
        tables = self.psql("-Atc", f"SELECT schemaname||'.'||tablename FROM pg_tables WHERE schemaname IN ({SCHEMAS}) ORDER BY 1").splitlines()
        counts = {}
        for table in tables:
            if not re.fullmatch(r"[a-z_][a-z_0-9]*\.[a-z_][a-z_0-9]*", table):
                raise RuntimeError(f"Unexpected table identifier: {table}")
            counts[table] = int(self.psql("-Atc", "SELECT count(*) FROM " + table).strip())
        return counts

    def preserve_rows(self, previous):
        current = self.row_counts()
        lost = [f"{table}: {count} -> {current.get(table)}" for table, count in previous.items()
                if table not in current or current[table] < count]
        if lost:
            raise RuntimeError("Upgrade lost tables or rows before reseeding:\n" + "\n".join(lost))
        return f"Preserved row counts in {len(previous)} base tables"

    def compare_contract(self):
        actual = {}
        for line in self.psql("-At", "-F", "\t", "-c", CATALOG).splitlines():
            table, column, typ, notnull = line.split("\t")
            actual[(table, column)] = (typ, notnull)
        missing = []
        with (ROOT / "db/tests/schema/columns.tsv").open() as f:
            for row in csv.DictReader(f, delimiter="\t"):
                key = (row["table"], row["column"])
                got = actual.get(key)
                if got != (row["type"], row["required"]):
                    missing.append(f"{key}: expected {row['type']}/{row['required']}; actual {got}")
        pk_sql = f"""SELECT n.nspname||'.'||c.relname,
            string_agg(a.attname, ',' ORDER BY x.ordinality)
            FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN LATERAL unnest(k.conkey) WITH ORDINALITY AS x(attnum, ordinality)
            JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum=x.attnum
            WHERE k.contype='p' AND n.nspname IN ({SCHEMAS}) GROUP BY 1"""
        primary_keys = dict(line.split("\t") for line in self.psql("-At", "-F", "\t", "-c", pk_sql).splitlines())
        with (ROOT / "db/tests/schema/primary_keys.tsv").open() as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if primary_keys.get(row["table"]) != row["primary_key"]:
                    missing.append(f"Primary key/grain changed: {row['table']}")
        index_sql = f"SELECT schemaname,indexname FROM pg_indexes WHERE schemaname IN ({SCHEMAS})"
        indexes = set(self.psql("-At", "-F", "\t", "-c", index_sql).splitlines())
        with (ROOT / "db/tests/schema/indexes.tsv").open() as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row["schema"] + "\t" + row["index"] not in indexes:
                    missing.append(f"Missing index: {row['schema']}.{row['index']}")
        if missing:
            raise RuntimeError("\n".join(missing))
        return f"Checked versioned column contract against {len(actual)} actual columns"

    def tests(self, performance=False):
        checks = sorted((ROOT / "db/checks").glob("t_*.sql"))
        missing = REQUIRED - {p.name for p in checks}
        if missing:
            self.case("required test inventory", lambda: (_ for _ in ()).throw(RuntimeError(str(missing))))
        extra = sorted((ROOT / "db/tests").rglob("t_*.sql"))
        for path in checks + extra:
            if "performance" in path.parts and not performance and path.name != "t_smoke.sql":
                continue
            rel = path.relative_to(ROOT).as_posix()
            self.case(rel, lambda rel=rel: self.psql("-f", "/repo/" + rel))

    def execute(self, performance=False):
        if not self.case("postgresql 17 image pull", lambda: pull_image(self.image)):
            return
        if not self.case("postgresql 17 startup", self.start):
            return
        previous = None
        if self.base:
            if not self.case("base migrations", lambda: self.apply(self.base, "migrations")):
                return
            if not self.case("base demo", lambda: self.apply(self.base, "demo")):
                return
            previous = self.row_counts()
        if not self.case("candidate migrations", lambda: self.apply(ROOT, "migrations")):
            return
        if previous is not None:
            self.case("preserve base rows before reseeding", lambda: self.preserve_rows(previous))
        before = self.schema()
        if not self.case("repeat migrations", lambda: self.apply(ROOT, "migrations")):
            return
        self.case("migration schema idempotence", lambda: self.assert_equal(before, self.schema()))
        self.case("versioned column contract", self.compare_contract)
        if self.base:
            def compare_fresh():
                upgraded = self.schema()
                self.psql("-c", "CREATE DATABASE gadgetbox_fresh")
                original = self.database
                try:
                    self.database = "gadgetbox_fresh"
                    self.apply(ROOT, "migrations")
                    return self.assert_equal(upgraded, self.schema())
                finally:
                    self.database = original
            self.case("upgrade matches clean schema", compare_fresh)
        if not self.case("candidate demo", lambda: self.apply(ROOT, "demo")):
            return
        self.tests(performance)

    @staticmethod
    def assert_equal(before, after):
        if before != after:
            raise RuntimeError("Database schemas differ")
        return "Schema unchanged"

    def write_report(self):
        self.report.mkdir(parents=True, exist_ok=True)
        failures = sum(status == "FAIL" for _, status, _, _ in self.results)
        suite = ET.Element("testsuite", name="GadgetBox SQL", tests=str(len(self.results)),
                           failures=str(failures), time=str(sum(r[2] for r in self.results)))
        for name, status, duration, output in self.results:
            tc = ET.SubElement(suite, "testcase", name=name, time=f"{duration:.3f}")
            if status == "FAIL":
                ET.SubElement(tc, "failure", message="Check failed").text = output
            ET.SubElement(tc, "system-out").text = output
        ET.ElementTree(suite).write(self.report / "junit.xml", encoding="utf-8", xml_declaration=True)
        lines = ["## GadgetBox SQL", "", "| Check | Result | Seconds |", "|---|---|---:|"]
        lines += [f"| {n} | {s} | {t:.2f} |" for n, s, t, _ in self.results]
        lines += ["", f"**{len(self.results)-failures} passed, {failures} failed.**"]
        summary = "\n".join(lines) + "\n"
        (self.report / "summary.md").write_text(summary)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                f.write(summary)
        return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=ROOT / "ci-results")
    parser.add_argument("--base-dir", type=Path)
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    runner = Runner(args.report, args.base_dir.resolve() if args.base_dir else None)
    try:
        runner.execute(args.performance)
    except Exception as exc:
        runner.case("unexpected runner error", lambda: (_ for _ in ()).throw(exc))
    finally:
        try:
            runner.docker("rm", "-f", runner.container, timeout=30, check=False)
        except Exception as exc:
            print(f"Cleanup warning: {exc}", file=sys.stderr)
    return 1 if runner.write_report() else 0


if __name__ == "__main__":
    sys.exit(main())
