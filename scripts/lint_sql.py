#!/usr/bin/env python3
"""Lint every tracked SQL script, including psql scripts, without modifying it."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# psql's gset executes the preceding statement and stores results. For static
# parsing only, replace it with a statement terminator on the same line.
GSET = re.compile(r"[ \t]+\\gset[ \t]*$", re.MULTILINE)


def normalize_psql(text: str) -> str:
    return GSET.sub(";", text)


def main() -> int:
    files = sorted((ROOT / "db").rglob("*.sql"))
    if not files:
        raise RuntimeError("No SQL files found")
    with tempfile.TemporaryDirectory(prefix="gadgetbox-sql-lint-") as directory:
        work = Path(directory)
        for source in files:
            dest = work / source.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(normalize_psql(source.read_text(encoding="utf-8-sig")), encoding="utf-8")
        print(f"SQLFluff: linting {len(files)} SQL files (including demo and tests)", flush=True)
        return subprocess.run(
            [sys.executable, "-m", "sqlfluff", "lint", "--config",
             str(ROOT / ".sqlfluff"), "--processes", "2", "db"],
            cwd=work, check=False,
        ).returncode


if __name__ == "__main__":
    sys.exit(main())
