#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from autoresearch.config import SKILL_CONFIGS, add_run_arguments, get_skill_config, parse_run_date
from autoresearch.reporting import current_timestamp, reset_report_dir, write_result_artifacts, write_run_status
from autoresearch.results import FullEvalResult, StandaloneEvalResult, aggregate_validity, aggregate_verification_state
from autoresearch.standalone import run_standalone_eval


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local full vgc-coach eval suite.")
    add_run_arguments(parser)
    parser.add_argument(
        "--skills",
        nargs="*",
        default=None,
        help="Optional skill names or comma-separated skill lists. Defaults to all configured skills.",
    )
    return parser.parse_args(argv)


def _parse_skill_names(raw_values: list[str] | None) -> tuple[str, ...]:
    if not raw_values:
        return tuple(SKILL_CONFIGS.keys())

    names: list[str] = []
    for raw in raw_values:
        for part in raw.split(","):
            name = part.strip()
            if name:
                names.append(name)
    if not names:
        return tuple(SKILL_CONFIGS.keys())
    return tuple(dict.fromkeys(names))


def _resolve_skill_names(raw_values: list[str] | None) -> tuple[str, ...]:
    names = _parse_skill_names(raw_values)
    for name in names:
        get_skill_config(name)
    return names


def _suite_status(*, completed_count: int, failed_count: int) -> str:
    if failed_count == 0:
        return "succeeded"
    if completed_count == 0:
        return "failed"
    return "partial"


def _suite_summary(*, requested: tuple[str, ...], completed: tuple[str, ...], failed: tuple[str, ...]) -> str:
    if not failed:
        return f"Completed all {len(completed)} requested skills."
    return (
        f"Completed {len(completed)} of {len(requested)} requested skills. "
        f"Failed skills: {', '.join(failed)}."
    )


async def run_full_eval_suite(
    *,
    skill_names: tuple[str, ...],
    provider_name: str,
    model: str | None,
    case_limit: int | None,
    session_timeout: float,
    report_dir: Path,
) -> FullEvalResult:
    reset_report_dir(report_dir)
    started_at = current_timestamp()
    write_run_status(
        report_dir,
        kind="full-eval",
        status="running",
        started_at=started_at,
        finished_at=None,
        summary=f"Running full eval for {len(skill_names)} skills.",
        errors=(),
    )

    skill_reports: list[StandaloneEvalResult] = []
    suite_errors: list[str] = []
    for skill_name in skill_names:
        config = get_skill_config(skill_name)
        result = await run_standalone_eval(
            config=config,
            provider_name=provider_name,
            model=model,
            case_limit=case_limit,
            session_timeout=session_timeout,
            report_dir=report_dir / "skills" / skill_name,
        )
        if result.status != "succeeded":
            suite_errors.append(f"{skill_name}: {result.summary}")
        skill_reports.append(result)

    completed_skills = tuple(report.skill for report in skill_reports if report.status == "succeeded")
    failed_skills = tuple(report.skill for report in skill_reports if report.status != "succeeded")
    finished_at = current_timestamp()
    status = _suite_status(
        completed_count=len(completed_skills),
        failed_count=len(failed_skills),
    )
    result = FullEvalResult(
        kind="full-eval",
        status=status,
        started_at=started_at,
        finished_at=finished_at,
        report_dir=report_dir.resolve().as_posix(),
        provider=provider_name,
        model=model,
        summary=_suite_summary(
            requested=skill_names,
            completed=completed_skills,
            failed=failed_skills,
        ),
        requested_skills=skill_names,
        completed_skills=completed_skills,
        failed_skills=failed_skills,
        total_case_count=sum(report.case_count for report in skill_reports),
        skill_reports=tuple(skill_reports),
        verification_state=aggregate_verification_state(
            tuple(report.verification_state for report in skill_reports)
        ),
        evidence_valid=aggregate_validity([report.evidence_valid for report in skill_reports]),
        errors=tuple(suite_errors),
    )

    write_result_artifacts(report_dir, result)
    return result


async def main() -> int:
    args = parse_args()
    run_date = parse_run_date(args.date)
    report_dir = Path(args.report_dir) / run_date.isoformat() / "full-eval"
    result_path = report_dir / "result.json"

    try:
        skill_names = _resolve_skill_names(args.skills)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    result = await run_full_eval_suite(
        skill_names=skill_names,
        provider_name=args.provider,
        model=args.model,
        case_limit=args.case_limit,
        session_timeout=args.session_timeout,
        report_dir=report_dir,
    )
    print(result_path)
    return 0 if result.status == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
