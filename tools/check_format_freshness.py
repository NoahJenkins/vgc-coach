#!/usr/bin/env python3
"""Fail when an artifact designated current is past its official format window.

Warn, without failing, when a current window ends soon so the successor
regulation can be prepared before validation starts to fail.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = Path("docs/skills/shared/references/live-source-registry.yaml")
REFERENCE_ROOT = Path("docs/skills/shared/references")
SNAPSHOT_ROOT = Path("data/snapshots")
FIXTURE_ROOT = Path("data/fixtures")
OPENCODE_SKILL_ROOT = Path(".opencode/skills")
EXPIRY_WARNING_WINDOW = timedelta(days=30)
WINDOW_ISSUE_LEAD = timedelta(days=14)
TRANSITION_RUNBOOK = Path("docs/maintenance/regulation-transition.md")
BASE_REF_ENV = "FORMAT_FRESHNESS_BASE_REF"

# The single list of format artifacts: every file _iter_designations() scans
# (registry, snapshots, shared references, example fixtures), the other files
# step 2 of the transition runbook edits, and this tool and its tests. A
# time-based expiry fails a change that touches any of them. Patterns use
# fnmatch semantics, where `*` also matches `/`.
FORMAT_ARTIFACT_PATTERNS = (
    f"{SNAPSHOT_ROOT.as_posix()}/*",
    f"{REFERENCE_ROOT.as_posix()}/*.md",
    REGISTRY_PATH.as_posix(),
    "data/official-regulation-feed.json",
    f"{FIXTURE_ROOT.as_posix()}/*.example.json",
    "skills/*/SKILL.md",
    ".opencode/skills/*/SKILL.md",
    "docs/evals/*-live-checklist.md",
    "tools/check_format_freshness.py",
    "tests/test_format_freshness.py",
    "tests/test_source_registry.py",
    "tests/test_ingest_battle_state.py",
)


def _parse_utc(value: Any, *, label: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(f"{label} must be an ISO-8601 UTC timestamp ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError(f"{label} must be a valid ISO-8601 UTC timestamp") from exc
    return parsed.astimezone(timezone.utc)


def _front_matter(path: Path) -> dict[str, Any] | None:
    text = path.read_text()
    if not text.startswith("---\n"):
        return None
    _, separator, remainder = text.partition("\n---\n")
    if not separator:
        raise ValueError(f"{path}: unterminated YAML front matter")
    payload = yaml.safe_load(text[4 : len(text) - len(remainder) - len(separator)])
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: YAML front matter must be a mapping")
    return payload


def _designation(
    payload: dict[str, Any],
    *,
    label: str,
    window_path: tuple[str, ...],
    required: bool = False,
    default_status: str | None = None,
) -> tuple[str, datetime, datetime] | None:
    status = payload.get("temporal_status", default_status)
    if status is None:
        if required:
            raise ValueError(
                f"{label}: regulation-bearing artifacts require temporal_status"
            )
        return None
    if status not in {"current", "historical"}:
        raise ValueError(f"{label}: temporal_status must be current or historical")

    window: Any = payload
    for component in window_path:
        if not isinstance(window, dict) or component not in window:
            raise ValueError(f"{label}: designated artifacts require an active_window")
        window = window[component]
    if not isinstance(window, dict):
        raise ValueError(f"{label}: active_window must be a mapping")
    start = _parse_utc(window.get("start"), label=f"{label}.active_window.start")
    end = _parse_utc(window.get("end"), label=f"{label}.active_window.end")
    if start > end:
        raise ValueError(f"{label}: active_window.start must not be after end")
    return status, start, end


def _regulation_window_path(payload: dict[str, Any]) -> tuple[str, ...]:
    format_payload = payload.get("format")
    if isinstance(format_payload, dict) and format_payload.get("regulation_id"):
        return ("format", "active_window")
    provenance = payload.get("format_provenance")
    if isinstance(provenance, dict) and provenance.get("regulation_id"):
        return ("format_provenance", "active_window")
    return ("format", "active_window")


def _iter_designations(
    repo_root: Path,
) -> Iterable[tuple[str, str, datetime, datetime]]:
    registry_path = repo_root / REGISTRY_PATH
    registry = yaml.safe_load(registry_path.read_text())
    if not isinstance(registry, dict) or not isinstance(registry.get("sources"), list):
        raise ValueError(f"{registry_path}: sources must be a list")
    for index, source in enumerate(registry["sources"]):
        if not isinstance(source, dict):
            raise ValueError(f"{registry_path}: sources[{index}] must be a mapping")
        result = _designation(
            source,
            label=f"{REGISTRY_PATH}:sources[{index}]",
            window_path=("active_window",),
            required=(
                source.get("role") == "official_regulation"
                or str(source.get("id", "")).startswith("regulation-")
            ),
        )
        if result:
            status, start, end = result
            yield f"{REGISTRY_PATH}:sources[{index}]", status, start, end

    snapshot_root = repo_root / SNAPSHOT_ROOT
    for path in sorted(snapshot_root.rglob("*.json")):
        payload = json.loads(path.read_text())
        if not isinstance(payload, dict):
            raise ValueError(f"{path}: snapshot must be a mapping")
        relative = path.relative_to(repo_root).as_posix()
        result = _designation(
            payload,
            label=relative,
            window_path=_regulation_window_path(payload),
            required=_has_regulation_id(payload),
        )
        if result:
            status, start, end = result
            yield relative, status, start, end

    reference_root = repo_root / REFERENCE_ROOT
    for path in sorted(reference_root.glob("*.md")):
        payload = _front_matter(path)
        if payload is None:
            continue
        relative = path.relative_to(repo_root).as_posix()
        result = _designation(
            payload,
            label=relative,
            window_path=("active_window",),
            required=bool(payload.get("regulation_id")),
        )
        if result:
            status, start, end = result
            yield relative, status, start, end

    fixture_root = repo_root / FIXTURE_ROOT
    for path in sorted(fixture_root.rglob("*.example.json")):
        payload = json.loads(path.read_text())
        if not isinstance(payload, dict):
            raise ValueError(f"{path}: example fixture must be a mapping")
        relative = path.relative_to(repo_root).as_posix()
        result = _designation(
            payload,
            label=relative,
            window_path=_regulation_window_path(payload),
            required=_has_regulation_id(payload),
            # The canonical battle-state example is intentionally current-facing.
            # Treat that contract as current by default so it cannot silently age
            # out when the registry and other examples advance to a new format.
            default_status=(
                "current" if payload.get("schema_version") == "battle-state-v1" else None
            ),
        )
        if result:
            status, start, end = result
            yield relative, status, start, end


def _has_regulation_id(payload: dict[str, Any]) -> bool:
    format_payload = payload.get("format")
    provenance = payload.get("format_provenance")
    return (
        isinstance(format_payload, dict) and bool(format_payload.get("regulation_id"))
    ) or (
        isinstance(provenance, dict) and bool(provenance.get("regulation_id"))
    )


def _runtime_reference_issues(repo_root: Path) -> tuple[str, ...]:
    registry_path = repo_root / REGISTRY_PATH
    registry = yaml.safe_load(registry_path.read_text())
    current_official = [
        source
        for source in registry.get("sources", [])
        if isinstance(source, dict)
        and (
            source.get("role") == "official_regulation"
            or str(source.get("id", "")).startswith("regulation-")
        )
        and source.get("temporal_status") == "current"
    ]
    if len(current_official) != 1:
        raise ValueError(
            f"{REGISTRY_PATH}: expected exactly one current official regulation"
        )
    regulation_id = current_official[0].get("regulation_id")
    if not isinstance(regulation_id, str) or not regulation_id.startswith("regulation-"):
        raise ValueError(
            f"{REGISTRY_PATH}: current official regulation_id is invalid"
        )
    expected_name = (
        f"champions-reg-{regulation_id.removeprefix('regulation-')}-legality.md"
    )

    issues: list[str] = []
    wrapper_root = repo_root / OPENCODE_SKILL_ROOT
    if not wrapper_root.exists():
        return ()
    reference_pattern = re.compile(r"champions-reg-[a-z0-9-]+-legality\.md")
    for path in sorted(wrapper_root.glob("*/SKILL.md")):
        for reference in sorted(set(reference_pattern.findall(path.read_text()))):
            if reference != expected_name:
                relative = path.relative_to(repo_root).as_posix()
                issues.append(
                    f"{relative} routes current coaching to historical regulation "
                    f"reference {reference}; expected {expected_name}"
                )
    return tuple(issues)


def find_time_expired_artifacts(
    repo_root: Path = REPO_ROOT,
    *,
    now: datetime | None = None,
) -> tuple[str, ...]:
    """Current designations whose window has ended or has not started yet."""
    checked_at = now or datetime.now(timezone.utc)
    if checked_at.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    checked_at = checked_at.astimezone(timezone.utc)

    expired = []
    for label, status, start, end in _iter_designations(repo_root):
        if status != "current":
            continue
        if checked_at < start:
            expired.append(
                f"{label} is designated current but its active window does not start "
                f"until {start.isoformat().replace('+00:00', 'Z')}"
            )
        elif checked_at > end:
            expired.append(
                f"{label} is designated current but its active window ended "
                f"{end.isoformat().replace('+00:00', 'Z')}"
            )
    return tuple(expired)


def find_expired_current_artifacts(
    repo_root: Path = REPO_ROOT,
    *,
    now: datetime | None = None,
) -> tuple[str, ...]:
    """Time-based expiries plus runtime reference problems (strict view)."""
    return (
        *find_time_expired_artifacts(repo_root, now=now),
        *_runtime_reference_issues(repo_root),
    )


def touched_format_artifacts(paths: Iterable[str]) -> tuple[str, ...]:
    return tuple(
        path
        for path in (p.strip().removeprefix("./") for p in paths)
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in FORMAT_ARTIFACT_PATTERNS)
    )


def changed_paths(base_ref: str, repo_root: Path = REPO_ROOT) -> tuple[str, ...] | None:
    """Paths changed in `<base_ref>...HEAD`, or None when the diff is unavailable."""
    if not base_ref or set(base_ref) == {"0"}:
        return None
    try:
        completed = subprocess.run(
            ("git", "diff", "--name-only", "-z", "--no-renames", f"{base_ref}...HEAD"),
            cwd=repo_root,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    # -z keeps paths unquoted, so non-ASCII names still match the patterns.
    return tuple(path for path in completed.stdout.split("\0") if path)


def find_expiring_current_windows(
    repo_root: Path = REPO_ROOT,
    *,
    now: datetime | None = None,
    within: timedelta = EXPIRY_WARNING_WINDOW,
) -> tuple[str, ...]:
    checked_at = now or datetime.now(timezone.utc)
    if checked_at.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    checked_at = checked_at.astimezone(timezone.utc)

    ending_soon: dict[datetime, int] = {}
    for _label, status, start, end in _iter_designations(repo_root):
        if status != "current" or not start <= checked_at <= end:
            continue
        if end - checked_at <= within:
            ending_soon[end] = ending_soon.get(end, 0) + 1

    warnings = []
    for end, count in sorted(ending_soon.items()):
        remaining = end - checked_at
        days = remaining.days
        hours = remaining.seconds // 3600
        warnings.append(
            f"{count} current-format artifact(s) expire at "
            f"{end.isoformat().replace('+00:00', 'Z')} "
            f"(in {days}d {hours}h). Verify the successor regulation and follow "
            f"{TRANSITION_RUNBOOK.as_posix()} before validation fails."
        )
    return tuple(warnings)


def current_window_status(
    repo_root: Path = REPO_ROOT,
    *,
    now: datetime | None = None,
    lead: timedelta = WINDOW_ISSUE_LEAD,
) -> dict[str, Any]:
    """Summarise the soonest current-window end for the watch workflow.

    `due` is true once a current window ends within `lead`, or already ended, so
    a person hears about it before the required freshness check starts failing.
    """
    checked_at = now or datetime.now(timezone.utc)
    if checked_at.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    checked_at = checked_at.astimezone(timezone.utc)
    ends = sorted(
        end for _label, status, _start, end in _iter_designations(repo_root)
        if status == "current"
    )
    if not ends:
        return {"due": False, "ends_at": "", "ended": False, "remaining": ""}
    end = ends[0]
    remaining = end - checked_at
    ended = remaining < timedelta(0)
    return {
        "due": ended or remaining <= lead,
        "ends_at": end.isoformat().replace("+00:00", "Z"),
        "ended": ended,
        "remaining": (
            "already ended"
            if ended
            else f"{remaining.days}d {remaining.seconds // 3600}h from now"
        ),
    }


def write_window_report(
    status: dict[str, Any], *, github_output: Path | None, issue_body: Path | None
) -> None:
    if github_output is not None:
        with github_output.open("a") as handle:
            handle.write(f"window_due={'true' if status['due'] else 'false'}\n")
            handle.write(f"window_ends_at={status['ends_at']}\n")
    if issue_body is not None and status["due"]:
        issue_body.parent.mkdir(parents=True, exist_ok=True)
        issue_body.write_text(
            f"The current regulation window ends at {status['ends_at']} "
            f"({status['remaining']}).\n\n"
            "Once it ends, `plugin-package-check` fails only for pull requests that "
            "touch format artifacts (the paths in step 2 of the runbook) until the "
            "successor regulation is recorded; other pull requests, including "
            "dependency updates, pass with a warning. "
            f"Follow `{TRANSITION_RUNBOOK.as_posix()}`. "
            "Once the successor is in the official feed and this window has ended, "
            "regulation-watch opens the transition pull request, which merges itself "
            "when validation and review pass.\n"
        )


def _print_warning(message: str) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning title=Current format expires soon::{message}")
    else:
        print(f"Warning: {message}")


def _print_stale_warning(message: str) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning title=Current format is stale::{message}")
    else:
        print(f"Warning: {message}")


def main(
    argv: list[str] | None = None,
    *,
    repo_root: Path = REPO_ROOT,
    now: datetime | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--window-report",
        action="store_true",
        help="Report whether the current window ends within 14 days (never fails).",
    )
    parser.add_argument(
        "--base-ref",
        default=os.environ.get(BASE_REF_ENV, ""),
        help=(
            "Git ref to diff against (`<ref>...HEAD`). When given, a time-based "
            "expiry only fails if the change touches format artifacts. Defaults "
            f"to ${BASE_REF_ENV}. Without it, or if the diff cannot be computed, "
            "any expiry fails."
        ),
    )
    parser.add_argument("--github-output", type=Path)
    parser.add_argument("--issue-body", type=Path)
    args = parser.parse_args([] if argv is None else argv)
    if args.window_report:
        try:
            status = current_window_status(repo_root, now=now)
        except (OSError, ValueError, json.JSONDecodeError, yaml.YAMLError) as exc:
            print(f"Window report could not read artifacts: {exc}")
            return 2
        write_window_report(
            status, github_output=args.github_output, issue_body=args.issue_body
        )
        print(f"Current window: {status}")
        return 0
    try:
        time_expired = find_time_expired_artifacts(repo_root, now=now)
        runtime_issues = _runtime_reference_issues(repo_root)
        expiring = (
            ()
            if time_expired or runtime_issues
            else find_expiring_current_windows(repo_root, now=now)
        )
    except (OSError, ValueError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"Format freshness check could not validate artifacts: {exc}")
        return 2
    for warning in expiring:
        _print_warning(warning)

    blocking = list(runtime_issues)
    if time_expired:
        paths = changed_paths(args.base_ref, repo_root) if args.base_ref else None
        touched = touched_format_artifacts(paths) if paths is not None else None
        if touched == ():
            for item in time_expired:
                _print_stale_warning(
                    f"{item}. This change touches no format artifacts, so the check "
                    f"passes; follow {TRANSITION_RUNBOOK.as_posix()}."
                )
        else:
            blocking = [*time_expired, *blocking]
            if touched:
                print(
                    "This change touches format artifacts: "
                    + ", ".join(touched[:10])
                    + (" ..." if len(touched) > 10 else "")
                )
            elif args.base_ref:
                print("Could not compute the changed paths; failing safe.")
    if not blocking:
        return 0
    print("Current-format artifacts are stale:")
    for item in blocking:
        print(f"- {item}")
    print("Verify the active regulation live, replace current designations, and retain expired material only as historical.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
