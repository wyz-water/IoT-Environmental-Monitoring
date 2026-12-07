"""Launch the existing analysis GUI with a fresh database; never replace a test run."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run_folder(name, root=ROOT):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", name):
        raise ValueError("Run name must be 1–40 ASCII letters/digits, hyphens or underscores")
    path = root / "runtime" / "lan_tests" / name
    path.mkdir(parents=True, exist_ok=False)
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--name", required=True)
    a = p.parse_args()
    try:
        folder = run_folder(a.name)
        print("Fresh analysis working directory:", folder, flush=True)
        print("Test database:", folder/"runtime"/"observations.db", flush=True)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        return subprocess.call([sys.executable, "-m", "analysis.gui"], cwd=folder, env=env)
    except (OSError, ValueError) as exc:
        print("ERROR:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
