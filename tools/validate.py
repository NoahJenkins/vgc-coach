#!/usr/bin/env python3
"""Run the repository's supported validation scopes.

Independent checks run at the same time. A check that passes prints its output
when it ends. The output of every failed check comes last, so one run shows all
that is wrong, and the end of a log is enough to see it.
"""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = REPO_ROOT / "tools" / "requirements-autoresearch.txt"


@dataclass(frozen=True)
class ValidationStep:
    name: str
    argv: tuple[str, ...]
    working_directory: Path = Path(".")


# Files that take much longer than the rest, split so that they use every core.
TEST_FILE_PARTS = {"test_ingest_battle_state.py": 4}


# Steps in a lane run in order and stop at the first failure. Lanes are
# independent of each other.
Lane = tuple[ValidationStep, ...]


def build_test_steps(python_executable: str) -> tuple[ValidationStep, ...]:
    steps = []
    for path in sorted((REPO_ROOT / "tests").glob("test_*.py")):
        parts = TEST_FILE_PARTS.get(path.name, 1)
        if parts == 1:
            argv = (python_executable, "-m", "unittest", "discover", "-s", "tests", "-p", path.name)
            steps.append(ValidationStep(f"tests/{path.name}", argv))
            continue
        for part in range(1, parts + 1):
            argv = (python_executable, "tools/run_test_shard.py", path.name, str(part), str(parts))
            steps.append(ValidationStep(f"tests/{path.name} part {part} of {parts}", argv))
    return tuple(steps)


def build_validation_lanes(
    scope: str,
    *,
    python_executable: str = sys.executable,
    node_executable: str = "node",
) -> tuple[Lane, ...]:
    core_steps = (
        *build_test_steps(python_executable),
        ValidationStep(
            "source-registry render check",
            (python_executable, "tools/render_source_registry_docs.py", "check"),
        ),
        ValidationStep(
            "current-format freshness check",
            (python_executable, "tools/check_format_freshness.py"),
        ),
        ValidationStep(
            "battle-state example check",
            (
                python_executable,
                "tools/ingest_battle_state.py",
                "data/fixtures/battle-state-v1.example.json",
            ),
        ),
        ValidationStep(
            "generated-plugin drift check",
            (python_executable, "tools/build_plugins.py", "check"),
        ),
    )
    core_lanes = tuple((step,) for step in core_steps)
    site_lanes = (
        (
            ValidationStep(
                "generated site trust-data check",
                (python_executable, "tools/generate_site_trust_data.py", "check"),
            ),
        ),
        (
            ValidationStep(
                "production site build",
                (node_executable, "build.mjs"),
                working_directory=Path("site"),
            ),
            ValidationStep(
                "site bundle budget check",
                (python_executable, "tools/check_site_bundle.py"),
            ),
        ),
    )
    if scope == "core":
        return core_lanes
    if scope == "site":
        return site_lanes
    if scope == "all":
        return (*core_lanes, *site_lanes)
    raise ValueError(f"Unsupported validation scope: {scope}")


def run_validation_lanes(
    lanes: Iterable[Lane],
    *,
    repo_root: Path = REPO_ROOT,
) -> int:
    selected_lanes = tuple(lanes)
    for lane in selected_lanes:
        for step in lane:
            executable = step.argv[0]
            if shutil.which(executable) is None:
                print(
                    f"Missing prerequisite for {step.name}: executable {executable!r} "
                    "was not found on PATH.",
                    file=sys.stderr,
                )
                return 2

    output_lock = threading.Lock()

    def run_lane(lane: Lane) -> tuple[str, str, int] | None:
        """Return the output, message, and exit code of the lane's failure, if any."""
        for step in lane:
            try:
                completed = subprocess.run(
                    step.argv,
                    cwd=repo_root / step.working_directory,
                    check=False,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                )
            except OSError as exc:
                return "", f"Could not run validation step {step.name}: {exc}", 2
            output = f"==> {step.name}\n$ {shlex.join(step.argv)}\n{completed.stdout}"
            if completed.returncode != 0:
                return (
                    output,
                    f"Validation step {step.name} failed with exit code "
                    f"{completed.returncode}: {shlex.join(step.argv)}",
                    completed.returncode if completed.returncode > 0 else 1,
                )
            with output_lock:
                print(output, flush=True)
        return None

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 1) as pool:
        failures = [failure for failure in pool.map(run_lane, selected_lanes) if failure]
    for output, _, _ in failures:
        print(output, flush=True)
    for _, message, _ in failures:
        print(message, file=sys.stderr)
    return failures[0][2] if failures else 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scope",
        choices=("all", "core", "site"),
        default="all",
        help="Validation scope to run (default: all).",
    )
    return parser.parse_args(argv)


def select_python(scope: str) -> str:
    """Use this interpreter if it has the pinned packages, else the shared environment."""
    pins = dict(line.split("==") for line in REQUIREMENTS.read_text().split())
    if scope == "site":
        pins = {"PyYAML": pins["PyYAML"]}
    try:
        if all(metadata.version(name) == pin for name, pin in pins.items()):
            return sys.executable
    except metadata.PackageNotFoundError:
        pass
    import dev_python  # Beside this script, so only importable when it is run.

    return dev_python.environment_python()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        python = select_python(args.scope)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not build the shared Python environment: {exc}", file=sys.stderr)
        return 2
    return run_validation_lanes(build_validation_lanes(args.scope, python_executable=python))


if __name__ == "__main__":
    raise SystemExit(main())
