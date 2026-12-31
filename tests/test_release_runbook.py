import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = "docs/maintenance/regulation-transition.md"
SECTION_HEADING = "\n## 4. Ship The Transition\n"

# The runbook must list exactly these commands. The test runs these constants,
# never text from the runbook: a documentation edit must not become code that
# validation and the release workflow run.
GENERATE_COMMANDS = (
    ("tools/build_plugins.py", "build"),
    ("tools/build_plugins.py", "update-release-notes"),
    ("tools/generate_site_trust_data.py", "build"),
)
VALIDATE_COMMAND = ("tools/validate.py",)
# validate.py runs this test, so run the checks that a version bump can break instead.
CHECK_COMMANDS = (
    ("tools/build_plugins.py", "check"),
    ("tools/generate_site_trust_data.py", "check"),
)
EXPECTED_BLOCK = [
    " ".join(("python3", *command)) for command in (*GENERATE_COMMANDS, VALIDATE_COMMAND)
]

# All that the commands read or write, except .agents/, which holds discovery
# links and gets only a new marketplace file.
COPIED_PATHS = (
    ".claude-plugin",
    "LICENSE",
    "RELEASE_NOTES.md",
    "SECURITY.md",
    "VERSION",
    "data",
    "docs",
    "package.json",
    "plugins",
    "site",
    "skills",
    "tools",
)
NOT_COPIED = shutil.ignore_patterns("node_modules", "dist", "__pycache__")

NEW_VERSION = "99.0.0"
NEW_NOTES = {"date": "2099-01-02", "summary": ["New release summary."]}


def release_section(runbook):
    return runbook.split(SECTION_HEADING)[1].split("\n## ")[0]


def check_command_block(runbook):
    blocks = re.findall(r"^ *```.*?\n(.*?)^ *```", release_section(runbook), re.DOTALL | re.MULTILINE)
    commands = [[line.strip() for line in block.splitlines()] for block in blocks]
    if commands != [EXPECTED_BLOCK]:
        raise ValueError(f"Section 4 must list exactly {EXPECTED_BLOCK}, found {commands}")


def copy_without_links(source, clone):
    """Copy the inputs. Refuse links, so that no later write can leave the copy."""
    clone.mkdir()
    for name in COPIED_PATHS:
        path = source / name
        if path.is_dir() and not path.is_symlink():
            shutil.copytree(path, clone / name, symlinks=True, ignore=NOT_COPIED)
        else:
            shutil.copy2(path, clone / name, follow_symlinks=False)
    links = [str(path.relative_to(clone)) for path in clone.rglob("*") if path.is_symlink()]
    if links:
        raise ValueError(f"Symlinks are not allowed in the release inputs: {links}")


def follow_release_steps(source, clone):
    """Follow section 4 of the runbook in a copy of the repository."""
    check_command_block((source / RUNBOOK).read_text())
    copy_without_links(source, clone)

    (clone / "VERSION").write_text(f"{NEW_VERSION}\n")
    manifest_path = clone / "tools" / "plugin_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["release_notes"] = NEW_NOTES
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    for command in (*GENERATE_COMMANDS, *CHECK_COMMANDS):
        result = subprocess.run(
            [sys.executable, *command], cwd=clone, capture_output=True, text=True
        )
        if result.returncode != 0:
            raise AssertionError(f"{command}\n{result.stdout}{result.stderr}")


class ReleaseRunbookTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def make_source(self, name):
        """A small stand-in for the repository, with every path that the steps write."""
        source = self.tmp / name
        for relative in (
            RUNBOOK,
            ".claude-plugin/marketplace.json",
            "LICENSE",
            "RELEASE_NOTES.md",
            "SECURITY.md",
            "VERSION",
            "data/input.json",
            "package.json",
            "plugins/vgc-coach-codex/README.md",
            "site/package.json",
            "site/src/generated/trustData.ts",
            "skills/input.md",
            "tools/plugin_manifest.json",
        ):
            path = source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}\n")
        shutil.copy2(REPO_ROOT / RUNBOOK, source / RUNBOOK)
        return source

    def test_release_notes_are_edited_before_the_commands(self):
        instructions = release_section((REPO_ROOT / RUNBOOK).read_text()).split("```")[0]
        for name in ("`VERSION`", "`tools/plugin_manifest.json`", "`release_notes`", "`date`", "`summary`"):
            self.assertIn(name, instructions)

    def test_following_the_steps_leaves_no_stale_output(self):
        clone = self.tmp / "clone"
        follow_release_steps(REPO_ROOT, clone)

        notes = (clone / "RELEASE_NOTES.md").read_text()
        first_entry = notes[notes.index("\n## ") + 1 :]
        self.assertEqual(first_entry, "## 99.0.0 - 2099-01-02\n\n- New release summary.\n")

    def test_changed_runbook_commands_are_never_run(self):
        runbook = (REPO_ROOT / RUNBOOK).read_text()
        first, validate = EXPECTED_BLOCK[0], EXPECTED_BLOCK[-1]
        head, section = runbook.split(SECTION_HEADING)
        changed_sections = {
            "extra command": section.replace(first, f"python3 --version\n     {first}", 1),
            "extra argument": section.replace(first, f"{first} --help", 1),
            "other program": section.replace(first, "true", 1),
            "after validation": section.replace(validate, f"{validate}\n     python3 --version", 1),
            "second block": section.replace("\n## 5.", "\n```sh\npython3 --version\n```\n\n## 5.", 1),
            **{f"without {line}": section.replace(line, "", 1) for line in EXPECTED_BLOCK},
        }
        for index, (name, changed) in enumerate(changed_sections.items()):
            with self.subTest(name), mock.patch.object(subprocess, "run") as run:
                self.assertNotEqual(changed, section)
                run.return_value.returncode = 0
                source = self.make_source(f"source-{index}")
                (source / RUNBOOK).write_text(head + SECTION_HEADING + changed)
                with self.assertRaisesRegex(ValueError, "must list exactly"):
                    follow_release_steps(source, self.tmp / f"clone-{index}")
                run.assert_not_called()

    def test_links_are_refused_before_any_write(self):
        linked_paths = (
            "VERSION",
            "RELEASE_NOTES.md",
            "package.json",
            ".claude-plugin",
            ".claude-plugin/marketplace.json",
            "plugins",
            "plugins/vgc-coach-codex",
            "plugins/vgc-coach-codex/README.md",
            "site",
            "site/package.json",
            "site/src",
            "site/src/generated",
            "site/src/generated/trustData.ts",
            "tools",
            "tools/plugin_manifest.json",
        )
        for index, relative in enumerate(linked_paths):
            with self.subTest(relative), mock.patch.object(subprocess, "run") as run:
                run.return_value.returncode = 0
                source = self.make_source(f"source-{index}")
                outside = self.tmp / f"outside-{index}"
                (source / relative).rename(outside)
                (source / relative).symlink_to(outside)
                files = [outside] if outside.is_file() else [p for p in outside.rglob("*") if p.is_file()]
                before = {path: path.read_bytes() for path in files}

                with self.assertRaisesRegex(ValueError, "Symlinks are not allowed"):
                    follow_release_steps(source, self.tmp / f"clone-{index}")

                self.assertEqual({path: path.read_bytes() for path in files}, before)
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
