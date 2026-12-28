#!/usr/bin/env python3
"""Run Python with the pinned validation packages, shared by every checkout.

    python3 tools/dev_python.py -m unittest tests.test_validate

The first use builds one environment in the user cache directory. Later uses,
from any worktree, start at once. The environment is keyed by the interpreter
and the requirements file, so a change to either builds a new one. It is safe
to delete at any time.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


REQUIREMENTS = Path(__file__).resolve().parent / "requirements-autoresearch.txt"


def cache_root() -> Path:
    base = os.environ.get("XDG_CACHE_HOME")
    return (Path(base) if base else Path.home() / ".cache") / "vgc-coach"


def environment_python() -> str:
    """Return the shared environment's interpreter, building it if needed."""
    key = hashlib.sha256()
    for part in (sys.version, os.path.realpath(sys.executable), REQUIREMENTS.read_text()):
        key.update(part.encode() + b"\0")
    environment = cache_root() / f"python-{key.hexdigest()[:16]}"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if python.exists():
        return str(python)

    print(f"Building the shared Python environment in {environment}", file=sys.stderr, flush=True)
    environment.parent.mkdir(parents=True, exist_ok=True)
    # Build aside and rename, so another checkout never sees half an environment.
    # Only `python -m` is used, so the stale paths in bin/ scripts do not matter.
    building = Path(tempfile.mkdtemp(prefix="building-", dir=environment.parent))
    try:
        subprocess.run([sys.executable, "-m", "venv", str(building)], check=True)
        subprocess.run(
            [
                str(building / python.relative_to(environment)),
                "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                "-r", str(REQUIREMENTS),
            ],
            check=True,
            stdout=sys.stderr,
        )
        try:
            building.rename(environment)
        except OSError:
            if not python.exists():  # Not a race that another checkout won.
                raise
    finally:
        shutil.rmtree(building, ignore_errors=True)
    return str(python)


def main() -> int:
    try:
        python = environment_python()
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not build the shared Python environment: {exc}", file=sys.stderr)
        return 2
    return subprocess.run([python, *sys.argv[1:]], check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
