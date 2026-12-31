import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = REPO_ROOT / "docs" / "maintenance" / "regulation-transition.md"
VALIDATE = "python3 tools/validate.py"


class ReleaseRunbookTests(unittest.TestCase):
    """Follow section 4 of the runbook, so a missing step fails here."""

    def setUp(self):
        text = RUNBOOK.read_text()
        self.section = text.split("\n## 4. Ship The Transition\n")[1].split("\n## ")[0]
        block = re.search(r"```bash\n(.*?)```", self.section, re.DOTALL)
        self.assertIsNotNone(block, "Section 4 has no command block")
        self.instructions = self.section[: block.start()]
        self.commands = [line.strip() for line in block[1].splitlines() if line.strip()]

    def test_release_notes_are_edited_before_the_commands(self):
        for name in ("`VERSION`", "`tools/plugin_manifest.json`", "`release_notes`", "`date`", "`summary`"):
            self.assertIn(name, self.instructions)

    def test_following_the_steps_leaves_no_stale_output(self):
        # validate.py runs this test, so run the checks that a version bump can break instead.
        self.assertEqual(self.commands[-1], VALIDATE)

        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "repo"
            shutil.copytree(
                REPO_ROOT,
                clone,
                symlinks=True,
                ignore=shutil.ignore_patterns(".git", ".artifacts", "node_modules", "dist", "__pycache__"),
            )
            (clone / "VERSION").write_text("99.0.0\n")
            manifest_path = clone / "tools" / "plugin_manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["release_notes"] = {"date": "2099-01-02", "summary": ["New release summary."]}
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

            for command in (
                *self.commands[:-1],
                "python3 tools/build_plugins.py check",
                "python3 tools/generate_site_trust_data.py check",
            ):
                program, *arguments = command.split()
                self.assertEqual(program, "python3")
                result = subprocess.run(
                    [sys.executable, *arguments], cwd=clone, capture_output=True, text=True
                )
                self.assertEqual(result.returncode, 0, f"{command}\n{result.stdout}{result.stderr}")

            notes = (clone / "RELEASE_NOTES.md").read_text()
        first_entry = notes[notes.index("\n## ") + 1 :]
        self.assertEqual(first_entry, "## 99.0.0 - 2099-01-02\n\n- New release summary.\n")


if __name__ == "__main__":
    unittest.main()
