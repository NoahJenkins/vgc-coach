#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from autoresearch.config import add_run_arguments, choose_skill, parse_run_date
from autoresearch.standalone import run_standalone_eval


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate one vgc-coach skill against fixed cases.")
    parser.add_argument("--skill", default="auto", help="Skill name or auto")
    add_run_arguments(parser)
    return parser.parse_args(argv)


async def main() -> int:
    args = parse_args()
    run_date = parse_run_date(args.date)
    config = choose_skill(args.skill, run_date)
    report_dir = Path(args.report_dir) / run_date.isoformat() / config.name / "standalone-eval"
    result = await run_standalone_eval(
        config=config,
        provider_name=args.provider,
        model=args.model,
        case_limit=args.case_limit,
        session_timeout=args.session_timeout,
        report_dir=report_dir,
    )
    result_path = report_dir / "result.json"
    print(result_path)
    return 0 if result.status == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
