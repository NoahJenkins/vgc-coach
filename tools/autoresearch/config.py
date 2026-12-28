from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

LiveResearchPolicy = Literal["off", "conditional", "required"]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT_ROOT = REPO_ROOT / ".artifacts" / "autoresearch"

PRIORITY_SKILLS: tuple[str, ...] = (
    "vgc-meta-research",
    "vgc-team-builder",
    "vgc-team-audit",
    "vgc-lead-planner",
    "vgc-battle-review",
)

@dataclass(frozen=True)
class SkillConfig:
    name: str
    fixture_slug: str
    live_research_policy: LiveResearchPolicy

    @property
    def skill_file(self) -> Path:
        return REPO_ROOT / "skills" / self.name / "SKILL.md"

    @property
    def docs_dir(self) -> Path:
        return REPO_ROOT / "docs" / "skills" / self.name

    @property
    def fixture_dir(self) -> Path:
        return REPO_ROOT / "data" / "fixtures" / "evals" / self.fixture_slug

    @property
    def rubric_file(self) -> Path:
        return REPO_ROOT / "data" / "rubrics" / f"{self.fixture_slug}-rubric.md"


def _skill(name: str, live_research_policy: LiveResearchPolicy) -> SkillConfig:
    return SkillConfig(
        name=name,
        fixture_slug=name.removeprefix("vgc-"),
        live_research_policy=live_research_policy,
    )


SKILL_CONFIGS: dict[str, SkillConfig] = {
    "vgc-meta-research": _skill("vgc-meta-research", "required"),
    "vgc-team-builder": _skill("vgc-team-builder", "conditional"),
    "vgc-team-audit": _skill("vgc-team-audit", "conditional"),
    "vgc-lead-planner": _skill("vgc-lead-planner", "conditional"),
    "vgc-battle-review": _skill("vgc-battle-review", "conditional"),
    "vgc-format-verifier": _skill("vgc-format-verifier", "required"),
    "vgc-source-verifier": _skill("vgc-source-verifier", "required"),
    "vgc-calcs-assistant": _skill("vgc-calcs-assistant", "off"),
    "vgc-opponent-scout": _skill("vgc-opponent-scout", "conditional"),
    "vgc-practice-journal": _skill("vgc-practice-journal", "off"),
}


def positive_int(raw_value: str) -> int:
    value = int(raw_value)
    if value < 1:
        raise ValueError
    return value


def add_run_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--date", default=None, help="Run date override in YYYY-MM-DD format")
    parser.add_argument(
        "--provider",
        choices=("github-token", "byok-openai"),
        default="github-token",
        help="Copilot SDK auth/provider mode",
    )
    parser.add_argument("--model", default=None, help="Model override")
    parser.add_argument(
        "--case-limit",
        type=positive_int,
        default=None,
        help="Limit evals to the first N cases for smoke testing",
    )
    parser.add_argument(
        "--session-timeout",
        type=float,
        default=900.0,
        help="Per-model-call timeout in seconds",
    )
    parser.add_argument(
        "--report-dir",
        default=str(DEFAULT_REPORT_ROOT),
        help="Base report directory",
    )


def parse_run_date(raw_date: str | None) -> date:
    if not raw_date:
        return datetime.now().date()
    return date.fromisoformat(raw_date)


def get_skill_config(skill_name: str) -> SkillConfig:
    try:
        return SKILL_CONFIGS[skill_name]
    except KeyError as exc:
        known = ", ".join(sorted(SKILL_CONFIGS))
        raise ValueError(f"Unknown skill '{skill_name}'. Known skills: {known}") from exc


def choose_skill(skill_name: str | None, run_date: date) -> SkillConfig:
    if skill_name and skill_name != "auto":
        return get_skill_config(skill_name)

    epoch = date(2026, 1, 1)
    index = (run_date - epoch).days % len(PRIORITY_SKILLS)
    return get_skill_config(PRIORITY_SKILLS[index])
