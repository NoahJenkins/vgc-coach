from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

SCORE_DIMENSION_MIN = 0
SCORE_DIMENSION_MAX = 2


def score_scale_descriptor() -> dict[str, Any]:
    return {
        "per_dimension_min": SCORE_DIMENSION_MIN,
        "per_dimension_max": SCORE_DIMENSION_MAX,
        "allowed_values": list(range(SCORE_DIMENSION_MIN, SCORE_DIMENSION_MAX + 1)),
        "overall_score": "sum(dimension_scores)",
    }


@dataclass(frozen=True)
class DimensionScore:
    name: str
    score: int
    rationale: str


@dataclass(frozen=True)
class ResearchTrace:
    expectation: str
    live_research_expected: bool
    requested_urls: tuple[str, ...]
    attempted_urls: tuple[str, ...]
    approved_urls: tuple[str, ...]
    tool_arg_urls: tuple[str, ...]
    event_urls: tuple[str, ...]
    successful_source_urls: tuple[str, ...]
    tool_names: tuple[str, ...]
    read_paths: tuple[str, ...]
    shell_commands: tuple[str, ...]
    evidence_valid: bool
    verification_state: str
    evidence_source: str
    url_resolution_detail: str
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CaseEvaluation:
    case_name: str
    case_path: str
    request: str
    overall_score: int
    dimension_scores: tuple[DimensionScore, ...]
    checks_passed: tuple[str, ...]
    checks_failed: tuple[str, ...]
    failure_categories: tuple[str, ...]
    matched_fail_triggers: tuple[str, ...]
    summary: str
    recommended_smallest_fix: str
    source_urls: tuple[str, ...]
    response_path: str
    evaluation_path: str
    research_trace: ResearchTrace
    verification_state: str
    evidence_valid: bool
    evaluation_valid: bool = True
    grading_errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class SkillEvaluation:
    skill: str
    average_score: float
    cases: tuple[CaseEvaluation, ...]
    failure_categories: tuple[str, ...]
    matched_fail_triggers: tuple[str, ...]
    summary: str
    verification_state: str = "verified"
    evidence_valid: bool = True
    research_trace_summary: str = ""
    evaluation_valid: bool = True
    grading_errors: tuple[str, ...] = ()

    @property
    def evaluated_case_names(self) -> tuple[str, ...]:
        return tuple(case.case_name for case in self.cases)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "score_scale": score_scale_descriptor()}


