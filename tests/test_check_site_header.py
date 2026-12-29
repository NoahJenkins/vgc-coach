from __future__ import annotations

import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "tools" / "check_site_header.py"


def load_module():
    spec = importlib.util.spec_from_file_location("check_site_header", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class SiteHeaderCheckTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()

    def run_main(self, *, built: bool, browser: str | None, env: dict[str, str], problems=()):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "site/dist"
            dist.mkdir(parents=True)
            if built:
                (dist / "index.html").write_text("")
            with (
                mock.patch.object(self.module, "find_browser", return_value=browser),
                mock.patch.object(self.module, "measure", return_value=list(problems)),
                mock.patch.dict("os.environ", env, clear=True),
                contextlib.redirect_stdout(io.StringIO()) as output,
            ):
                return self.module.main(Path(tmp)), output.getvalue()

    def test_fails_without_a_build(self):
        self.assertEqual(self.run_main(built=False, browser="chrome", env={})[0], 2)

    def test_missing_browser_is_a_visible_skip_locally_and_a_failure_in_ci(self):
        exit_code, output = self.run_main(built=True, browser=None, env={})
        self.assertEqual(exit_code, 0)
        self.assertIn("SKIPPED", output)

        self.assertEqual(self.run_main(built=True, browser=None, env={"CI": "true"})[0], 2)

    def test_fails_and_lists_each_problem(self):
        exit_code, output = self.run_main(
            built=True, browser="chrome", env={}, problems=["320px light: too tall"]
        )
        self.assertEqual(exit_code, 1)
        self.assertIn("- 320px light: too tall", output)

    def test_finds_the_playwright_browser_on_linux_and_macos(self):
        for cache in (".cache", "Library/Caches"):
            with self.subTest(cache), tempfile.TemporaryDirectory() as home:
                browser = Path(home, cache, "ms-playwright/chromium_headless_shell-1/x/chrome-headless-shell")
                browser.parent.mkdir(parents=True)
                browser.touch()
                with mock.patch.dict("os.environ", {"HOME": home, "PATH": ""}, clear=True):
                    self.assertEqual(self.module.find_browser(), str(browser))

    def test_does_not_wait_for_the_macos_keychain(self):
        with (
            mock.patch.object(self.module, "TIMEOUT_SECONDS", 0),
            mock.patch.object(self.module.subprocess, "Popen") as popen,
            tempfile.TemporaryDirectory() as dist,
        ):
            self.module.measure("chrome", Path(dist))
        self.assertIn("--use-mock-keychain", popen.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
