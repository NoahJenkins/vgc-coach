from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github/workflows/delete-merged-branches.yml"

# Answers `gh api` and `gh pr list` from STATE, applying --jq with the real jq.
FAKE_GH = """#!/usr/bin/env python3
import json, os, subprocess, sys
state = json.load(open(os.environ["STATE"]))
args = sys.argv[1:]
flag = lambda name: args[args.index(name) + 1] if name in args else None
if args[0] == "api":
    data = [{"name": n, "commit": {"sha": s}} for n, s in state["branches"].items()]
else:
    data = [
        pr for pr in state["prs"]
        if pr["state"] == flag("--state")
        and flag("--head") in (None, pr["head"])
        and flag("--base") in (None, pr["base"])
    ]
sys.exit(subprocess.run(["jq", "-r", flag("--jq")], input=json.dumps(data), text=True).returncode)
"""
FAKE_GIT = """#!/usr/bin/env bash
if [ "$1" = push ]; then echo "$2 $4" >> "$PUSHES"; fi
"""


def pull(number, head, sha, state="merged", base="main", fork=False):
    return {
        "number": number,
        "head": head,
        "headRefOid": sha,
        "state": state,
        "base": base,
        "isCrossRepository": fork,
    }


class DeleteMergedBranchesTests(unittest.TestCase):
    def setUp(self):
        self.workflow = yaml.safe_load(WORKFLOW.read_text())
        self.job = self.workflow["jobs"]["delete"]

    def deleted(self, branches, prs):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, body in (("gh", FAKE_GH), ("git", FAKE_GIT)):
                (root / name).write_text(body)
                (root / name).chmod(0o755)
            (root / "state.json").write_text(json.dumps({"branches": branches, "prs": prs}))
            (root / "pushes").touch()
            subprocess.run(
                ["bash", "-c", self.job["steps"][0]["run"]],
                check=True,
                capture_output=True,
                cwd=root,
                env={
                    **os.environ,
                    "PATH": f"{root}:{os.environ['PATH']}",
                    "GH_TOKEN": "token",
                    "GITHUB_REPOSITORY": "owner/repo",
                    "STATE": str(root / "state.json"),
                    "PUSHES": str(root / "pushes"),
                },
            )
            return (root / "pushes").read_text().splitlines()

    def test_deletes_only_an_unchanged_branch_of_a_merged_pull_request(self):
        branches = {
            "main": "a0",
            "merged": "a1",
            "moved-after-merge": "a2",
            "never-proposed": "a3",
            "still-open": "a4",
            "reopened": "a5",
            "stack-base": "a6",
            "fork-name": "a7",
        }
        prs = [
            pull(1, "main", "a0"),
            pull(2, "merged", "a1"),
            pull(3, "moved-after-merge", "older"),
            pull(4, "still-open", "a4", state="open"),
            pull(5, "reopened", "a5"),
            pull(6, "reopened", "a5", state="open"),
            pull(7, "stack-base", "a6"),
            pull(8, "child", "a8", state="open", base="stack-base"),
            pull(9, "fork-name", "a7", fork=True),
        ]

        self.assertEqual(
            self.deleted(branches, prs),
            ["--force-with-lease=refs/heads/merged:a1 :refs/heads/merged"],
        )

    def test_runs_only_from_main_with_the_least_permissions(self):
        triggers = self.workflow.get("on", self.workflow.get(True))

        self.assertEqual(set(triggers), {"schedule", "workflow_dispatch"})
        self.assertEqual(self.job["if"], "github.ref == 'refs/heads/main'")
        self.assertEqual(self.workflow["permissions"], {})
        self.assertEqual(
            self.job["permissions"], {"contents": "write", "pull-requests": "read"}
        )


if __name__ == "__main__":
    unittest.main()