@dataclass(frozen=True)
class StandaloneEvalResult:
    kind: str
    status: str
    started_at: str
    finished_at: str
    report_dir: str
    skill: str
    provider: str
    model: str | None
    summary: str
    average_score: float | None
    case_count: int
    evaluated_case_names: tuple[str, ...]
    failure_categories: tuple[str, ...]
    matched_fail_triggers: tuple[str, ...]
    verification_state: str | None
    evidence_valid: bool | None
    research_trace_summary: str | None
    evaluation_valid: bool | None
    errors: tuple[str, ...]
    install_hint: str | None
    cases: tuple[CaseEvaluation, ...] = ()

    @classmethod
    def from_evaluation(
        cls,
        *,
        evaluation: SkillEvaluation,
        started_at: str,
        finished_at: str,
        report_dir: str,
        provider: str,
        model: str | None,
    ) -> "StandaloneEvalResult":
        return cls(
            kind="standalone-eval",
            status="succeeded",
            started_at=started_at,
            finished_at=finished_at,
            report_dir=report_dir,
            skill=evaluation.skill,
            provider=provider,
            model=model,
            summary=evaluation.summary,
            average_score=evaluation.average_score,
            case_count=len(evaluation.cases),
            evaluated_case_names=evaluation.evaluated_case_names,
            failure_categories=evaluation.failure_categories,
            matched_fail_triggers=evaluation.matched_fail_triggers,
            verification_state=evaluation.verification_state,
            evidence_valid=evaluation.evidence_valid,
            research_trace_summary=evaluation.research_trace_summary,
            evaluation_valid=evaluation.evaluation_valid,
            errors=evaluation.grading_errors,
            install_hint=None,
            cases=evaluation.cases,
        )

    @classmethod
    def failure(
        cls,
        *,
        skill: str,
        started_at: str,
        finished_at: str,
        report_dir: str,
        provider: str,
        model: str | None,
        errors: tuple[str, ...],
        install_hint: str | None = None,
    ) -> "StandaloneEvalResult":
        summary = errors[0] if errors else "Standalone eval failed."
        return cls(
            kind="standalone-eval",
            status="failed",
            started_at=started_at,
            finished_at=finished_at,
            report_dir=report_dir,
            skill=skill,
            provider=provider,
            model=model,
            summary=summary,
            average_score=None,
            case_count=0,
            evaluated_case_names=(),
            failure_categories=(),
            matched_fail_triggers=(),
            verification_state=None,
            evidence_valid=None,
            research_trace_summary=None,
            evaluation_valid=None,
            errors=errors,
            install_hint=install_hint,
            cases=(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "score_scale": score_scale_descriptor()}

    def to_summary_markdown(self) -> str:
        lines = [
            "# Standalone Eval",
            "",
            f"- Status: `{self.status}`",
            f"- Skill: `{self.skill}`",
            f"- Report dir: `{self.report_dir}`",
            f"- Provider: `{self.provider}`",
            f"- Model: `{self.model or 'default'}`",
            f"- Started: `{self.started_at}`",
            f"- Finished: `{self.finished_at}`",
        ]
        if self.average_score is not None:
            lines.append(f"- Average score: `{self.average_score}`")
        lines.append(f"- Case count: `{self.case_count}`")
        if self.verification_state is not None:
            lines.append(f"- Verification: `{self.verification_state}`")
        if self.evaluated_case_names:
            lines.append(
                f"- Evaluated cases: {', '.join(f'`{name}`' for name in self.evaluated_case_names)}"
            )
        lines.extend(
            [
                "",
                "## Summary",
                "",
                self.summary or "No summary recorded.",
            ]
        )
        if self.research_trace_summary:
            lines.extend(["", "## Research Trace", "", self.research_trace_summary])
        if self.errors:
            lines.extend(["", "## Errors", ""])
            lines.extend(f"- {error}" for error in self.errors)
        if self.install_hint:
            lines.extend(["", "## Install Hint", "", f"`{self.install_hint}`"])
        return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class FullEvalResult:
    kind: str
    status: str
    started_at: str
    finished_at: str
    report_dir: str
    provider: str
    model: str | None
    summary: str
    requested_skills: tuple[str, ...]
    completed_skills: tuple[str, ...]
    failed_skills: tuple[str, ...]
    total_case_count: int
    skill_reports: tuple[StandaloneEvalResult, ...]
    verification_state: str | None
    evidence_valid: bool | None
    errors: tuple[str, ...]

    @property
    def research_trace_summary(self) -> str:
        summaries = [
            f"{report.skill}: {report.research_trace_summary}"
            for report in self.skill_reports
            if report.research_trace_summary
        ]
        return " ".join(summaries) or "No completed skill research trace data recorded."

    @property
    def evaluation_valid(self) -> bool | None:
        return aggregate_validity([report.evaluation_valid for report in self.skill_reports])

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for report in data["skill_reports"]:
            del report["cases"]
        return {
            **data,
            "requested_skill_count": len(self.requested_skills),
            "completed_skill_count": len(self.completed_skills),
            "failed_skill_count": len(self.failed_skills),
            "research_trace_summary": self.research_trace_summary,
            "score_scale": score_scale_descriptor(),
            "evaluation_valid": self.evaluation_valid,
        }

    def to_summary_markdown(self) -> str:
        lines = [
            "# Full Eval",
            "",
            f"- Status: `{self.status}`",
            f"- Report dir: `{self.report_dir}`",
            f"- Provider: `{self.provider}`",
            f"- Model: `{self.model or 'default'}`",
            f"- Started: `{self.started_at}`",
            f"- Finished: `{self.finished_at}`",
            f"- Requested skills: `{len(self.requested_skills)}`",
            f"- Completed skills: `{len(self.completed_skills)}`",
            f"- Failed skills: `{len(self.failed_skills)}`",
            f"- Total cases: `{self.total_case_count}`",
        ]
        if self.verification_state is not None:
            lines.append(f"- Verification: `{self.verification_state}`")
        if self.evidence_valid is not None:
            lines.append(f"- Evidence valid: `{self.evidence_valid}`")
        lines.extend(
            [
                "",
                "## Summary",
                "",
                self.summary or "No summary recorded.",
                "",
                "## Skill Results",
                "",
            ]
        )
        for report in self.skill_reports:
            score_text = "n/a" if report.average_score is None else str(report.average_score)
            lines.append(
                f"- `{report.skill}`: `{report.status}` score `{score_text}` "
                f"cases `{report.case_count}`"
            )
        if self.errors:
            lines.extend(["", "## Errors", ""])
            lines.extend(f"- {error}" for error in self.errors)
        return "\n".join(lines) + "\n"


def aggregate_validity(values: list[bool | None]) -> bool | None:
    if False in values:
        return False
    return True if values and None not in values else None


def aggregate_verification_state(states: tuple[str | None, ...]) -> str | None:
    concrete_states = [state for state in states if state is not None]
    if not concrete_states:
        return None
    if "invalid_grading" in concrete_states:
        return "invalid_grading"
    if "inconclusive" in concrete_states:
        return "inconclusive"
    return "verified"
