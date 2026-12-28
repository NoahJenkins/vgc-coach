#!/usr/bin/env python3
"""Run the repository's supported validation scopes."""

from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import sys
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


def build_validation_steps(
    scope: str,
    *,
    python_executable: str = sys.executable,
    node_executable: str = "node",
) -> tuple[ValidationStep, ...]:
    core_steps = (
        ValidationStep(
            "Python tests",
            (
                python_executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-p",
                "test_*.py",
            ),
        ),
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
    site_steps = (
        ValidationStep(
            "generated site trust-data check",
            (python_executable, "tools/generate_site_trust_data.py", "check"),
        ),
        ValidationStep(
            "production site build",
            (node_executable, "build.mjs"),
            working_directory=Path("site"),
        ),
        ValidationStep(
            "site bundle budget check",
            (python_executable, "tools/check_site_bundle.py"),
        ),
    )
    if scope == "core":
        return core_steps
    if scope == "site":
        return site_steps
    if scope == "all":
        return (*core_steps, *site_steps)
    raise ValueError(f"Unsupported validation scope: {scope}")


def run_validation_steps(
    steps: Iterable[ValidationStep],
    *,
    repo_root: Path = REPO_ROOT,
) -> int:
    selected_steps = tuple(steps)
    for step in selected_steps:
        executable = step.argv[0]
        if shutil.which(executable) is None:
            print(
                f"Missing prerequisite for {step.name}: executable {executable!r} "
                "was not found on PATH.",
                file=sys.stderr,
            )
            return 2

    for step in selected_steps:
        print(f"==> {step.name}", flush=True)
        print(f"$ {shlex.join(step.argv)}", flush=True)
        try:
            completed = subprocess.run(
                step.argv,
                cwd=repo_root / step.working_directory,
                check=False,
            )
        except OSError as exc:
            print(
                f"Could not run validation step {step.name}: {exc}",
                file=sys.stderr,
            )
            return 2
        if completed.returncode != 0:
            print(
                f"Validation step {step.name} failed with exit code "
                f"{completed.returncode}: {shlex.join(step.argv)}",
                file=sys.stderr,
            )
            return completed.returncode if completed.returncode > 0 else 1
    return 0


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
    return run_validation_steps(build_validation_steps(args.scope, python_executable=python))


if __name__ == "__main__":
    raise SystemExit(main())
