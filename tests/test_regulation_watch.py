from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def feed_item(entry_id: str, title: str, *, rom=("CHP",), kind="Regulations", pub=100):
    return {
        "id": entry_id,
        "title": title,
        "kindTxt": kind,
        "stAt": 10,
        "endAt": "20",
        "pubAt": pub,
        "link": f"page/{entry_id}.html",
        "linkRom": list(rom),
    }


def workflow_triggers(workflow: dict) -> dict:
    return workflow.get("on", workflow.get(True, {}))


class RegulationFeedTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("regulation_watch")

    def test_only_champions_regulation_entries_are_tracked(self):
        feed = {
            "data": [
                feed_item("900", "Regulation Set M-D"),
                feed_item("700", "Regulation Set I", rom=("SC", "VI"), kind="Other Games"),
                feed_item("860", "Face a Mighty Hydreigon!", kind="Other Games"),
                feed_item("816", "Regulation Set M-C (Updated on September 9)"),
            ]
        }

        entries = self.module.champions_regulation_entries(feed)

        self.assertEqual([entry["id"] for entry in entries], ["816", "900"])
        self.assertEqual(entries[0]["endAt"], 20)

    def test_feed_without_champions_regulations_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "format may have changed"):
            self.module.champions_regulation_entries(
                {"data": [feed_item("1", "News", kind="Other Games")]}
            )
        with self.assertRaisesRegex(ValueError, "data list"):
            self.module.champions_regulation_entries({"items": []})

    def test_compare_reports_new_and_changed_entries_with_stable_signature(self):
        baseline = self.module.champions_regulation_entries(
            {"data": [feed_item("816", "Regulation Set M-C")]}
        )
        live = self.module.champions_regulation_entries(
            {
                "data": [
                    feed_item("816", "Regulation Set M-C (Updated)", pub=200),
                    feed_item("900", "Regulation Set M-D"),
                ]
            }
        )

        first = self.module.compare_entries(baseline, live)
        second = self.module.compare_entries(baseline, live)
        unchanged = self.module.compare_entries(live, live)

        self.assertEqual([entry["id"] for entry in first["new"]], ["900"])
        self.assertEqual(first["changed"][0]["changes"]["pubAt"], [100, 200])
        self.assertEqual(first["signature"], second["signature"])
        self.assertEqual(len(first["signature"]), 12)
        self.assertEqual(unchanged, {"new": [], "changed": [], "signature": None})

    def test_checked_in_baseline_matches_the_feed_entry_shape(self):
        payload = json.loads((REPO_ROOT / self.module.BASELINE_PATH).read_text())

        self.assertEqual(payload["feed_url"], self.module.FEED_URL)
        for entry in payload["entries"]:
            self.assertEqual(set(entry), {"id", *self.module.TRACKED_FIELDS})


class RegulationFetchBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("regulation_watch")

    def test_only_https_allowlisted_hosts_are_fetched(self):
        for url in (
            "http://news.pokemon-home.com/en/json/list.json",
            "https://www.pokemon.com/uk/news",
            "https://news.pokemon-home.com.evil.example/en/json/list.json",
            "file:///etc/passwd",
        ):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "non-allowlisted"):
                self.module.fetch(url)

    def test_redirects_to_other_hosts_are_refused(self):
        handler = self.module._AllowlistRedirectHandler()
        with self.assertRaisesRegex(ValueError, "non-allowlisted"):
            handler.redirect_request(None, None, 302, "Found", {}, "https://example.com/")

    def test_page_text_drops_scripts_and_keeps_links(self):
        text, links = self.module.extract_page(
            "<html><script>ignore()</script><p>Duration</p><p>Sept&nbsp;9</p>"
            '<a href="https://web-view.app.pokemonchampions.jp/x/pokemon.html">Eligible</a></html>'
        )

        self.assertEqual(text, "Duration\nSept 9\nEligible")
        self.assertEqual(links, ["https://web-view.app.pokemonchampions.jp/x/pokemon.html"])

    def test_eligible_pokemon_are_read_from_the_embedded_array(self):
        page = 'const pokemons = [["0003-000",1,"Venusaur"],["0006-000",0,"Charizard"]];'

        self.assertEqual(self.module.extract_eligible_pokemon(page), ["Venusaur"])
        self.assertEqual(self.module.extract_eligible_pokemon("<p>none</p>"), [])

    def test_eligible_held_items_are_read_from_the_official_list(self):
        page = "<h1>Eligible Held Items</h1><div><p>・Cheri Berry</p><p>・King’s Rock</p></div>"

        self.assertEqual(
            self.module.extract_eligible_held_items(page), ["Cheri Berry", "King’s Rock"]
        )
        self.assertEqual(self.module.extract_eligible_held_items("<p>none</p>"), [])


class SourceRefreshTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("regulation_watch")

    def write_repo(self, root: Path, fetched_at: str) -> None:
        snapshots = root / "data/snapshots"
        snapshots.mkdir(parents=True)
        (snapshots / "champions-reg-m-c-x.json").write_text(
            json.dumps(
                {
                    "temporal_status": "current",
                    "format": {"active_window": {"end": "2026-12-02T01:59:00Z"}},
                    "sources": [{"fetched_at": fetched_at}],
                }
            )
        )
        registry = root / self.module.REGISTRY_PATH
        registry.parent.mkdir(parents=True)
        registry.write_text(
            yaml.safe_dump(
                {
                    "sources": [
                        {
                            "role": "official_regulation",
                            "temporal_status": "current",
                            "canonical_url": "https://example.test/rules",
                            "freshness": {"max_age_days": 30},
                        }
                    ]
                }
            )
        )

    def test_refresh_is_due_early_enough_for_two_scheduled_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_repo(root, "2026-10-01T00:00:00Z")

            early = self.module.source_refresh_status(
                root, datetime(2026, 10, 22, 23, tzinfo=timezone.utc)
            )
            due = self.module.source_refresh_status(
                root, datetime(2026, 10, 23, tzinfo=timezone.utc)
            )

        self.assertFalse(early["due"])
        self.assertTrue(due["due"])
        self.assertEqual(due["due_at"], "2026-10-31T00:00:00Z")

    def test_refresh_is_not_due_after_the_window_ends(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_repo(root, "2026-10-01T00:00:00Z")

            ended = self.module.source_refresh_status(
                root, datetime(2026, 12, 3, tzinfo=timezone.utc)
            )

        self.assertFalse(ended["due"])


class RefreshSourceTests(unittest.TestCase):
    NOW = datetime(2026, 10, 25, 9, 23, 5, tzinfo=timezone.utc)
    LIST_URL = "https://web-view.app.pokemonchampions.jp/x/item.html"

    def setUp(self):
        self.module = load_module("regulation_watch")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        self.out = Path(tmp.name) / "evidence"
        page_url = self.module.NEWS_BASE_URL + "page/900.html"
        self.pages = {
            self.module.FEED_URL: json.dumps({"data": [feed_item("900", "Regulation Set M-D")]}),
            page_url: f'<p>Turn Time: 45 seconds</p><a href="{self.LIST_URL}">Items</a>',
            self.LIST_URL: "<p>・Cheri Berry</p>",
        }
        self.page_url = page_url

        self.snapshot = self.root / "data/snapshots/champions-reg-m-d-2026-10-01.json"
        self.snapshot.parent.mkdir(parents=True)
        self.snapshot.write_text(
            json.dumps(
                {
                    "snapshot_id": "champions-reg-m-d-2026-10-01",
                    "temporal_status": "current",
                    "generated_at": "2026-10-01T00:00:00Z",
                    "verified_on": "2026-10-01",
                    "format": {"active_window": {"end": "2026-12-02T01:59:00Z"}},
                    "sources": [{"fetched_at": "2026-10-01T00:00:00Z"}],
                },
                indent=2,
            )
        )
        registry = self.root / self.module.REGISTRY_PATH
        registry.parent.mkdir(parents=True)
        registry.write_text(
            yaml.safe_dump(
                {
                    "sources": [
                        {
                            "role": "official_regulation",
                            "temporal_status": "current",
                            "canonical_url": page_url,
                            "freshness": {"max_age_days": 30},
                        }
                    ]
                }
            )
        )
        entries = self.module.champions_regulation_entries(
            json.loads(self.pages[self.module.FEED_URL])
        )
        self.module.write_baseline(self.root, entries, "2026-10-01")
        with mock.patch.object(self.module, "fetch", self.fetch):
            self.module.collect_evidence(entries, self.root / self.module.EVIDENCE_ROOT)
        self.before = self.snapshot.read_text()

    def fetch(self, url: str) -> bytes:
        page = self.pages[url]
        if isinstance(page, Exception):
            raise page
        return page.encode()

    def refresh(self) -> list[str]:
        with mock.patch.object(self.module, "fetch", self.fetch):
            return self.module.refresh_source(self.root, self.out, self.NOW)

    def test_identical_pages_move_only_the_two_check_dates(self):
        self.assertEqual(self.refresh(), [])

        expected = self.before.replace(
            '"fetched_at": "2026-10-01T00:00:00Z"', '"fetched_at": "2026-10-25T09:23:05Z"'
        ).replace('"verified_on": "2026-10-01"', '"verified_on": "2026-10-25"')
        self.assertEqual(self.snapshot.read_text(), expected)

    def test_changed_missing_or_empty_pages_are_reported_and_not_recorded(self):
        cases = {
            "changed": (self.page_url, self.pages[self.page_url].replace("45", "60"), "+Turn Time: 60"),
            "empty": (self.page_url, "", "-Turn Time: 45 seconds"),
            "list without items": (self.LIST_URL, "<p>Maintenance</p>", "not found on the live page"),
        }
        for name, (url, page, expected) in cases.items():
            with self.subTest(name), mock.patch.dict(self.pages, {url: page}):
                differences = self.refresh()
                self.assertIn(expected, "\n".join(differences))
                self.assertIn(expected, self.module.render_refresh_issue(differences))
                self.assertEqual(self.snapshot.read_text(), self.before)

    def test_failed_fetch_or_feed_change_stops_the_refresh(self):
        changed_feed = json.dumps({"data": [feed_item("900", "Regulation Set M-D", pub=200)]})
        for url, page, error in (
            (self.LIST_URL, OSError("HTTP 503"), OSError),
            (self.module.FEED_URL, changed_feed, ValueError),
        ):
            with self.subTest(url=url), mock.patch.dict(self.pages, {url: page}):
                with self.assertRaises(error):
                    self.refresh()
                self.assertEqual(self.snapshot.read_text(), self.before)

    def test_evidence_nobody_committed_does_not_count_as_unchanged(self):
        for path in (self.root / self.module.EVIDENCE_ROOT).iterdir():
            path.unlink()

        self.assertEqual(len(self.refresh()), 2)
        self.assertEqual(self.snapshot.read_text(), self.before)

    def test_evidence_command_requires_both_official_lists(self):
        report = self.root / "report.json"
        entry = feed_item("900", "Regulation Set M-D")
        report.write_text(json.dumps({"new": [entry], "changed": [], "feed_entries": [entry]}))
        pokemon = 'const pokemons = [["0003-000",1,"Venusaur"]];'

        for page, expected in ((pokemon, 0), ("<p>Maintenance</p>", 2)):
            pages = {
                self.page_url: f'<a href="{self.LIST_URL}">Items</a><a href="{self.LIST_URL}?p">P</a>',
                f"{self.LIST_URL}?p": page,
            }
            with (
                self.subTest(page=page),
                mock.patch.dict(self.pages, pages),
                mock.patch.object(self.module, "fetch", self.fetch),
                mock.patch("sys.stdout"),
                mock.patch("sys.stderr"),
            ):
                arguments = ["evidence", "--report", str(report), "--out", str(self.out / str(expected))]
                self.assertEqual(self.module.main(arguments), expected)

    def test_the_current_source_has_checked_in_evidence(self):
        _path, snapshot = self.module._current_snapshot(REPO_ROOT)
        entry_id = snapshot["sources"][0]["url"].rsplit("/", 1)[1].removesuffix(".html")
        page = REPO_ROOT / self.module.EVIDENCE_ROOT / f"official-page-{entry_id}.md"

        self.assertTrue(page.is_file(), "the refresh needs the current page's evidence")


class DraftTimingTests(unittest.TestCase):
    def test_new_regulation_waits_for_the_current_window_to_end(self):
        ready = load_module("regulation_watch").ready_to_draft
        snapshot = {"format": {"active_window": {"end": "2026-12-02T01:59:00Z"}}}
        announced = datetime(2026, 11, 26, tzinfo=timezone.utc)
        started = datetime(2026, 12, 3, tzinfo=timezone.utc)
        new = {"new": [{"id": "878"}], "changed": []}
        changed = {"new": [], "changed": [{"id": "816"}]}

        self.assertFalse(ready(new, snapshot, announced))
        self.assertTrue(ready(new, snapshot, started))
        self.assertTrue(ready(changed, snapshot, announced))
        self.assertFalse(ready({"new": [], "changed": []}, snapshot, started))

    def test_issue_asks_for_a_person_when_the_current_rules_change_before_a_successor(self):
        render = load_module("regulation_watch").render_issue_body
        new = {**feed_item("900", "Regulation Set M-E"), "stAt": 10, "endAt": 20}
        changed = {"id": "878", "title": "Regulation Set M-D", "changes": {"pubAt": [1, 2]}}
        report = {"feed_url": "f", "checked_at": "t", "signature": "s", "draft_ready": False}

        both = render({**report, "new": [new], "changed": [changed]})
        only_new = render({**report, "new": [new], "changed": []})

        self.assertIn("needs a person now", both)
        self.assertNotIn("needs a person now", only_new)


class DrafterScopeTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module("draft_regulation_update")

    def test_write_scope_covers_runbook_artifacts_only(self):
        roots = self.module.allowed_write_roots()
        allowed = (
            "data/snapshots/champions-reg-m-d-2026-12-01.json",
            "docs/skills/shared/references/champions-reg-m-d-legality.md",
            "docs/skills/shared/references/live-source-registry.yaml",
            "data/fixtures/battle-state-v1.example.json",
            "skills/vgc-team-builder/SKILL.md",
            ".opencode/skills/opencode-vgc-team-audit/SKILL.md",
            "tests/test_ingest_battle_state.py",
        )
        denied = (
            "tests/test_format_freshness.py",
            "data/official-regulation-feed.json",
            "data/official-evidence/official-page-900.md",
            "data/fixtures/evals/team-audit/case-01.md",
            "skills/vgc-team-builder/notes.md",
            "plugins/vgc-coach-claude/README.md",
            "site/src/generated/trustData.ts",
            "tools/regulation_watch.py",
            ".github/workflows/regulation-watch.yml",
            "tests/test_regulation_watch.py",
        )

        self.assertEqual(self.module.out_of_scope_paths(list(allowed), roots), [])
        self.assertEqual(self.module.out_of_scope_paths(list(denied), roots), list(denied))

    def test_prompt_lists_changes_and_evidence(self):
        prompt = self.module.build_prompt(
            {
                "new": [{"id": "900", "title": "Regulation Set M-D"}],
                "changed": [
                    {"id": "816", "title": "Regulation Set M-C", "changes": {"endAt": [1, 2]}}
                ],
            },
            [Path("official-page-900.md")],
        )

        self.assertIn("New entry 900: Regulation Set M-D", prompt)
        self.assertIn("Updated entry 816: Regulation Set M-C (changed: endAt)", prompt)
        self.assertIn("official-page-900.md", prompt)


    def run_draft(self, *, edits: bool, repair: bool = False) -> int:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for command in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t"]):
                subprocess.run(["git", *command], cwd=root, check=True)
            snapshot = root / "data/snapshots/current.json"
            snapshot.parent.mkdir(parents=True)
            snapshot.write_text("{}")
            subprocess.run(["git", "add", "-A"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "x"], cwd=root, check=True)
            outside = tempfile.TemporaryDirectory()
            self.addCleanup(outside.cleanup)
            out = Path(outside.name)
            (out / "evidence").mkdir()
            (out / "evidence/page.md").write_text("page")
            (out / "report.json").write_text(json.dumps({"signature": "s", "new": [], "changed": []}))
            (out / "validate.log").write_text("failed")

            async def session(**_options):
                if edits:
                    snapshot.write_text('{"changed": true}')
                # The session asked to write in both cases; only the tree shows an edit.
                return SimpleNamespace(final_text="done", write_paths=("data/snapshots/current.json",))

            args = argparse.Namespace(
                report=out / "report.json",
                evidence_dir=out / "evidence",
                summary=out / "summary.md",
                validation_log=out / "validate.log" if repair else None,
                provider="github-token",
                model="m",
                session_timeout=1.0,
            )
            roots = (root / "data/snapshots",)
            with (
                mock.patch.object(self.module, "REPO_ROOT", root),
                mock.patch("autoresearch.policy.REPO_ROOT", root),
                mock.patch.object(self.module, "allowed_write_roots", return_value=roots),
                mock.patch.object(self.module, "run_session", session),
                mock.patch("sys.stderr"),
            ):
                return asyncio.run(self.module.draft(args))

    def test_first_pass_without_an_edit_fails_so_a_person_reviews_the_change(self):
        self.assertEqual(self.run_draft(edits=True), 0)
        self.assertEqual(self.run_draft(edits=False), 1)
        self.assertEqual(self.run_draft(edits=False, repair=True), 0)


GH_STUB = """#!/usr/bin/env bash
echo "$*" >> "$GH_LOG"
if [ "$1 $2" = "pr list" ]; then
  while [ "$#" -gt 0 ]; do
    if [ "$1" = "--jq" ]; then filter="$2"; fi
    shift
  done
  printf '%s' "$OPEN_PRS" | jq -r "$filter"
elif [ "$1 $2" = "pr create" ]; then
  echo "https://github.com/o/r/pull/50"
fi
"""


class PublishScriptTests(unittest.TestCase):
    """Run the real script with a local remote and a stub `gh`."""

    def publish(self, files: dict[str, str], *, open_prs=(), validation="success"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        repo, remote, log = base / "repo", base / "remote.git", base / "gh.log"
        (base / "bin").mkdir()
        (base / "bin/gh").write_text(GH_STUB)
        (base / "bin/gh").chmod(0o755)
        (base / "body.md").write_text("body")
        log.touch()
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        identity = ["-c", "user.name=t", "-c", "user.email=t"]
        subprocess.run(
            ["git", *identity, "commit", "-q", "--allow-empty", "-m", "x"], cwd=repo, check=True
        )
        for name, text in files.items():
            (repo / name).write_text(text)
        result = subprocess.run(
            ["bash", str(REPO_ROOT / "tools/open_automation_pr.sh")],
            cwd=repo,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "PATH": f"{base / 'bin'}:{os.environ['PATH']}",
                "GH_LOG": str(log),
                "OPEN_PRS": json.dumps(list(open_prs)),
                "GH_TOKEN": "t",
                "GITHUB_REPOSITORY": "o/r",
                "GITHUB_OUTPUT": str(base / "output"),
                "BRANCH": "automation/x",
                "TITLE": "title",
                "BODY_FILE": str(base / "body.md"),
                "VALIDATION": validation,
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": f"url.{remote}.insteadOf",
                "GIT_CONFIG_VALUE_0": "https://x-access-token:t@github.com/o/r.git",
            },
        )
        pushed = subprocess.run(
            ["git", "branch", "--list"], cwd=remote, capture_output=True, text=True, check=True
        ).stdout
        return result, pushed, log.read_text()

    def test_credential_check_reads_the_whole_change(self):
        token = "ghp_" + "FAKE" * 9
        large = "filler line\n" * 30_000
        for files in ({"a.txt": token}, {"a.txt": token, "b.txt": large}, {"a.txt": large + token}):
            with self.subTest(size=sum(map(len, files.values()))):
                result, pushed, calls = self.publish(files)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("credential-like", result.stderr)
                self.assertEqual((pushed, calls), ("", ""))

        result, pushed, _calls = self.publish({"b.txt": large})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("automation/x", pushed)

    def test_only_a_pull_request_from_this_repository_is_reused(self):
        other = {"url": "https://github.com/o/r/pull/7", "isCrossRepository": True}
        own = {"url": "https://github.com/o/r/pull/8", "isCrossRepository": False}

        _result, _pushed, calls = self.publish({"a.txt": "a"}, open_prs=[other])
        self.assertNotIn("pull/7", calls)
        self.assertIn("pr create", calls)
        self.assertIn("pr merge https://github.com/o/r/pull/50 --auto", calls)

        _result, _pushed, calls = self.publish({"a.txt": "a"}, open_prs=[other, own])
        self.assertNotIn("pull/7", calls)
        self.assertNotIn("pr create", calls)
        self.assertIn("pr merge https://github.com/o/r/pull/8 --auto", calls)

    def test_failed_validation_returns_an_open_pull_request_to_draft(self):
        own = {"url": "https://github.com/o/r/pull/8", "isCrossRepository": False}

        _result, _pushed, calls = self.publish(
            {"a.txt": "a"}, open_prs=[own], validation="failure"
        )

        self.assertIn("pr ready https://github.com/o/r/pull/8 --undo", calls)
        self.assertNotIn("pr merge", calls)


class RegulationWatchWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.workflow = yaml.safe_load(
            (REPO_ROOT / ".github/workflows/regulation-watch.yml").read_text()
        )

    def test_schedule_runs_on_protected_main_without_day_of_month_steps(self):
        triggers = workflow_triggers(self.workflow)

        self.assertEqual(len(triggers["schedule"]), 1)
        fields = triggers["schedule"][0]["cron"].split()
        # `*/n` on day-of-month fires on back-to-back days at month end.
        self.assertEqual(fields[2], "*")
        self.assertIn("workflow_dispatch", triggers)
        self.assertEqual(self.workflow["permissions"], {"contents": "read"})
        for job in self.workflow["jobs"].values():
            self.assertIn("github.ref == 'refs/heads/main'", job["if"])

    def test_copilot_secret_reaches_only_the_draft_step(self):
        text = (REPO_ROOT / ".github/workflows/regulation-watch.yml").read_text()
        watch_steps = self.workflow["jobs"]["watch"]["steps"]
        draft_steps = self.workflow["jobs"]["draft"]["steps"]
        secret_steps = [
            step["name"]
            for step in draft_steps
            if "secrets." in json.dumps(step.get("env", {}))
        ]

        self.assertEqual(text.count("secrets."), 2)
        self.assertNotIn("secrets.", json.dumps(watch_steps))
        self.assertEqual(
            secret_steps,
            ["Draft the transition with Copilot", "Repair a failing draft with Copilot"],
        )

    def test_workflow_and_drafter_share_the_default_model(self):
        default_model = load_module("draft_regulation_update").DEFAULT_MODEL
        draft_steps = self.workflow["jobs"]["draft"]["steps"]
        models = {
            step["env"]["DRAFT_MODEL"]
            for step in draft_steps
            if "DRAFT_MODEL" in step.get("env", {})
        }

        self.assertEqual(
            models, {f"${{{{ vars.REGULATION_DRAFT_MODEL || '{default_model}' }}}}"}
        )

    def test_validation_steps_fail_on_validator_errors_and_repair_runs_once(self):
        steps = {step["name"]: step for step in self.workflow["jobs"]["draft"]["steps"]}

        for name in ("Validate the draft", "Regenerate and revalidate the repaired draft"):
            with self.subTest(step=name):
                self.assertIn("set -euo pipefail", steps[name]["run"])
                self.assertTrue(steps[name]["continue-on-error"])
        self.assertEqual(
            steps["Repair a failing draft with Copilot"]["if"],
            "steps.validate.outcome == 'failure'",
        )
        self.assertIn("--validation-log", steps["Repair a failing draft with Copilot"]["run"])
        self.assertEqual(
            steps["Push the branch and open the pull request"]["env"]["VALIDATION"],
            "${{ steps.validate.outcome == 'failure' && steps.revalidate.outcome "
            "|| steps.validate.outcome }}",
        )
        self.assertEqual(
            self.workflow["jobs"]["draft"]["permissions"],
            {
                "contents": "write",
                "pull-requests": "write",
                "issues": "write",
                "actions": "write",
            },
        )

    def test_a_draft_that_cannot_be_regenerated_reaches_the_repair_pass(self):
        steps = {step["name"]: step for step in self.workflow["jobs"]["draft"]["steps"]}
        builds = "python3 tools/build_plugins.py build"

        self.assertIn(builds, steps["Validate the draft"]["run"])
        self.assertNotIn(builds, steps["Record the reviewed feed and evidence"]["run"])

    def run_step(self, job: str, name: str, stubs: dict[str, str], cwd: Path, **env: str):
        step = next(s for s in self.workflow["jobs"][job]["steps"] if s.get("name") == name)
        (cwd / "bin").mkdir()
        for command, body in stubs.items():
            (cwd / "bin" / command).write_text(f"#!/usr/bin/env bash\n{body}\n")
            (cwd / "bin" / command).chmod(0o755)
        output = cwd / "output"
        output.touch()
        result = subprocess.run(
            ["bash", "-c", step["run"]],
            cwd=cwd,
            capture_output=True,
            text=True,
            env={
                "PATH": f"{cwd / 'bin'}:{os.environ['PATH']}",
                "GITHUB_REPOSITORY": "o/r",
                "GITHUB_OUTPUT": str(output),
                **env,
            },
        )
        return result, output.read_text()

    def test_draft_branch_lookup_separates_absent_from_failed(self):
        for status, returncode, output in (
            (0, 0, "exists=true\n"),
            (2, 0, "exists=false\n"),
            (128, 1, ""),
        ):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                result, written = self.run_step(
                    "watch",
                    "Check for an existing draft branch",
                    {"git": f"exit {status}"},
                    Path(tmp),
                    SIGNATURE="abc",
                )
                self.assertEqual((result.returncode, written), (returncode, output))

    def test_refresh_issue_stays_open_until_the_source_is_refreshed(self):
        stub = """if [ "$2" = list ]; then echo "7 Regulation watch: official source refresh due $LISTED"
else echo "$*" >&2; fi"""
        for listed, closed in (("2027-01-22", False), ("2026-12-01", True)):
            with self.subTest(listed=listed), tempfile.TemporaryDirectory() as tmp:
                result, _output = self.run_step(
                    "watch",
                    "Close regulation issues that no longer apply",
                    {"gh": stub},
                    Path(tmp),
                    SIGNATURE="",
                    DUE_AT="2027-01-22",
                    WINDOW_DUE="false",
                    ENDS_AT="2027-03-03",
                    LISTED=listed,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("issue close 7" in result.stderr, closed)

    def test_new_evidence_replaces_every_file_of_the_same_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collected = root / ".artifacts/regulation-watch/evidence"
            committed = root / "data/official-evidence"
            collected.mkdir(parents=True)
            committed.mkdir(parents=True)
            (collected / "official-page-878.md").write_text("new")
            for name in ("official-page-878.md", "eligible-pokemon-878.json", "official-page-8.md"):
                (committed / name).write_text("old")

            result, _output = self.run_step(
                "draft", "Record the reviewed feed and evidence", {"python3": "exit 0"}, root
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                {path.name: path.read_text() for path in committed.iterdir()},
                {"official-page-878.md": "new", "official-page-8.md": "old"},
            )

    def test_failed_drafter_is_recorded_and_not_retried_every_run(self):
        draft = self.workflow["jobs"]["draft"]
        failure_step = next(
            step
            for step in draft["steps"]
            if step.get("name") == "Record the drafter failure on the watch issue"
        )

        # Only a run that reached the paid Copilot step is recorded as failed.
        self.assertTrue(failure_step["if"].startswith("failure()"))
        self.assertIn("steps.drafter.outcome", failure_step["if"])
        self.assertIn("draft-failed", failure_step["run"])
        self.assertIn("gh issue comment", failure_step["run"])
        self.assertIn("needs.watch.outputs.draft_failed != 'true'", draft["if"])
        self.assertIn("draft_failed", self.workflow["jobs"]["watch"]["outputs"])

    def test_watch_opens_a_window_end_issue(self):
        steps = self.workflow["jobs"]["watch"]["steps"]
        step = next(s for s in steps if s["name"] == "Open or update the window-end issue")

        self.assertIn("check_format_freshness.py --window-report", step["run"])
        self.assertIn("gh issue create", step["run"])

    def test_draft_refuses_a_feed_that_changed_between_jobs(self):
        steps = {s["name"]: s for s in self.workflow["jobs"]["draft"]["steps"]}
        recheck = steps["Recheck the feed and collect official evidence"]

        self.assertIn("SIGNATURE", recheck["env"])
        self.assertIn('"$current" != "$SIGNATURE"', recheck["run"])

    def test_checkouts_do_not_persist_credentials(self):
        for job_name in ("watch", "draft", "refresh"):
            checkout = self.workflow["jobs"][job_name]["steps"][0]
            with self.subTest(job=job_name):
                self.assertTrue(checkout["uses"].startswith("actions/checkout@"))
                self.assertFalse(checkout["with"]["persist-credentials"])

    def test_draft_runs_once_per_change_and_only_a_valid_one_merges_itself(self):
        draft = self.workflow["jobs"]["draft"]
        push_step = next(step for step in draft["steps"] if step["name"].startswith("Push"))

        self.assertIn("needs.watch.outputs.changed == 'true'", draft["if"])
        self.assertIn("needs.watch.outputs.draft_exists != 'true'", draft["if"])
        self.assertIn("needs.watch.outputs.draft_ready == 'true'", draft["if"])
        self.assertEqual(push_step["run"], "bash tools/open_automation_pr.sh")
        script = (REPO_ROOT / "tools/open_automation_pr.sh").read_text()
        opened, valid = script.rsplit('if [ "$VALIDATION" = "success" ]; then', 1)
        self.assertIn("gh pr create", opened)
        self.assertIn("--draft", opened)
        self.assertNotIn("gh pr merge", opened)
        self.assertIn("gh pr merge", valid)
        for started in ("site-ci.yml", "plugin-package-ci.yml", "review-gate.yml"):
            self.assertIn(f"gh workflow run {started}", valid)
            workflow = yaml.safe_load((REPO_ROOT / ".github/workflows" / started).read_text())
            self.assertIn("workflow_dispatch", workflow_triggers(workflow))
        # Only a pull request whose checks this script starts may skip its own;
        # a failed draft needs them when a person marks it ready.
        marked, unmarked = script.split("git commit -q")[1:]
        self.assertIn('-m "[skip ci]"', marked)
        self.assertNotIn("[skip ci]", unmarked)
        self.assertIn('--subject "$TITLE (#${url##*/})"', valid)
        self.assertIn("--body", valid)
        self.assertNotIn("--admin", script)

    def test_refresh_publishes_only_an_unchanged_source_and_reports_the_rest(self):
        refresh = self.workflow["jobs"]["refresh"]
        steps = {step["name"]: step for step in refresh["steps"]}
        unchanged = "steps.recheck.outputs.unchanged == 'true'"
        publish = steps["Push the branch and open the pull request"]
        report = steps["Open or update the source refresh issue"]

        self.assertIn("needs.watch.outputs.changed != 'true'", refresh["if"])
        self.assertIn("needs.watch.outputs.refresh_due == 'true'", refresh["if"])
        for name in ("refresh_due", "refresh_due_at", "refresh_due_date"):
            self.assertIn(name, self.workflow["jobs"]["watch"]["outputs"])
        self.assertEqual(refresh["permissions"], self.workflow["jobs"]["draft"]["permissions"])
        self.assertEqual(steps["Regenerate and validate"]["if"], unchanged)
        self.assertIn("tools/validate.py --scope core", steps["Regenerate and validate"]["run"])
        self.assertEqual(publish["if"], unchanged)
        self.assertEqual(publish["run"], "bash tools/open_automation_pr.sh")
        self.assertTrue(
            publish["env"]["BRANCH"].startswith("automation/regulation-watch/refresh-")
        )
        self.assertTrue(report["if"].startswith("failure()"))
        self.assertIn("steps.recheck.outputs.unchanged == 'false'", report["if"])
        # The watch job closes issues whose title lacks this marker.
        self.assertIn("refresh due $DUE_AT", report["run"])

    def test_dispatched_checks_are_reported_where_the_pull_request_counts_them(self):
        for filename, check in (
            ("site-ci.yml", "site-build"),
            ("plugin-package-ci.yml", "plugin-package-check"),
        ):
            with self.subTest(filename=filename):
                workflow = yaml.safe_load((REPO_ROOT / ".github/workflows" / filename).read_text())
                report = workflow["jobs"]["report-dispatched"]
                self.assertEqual(report["needs"], check)
                self.assertEqual(
                    report["if"], "always() && github.event_name == 'workflow_dispatch'"
                )
                self.assertEqual(report["permissions"], {"statuses": "write"})
                step = report["steps"][0]
                self.assertEqual(
                    step["env"]["STATE"],
                    f"${{{{ needs.{check}.result == 'success' && 'success' || 'failure' }}}}",
                )
                self.assertIn(f"context={check}", step["run"])

    def test_required_checks_start_when_a_draft_is_marked_ready(self):
        for path in (".github/workflows/site-ci.yml", ".github/workflows/plugin-package-ci.yml"):
            workflow = yaml.safe_load((REPO_ROOT / path).read_text())
            with self.subTest(path=path):
                self.assertEqual(
                    workflow_triggers(workflow)["pull_request"]["types"],
                    ["opened", "synchronize", "reopened", "ready_for_review"],
                )


if __name__ == "__main__":
    unittest.main()
