from __future__ import annotations

from pathlib import Path

from .config import SkillConfig
from .context import load_skill_context
from .copilot_sdk import AUTORESEARCH_INSTALL_COMMAND, get_copilot_sdk_preflight_error
from .evals import evaluate_skill
from .reporting import current_timestamp, reset_report_dir, write_result_artifacts, write_run_status
from .results import StandaloneEvalResult


async def run_standalone_eval(
    *,
    config: SkillConfig,
    provider_name: str,
    model: str | None,
    case_limit: int | None,
    session_timeout: float,
    report_dir: Path,
) -> StandaloneEvalResult:
    reset_report_dir(report_dir)
    started_at = current_timestamp()
    write_run_status(
        report_dir,
        kind="standalone-eval",
        status="running",
        started_at=started_at,
        finished_at=None,
        summary=f"Running standalone eval for {config.name}.",
        errors=(),
    )

    preflight_error = get_copilot_sdk_preflight_error()
    if preflight_error:
        finished_at = current_timestamp()
        result = StandaloneEvalResult.failure(
            skill=config.name,
            started_at=started_at,
            finished_at=finished_at,
            report_dir=report_dir.resolve().as_posix(),
            provider=provider_name,
            model=model,
            errors=(preflight_error,),
            install_hint=AUTORESEARCH_INSTALL_COMMAND,
        )
        write_result_artifacts(report_dir, result)
        return result

    try:
        ctx = load_skill_context(config)
        evaluation = await evaluate_skill(
            ctx=ctx,
            provider_name=provider_name,
            model=model,
            output_dir=report_dir,
            case_limit=case_limit,
            session_timeout=session_timeout,
        )
        finished_at = current_timestamp()
        result = StandaloneEvalResult.from_evaluation(
            evaluation=evaluation,
            started_at=started_at,
            finished_at=finished_at,
            report_dir=report_dir.resolve().as_posix(),
            provider=provider_name,
            model=model,
        )
    except Exception as exc:
        finished_at = current_timestamp()
        result = StandaloneEvalResult.failure(
            skill=config.name,
            started_at=started_at,
            finished_at=finished_at,
            report_dir=report_dir.resolve().as_posix(),
            provider=provider_name,
            model=model,
            errors=(f"{type(exc).__name__}: {exc}",),
        )

    write_result_artifacts(report_dir, result)
    return result
