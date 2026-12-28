from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "dev_python.py"


def load_module():
    spec = importlib.util.spec_from_file_location("dev_python_module", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class DevPythonTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "vgc-coach"
        self.requirements = Path(tmp.name) / "requirements.txt"
        self.requirements.write_text("PyYAML==1\n")
        for patch in (
            mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp.name}),
            mock.patch.object(self.module, "REQUIREMENTS", self.requirements),
            mock.patch("sys.stderr"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.commands = []

    def fake_run(self, argv, **_kwargs):
        self.commands.append(argv)
        if argv[1:3] == ["-m", "venv"]:
            python = Path(argv[3]) / "bin" / "python"
            python.parent.mkdir()
            python.touch()

    def test_environment_is_built_once_and_rebuilt_when_requirements_change(self):
        with mock.patch.object(self.module.subprocess, "run", side_effect=self.fake_run):
            first = self.module.environment_python()
            self.assertEqual(len(self.commands), 2)
            self.assertEqual(self.module.environment_python(), first)
            self.assertEqual(len(self.commands), 2)

            self.requirements.write_text("PyYAML==2\n")
            self.assertNotEqual(self.module.environment_python(), first)

        self.assertTrue(Path(first).exists())
        self.assertEqual(len(list(self.cache.iterdir())), 2)

    def test_failed_install_leaves_no_environment_behind(self):
        def fail_install(argv, **kwargs):
            self.fake_run(argv, **kwargs)
            if "pip" in argv:
                raise subprocess.CalledProcessError(1, argv)

        with mock.patch.object(self.module.subprocess, "run", side_effect=fail_install):
            with self.assertRaises(subprocess.CalledProcessError):
                self.module.environment_python()

        self.assertEqual(list(self.cache.iterdir()), [])

    def test_unusable_cache_folder_is_reported_without_a_traceback(self):
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.requirements)}):
            self.assertEqual(self.module.main(), 2)


if __name__ == "__main__":
    unittest.main()
