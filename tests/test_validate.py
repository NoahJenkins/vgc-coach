from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATE_PATH = REPO_ROOT / "tools" / "validate.py"


def load_validate_module():
    spec = importlib.util.spec_from_file_location("validate_module", VALIDATE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ValidateTests(unittest.TestCase):
    def test_scope_selects_expected_commands(self):
        module = load_validate_module()

        core = module.build_validation_lanes(
            "core",
            python_executable="/controlled/python",
            node_executable="controlled-node",
        )
        site = module.build_validation_lanes(
            "site",
            python_executable="/controlled/python",
            node_executable="controlled-node",
        )
        all_lanes = module.build_validation_lanes(
            "all",
            python_executable="/controlled/python",
            node_executable="controlled-node",
        )

        self.assertEqual(
            [(step.name, step.argv) for (step,) in core],
            [
                *(
                    (
                        f"tests/{path.name}",
                        (
                            "/controlled/python",
                            "-m",
                            "unittest",
                            "discover",
                            "-s",
                            "tests",
                            "-p",
                            path.name,
                        ),
                    )
                    for path in sorted((REPO_ROOT / "tests").glob("test_*.py"))
                ),
                (
                    "source-registry render check",
                    (
                        "/controlled/python",
                        "tools/render_source_registry_docs.py",
                        "check",
                    ),
                ),
                (
                    "current-format freshness check",
                    (
                        "/controlled/python",
                        "tools/check_format_freshness.py",
                    ),
                ),
                (
                    "battle-state example check",
                    (
                        "/controlled/python",
                        "tools/ingest_battle_state.py",
                        "data/fixtures/battle-state-v1.example.json",
                    ),
                ),
                (
                    "generated-plugin drift check",
                    (
                        "/controlled/python",
                        "tools/build_plugins.py",
                        "check",
                    ),
                ),
            ],
        )
        self.assertEqual(
            [
                [(step.name, step.argv, step.working_directory) for step in lane]
                for lane in site
            ],
            [
                [
                    (
                        "generated site trust-data check",
                        (
                            "/controlled/python",
                            "tools/generate_site_trust_data.py",
                            "check",
                        ),
                        Path("."),
                    ),
                ],
                [
                    (
                        "production site build",
                        ("controlled-node", "build.mjs"),
                        Path("site"),
                    ),
                    (
                        "site bundle budget check",
                        ("/controlled/python", "tools/check_site_bundle.py"),
                        Path("."),
                    ),
                ],
            ],
        )
        self.assertEqual(all_lanes, (*core, *site))

    def test_failure_stops_its_lane_but_not_the_others(self):
        module = load_validate_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            log_path = tmp_path / "commands.log"
            success_path = tmp_path / "success.py"
            failure_path = tmp_path / "failure.py"
            never_path = tmp_path / "never.py"
            success_path.write_text(
                "import time\n"
                "from pathlib import Path\n"
                f"while not Path({str(log_path)!r}).exists(): time.sleep(0.01)\n"
                f"Path({str(log_path)!r}).open('a').write('success\\n')\n"
            )
            failure_path.write_text(
                "from pathlib import Path\n"
                "import sys\n"
                f"Path({str(log_path)!r}).open('a').write('failure\\n')\n"
                "sys.exit(7)\n"
            )
            never_path.write_text(
                "from pathlib import Path\n"
                f"Path({str(log_path)!r}).open('a').write('never\\n')\n"
            )
            failing = module.ValidationStep(
                "failing controlled command",
                (sys.executable, str(failure_path)),
            )
            lanes = (
                (
                    failing,
                    module.ValidationStep(
                        "unreached controlled command",
                        (sys.executable, str(never_path)),
                    ),
                ),
                (
                    module.ValidationStep(
                        "successful controlled command",
                        (sys.executable, str(success_path)),
                    ),
                    module.ValidationStep(
                        "second failing controlled command",
                        (sys.executable, "-c", "raise SystemExit('second lane')"),
                    ),
                ),
            )

            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exit_code = module.run_validation_lanes(lanes, repo_root=REPO_ROOT)

            commands_run = log_path.read_text().splitlines()

        self.assertEqual(exit_code, 7)
        self.assertEqual(commands_run, ["failure", "success"])
        self.assertIn("step failing controlled command failed with exit code 7", stderr.getvalue())
        self.assertIn("step second failing controlled command failed", stderr.getvalue())
        self.assertIn("second lane", stdout.getvalue())
        self.assertLess(
            stdout.getvalue().index("==> successful controlled command"),
            stdout.getvalue().index("==> failing controlled command"),
        )

    def test_interpreter_is_used_only_with_the_pinned_versions_its_scope_needs(self):
        module = load_validate_module()
        pins = dict(line.split("==") for line in module.REQUIREMENTS.read_text().split())
        shared = mock.Mock()
        shared.environment_python.return_value = "/shared/python"
        only_yaml = {"PyYAML": pins["PyYAML"]}
        old_sdk = {**pins, "github-copilot-sdk": "0.0.1"}

        for installed, scope, expected in (
            (pins, "all", sys.executable),
            (only_yaml, "site", sys.executable),
            (only_yaml, "core", "/shared/python"),
            (old_sdk, "core", "/shared/python"),
            ({}, "site", "/shared/python"),
        ):
            def version(name):
                if name not in installed:
                    raise module.metadata.PackageNotFoundError(name)
                return installed[name]

            with self.subTest(installed=installed, scope=scope), mock.patch.object(
                module.metadata, "version", version
            ), mock.patch.dict(sys.modules, {"dev_python": shared}):
                self.assertEqual(module.select_python(scope), expected)

    def test_missing_prerequisite_fails_before_running_commands(self):
        module = load_validate_module()
        step = module.ValidationStep(
            "missing controlled command",
            ("vgc-coach-command-that-does-not-exist",),
        )

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            exit_code = module.run_validation_lanes(((step,),), repo_root=REPO_ROOT)

        self.assertEqual(exit_code, 2)
        self.assertIn("Missing prerequisite", stderr.getvalue())
        self.assertIn("vgc-coach-command-that-does-not-exist", stderr.getvalue())
        self.assertIn("missing controlled command", stderr.getvalue())

    def test_step_runs_from_its_declared_working_directory(self):
        module = load_validate_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            child = tmp_path / "child"
            child.mkdir()
            marker = child / "cwd.txt"
            command = child / "record_cwd.py"
            command.write_text(
                "from pathlib import Path\n"
                f"Path({str(marker)!r}).write_text(str(Path.cwd()))\n"
            )
            step = module.ValidationStep(
                "controlled working directory",
                (sys.executable, str(command)),
                working_directory=Path("child"),
            )

            exit_code = module.run_validation_lanes(((step,),), repo_root=tmp_path)

            self.assertEqual(exit_code, 0)
            self.assertEqual(marker.read_text(), str(child.resolve()))


if __name__ == "__main__":
    unittest.main()
