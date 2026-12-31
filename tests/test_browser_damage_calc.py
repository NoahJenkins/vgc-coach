import base64
import importlib.util
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse


MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "tools" / "browser_damage_calc.py"
APPLIED = json.dumps({"missed": []})


def load_module():
    spec = importlib.util.spec_from_file_location("browser_damage_calc", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def decode_calc_url(url):
    query = parse_qs(urlparse(url).query)
    return {key: json.loads(base64.b64decode(value[0])) for key, value in query.items()}


class BrowserDamageCalcTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()

    def sample_request(self):
        return {
            "goal": "Check whether bulky Charizard survives Pelipper rain pressure long enough to justify the spread.",
            "calc_type": "survival",
            "move": "Hurricane",
            "attacker": {
                "species": "Pelipper",
                "level": 50,
                "ability": "Drizzle",
                "item": "Choice Specs",
                "nature": "Modest",
                "evs": {"hp": 0, "at": 0, "df": 0, "sa": 32, "sd": 2, "sp": 32},
            },
            "defender": {
                "species": "Charizard",
                "level": 50,
                "ability": "Blaze",
                "item": "Sitrus Berry",
                "nature": "Timid",
                "evs": {"hp": 32, "at": 0, "df": 12, "sa": 0, "sd": 20, "sp": 2},
            },
            "field": {
                "weather": "Rain",
                "format": "Doubles",
                "helping_hand": False,
                "terrain": "None",
            },
        }

    def test_complete_damage_request_is_exact_eligible(self):
        request = self.module.parse_request(self.sample_request())

        self.assertEqual(self.module.validation_errors(request), [])
        self.assertEqual(request.calc_type, "survival")

    def test_url_encoding_places_requested_move_first(self):
        request = self.module.parse_request(self.sample_request())

        url = self.module.build_calc_url(request)
        parsed = decode_calc_url(url)

        self.assertEqual(parsed["attSet"]["name"], "Pelipper")
        self.assertEqual(parsed["attSet"]["set"]["moves"][0], "Hurricane")
        self.assertEqual(parsed["defSet"]["name"], "Charizard")
        self.assertEqual(parsed["attSet"]["ruleset"], "champions")

    def run_with_page(self, payload, *, applied=APPLIED, summary=None):
        """Run the real backend; return the result and the commands it sent."""
        summary = summary or "Damage: 145-171 (92.3 - 108.9%) Chance to KO: 50% chance to OHKO"
        commands = []

        def page(args, *, stdin=None):
            commands.append(args)
            if stdin is None:
                return ""
            return json.dumps({"summary": summary}) if stdin == self.module.EXTRACT_SCRIPT else applied

        with mock.patch.object(self.module, "_run_agent_browser_command", side_effect=page):
            return self.module.run_from_payload(payload), commands

    def encoded_sets(self, result):
        return decode_calc_url(result["assumptions_used"]["calc_url"])

    def test_short_and_long_stat_names_reach_the_page(self):
        payload = self.sample_request()
        payload["attacker"]["evs"] = {"hp": 2, "SpA": 32, "spe": 32}
        payload["attacker"]["ivs"] = {"at": 0}

        result, _commands = self.run_with_page(payload)

        sent = self.encoded_sets(result)["attSet"]["set"]
        self.assertEqual(sent["evs"], {"hp": 2, "at": 0, "df": 0, "sa": 32, "sd": 0, "sp": 32})
        self.assertEqual(sent["ivs"], {"hp": 31, "atk": 0, "def": 31, "spa": 31, "spd": 31, "spe": 31})

    def test_requested_move_is_sent_first(self):
        for moves in (["Scald", "Protect"], ["Scald", "hurricane", "Protect"], ["a", "b", "c", "d"]):
            with self.subTest(moves=moves):
                payload = self.sample_request()
                payload["attacker"]["moves"] = moves

                result, _commands = self.run_with_page(payload)

                sent = self.encoded_sets(result)["attSet"]["set"]["moves"]
                self.assertEqual((sent[0], len(sent)), ("Hurricane", 4))
                self.assertEqual(result["assumptions_used"]["attacker"]["moves"], sent)
                self.assertEqual([move.lower() for move in sent].count("hurricane"), 1)

    def test_inputs_that_cannot_be_used_as_given_are_blocked_and_named(self):
        def changed(*path, value):
            payload = self.sample_request()
            target = payload
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            return payload

        def without(side, key):
            payload = self.sample_request()
            del payload[side][key]
            return payload

        cases = {
            "field.reflect": changed("field", "reflect", value=True),
            "critical_hit": changed("critical_hit", value=True),
            "attacker.friend_guard": changed("attacker", "friend_guard", value=True),
            "attacker.evs.attack": changed("attacker", "evs", value={"attack": 32}),
            "attacker.evs.at": changed("attacker", "evs", value={"at": 1, "atk": 2}),
            "attacker.evs.sp": changed("attacker", "evs", value={"sp": "32 SP"}),
            "attacker.evs": changed("attacker", "evs", value="32 Atk"),
            "attacker.boosts.spe": changed("attacker", "boosts", value={"spe": 1}),
            "defender.level": changed("defender", "level", value="high"),
            "defender.species": changed("defender", "species", value=["Charizard"]),
            "defender.nature": without("defender", "nature"),
            "attacker.ability": without("attacker", "ability"),
            "attacker.item": without("attacker", "item"),
            "defender.evs": without("defender", "evs"),
            "calc_type": changed("calc_type", value="sped"),
            "ruleset": changed("ruleset", value="gen9"),
            "field.format": changed("field", "format", value="Triples"),
            "field ": changed("field", value="Rain"),
            "JSON object": ["not", "an", "object"],
        }
        for name, payload in cases.items():
            with self.subTest(name):
                result, commands = self.run_with_page(payload)

                self.assertEqual(result["status"], "blocked")
                self.assertIn(name, result["failure_reason"])
                self.assertEqual(commands, [])

    def test_absent_or_empty_optional_inputs_are_accepted(self):
        payload = self.sample_request()
        payload["field"] = None
        payload["attacker"].update({"item": "", "level": None, "boosts": None})
        del payload["calc_type"]

        result, _commands = self.run_with_page(payload)

        self.assertEqual(result["status"], "exact", result["failure_reason"])
        self.assertEqual(result["assumptions_used"]["calc_type"], "damage")

    def test_champions_cap_applies_to_every_spelling_of_the_ruleset(self):
        for ruleset in (None, "Champions", "pokemon-champions"):
            with self.subTest(ruleset=ruleset):
                payload = self.sample_request()
                payload["ruleset"] = ruleset
                payload["attacker"]["evs"] = {"hp": 252, "atk": 252}

                result, _commands = self.run_with_page(payload)

                self.assertEqual(result["status"], "blocked")
                self.assertIn("cap of 66", result["failure_reason"])

    def test_assumptions_name_every_value_that_was_applied(self):
        payload = self.sample_request()
        payload["attacker"].update(
            {"boosts": {"spa": 2}, "status": "Burned", "tera_type": "Fire", "terastallized": True}
        )
        payload["defender"].update({"current_hp_percent": 40, "ivs": {"atk": 0}})

        result, _commands = self.run_with_page(payload)

        attacker = result["assumptions_used"]["attacker"]
        defender = result["assumptions_used"]["defender"]
        self.assertEqual(attacker["boosts"]["spa"], 2)
        self.assertEqual(
            (attacker["status"], attacker["tera_type"], attacker["terastallized"]),
            ("Burned", "Fire", True),
        )
        self.assertEqual((defender["current_hp_percent"], defender["ivs"]["atk"]), (40, 0))

    def test_setting_that_the_page_did_not_take_downgrades_to_fallback(self):
        result, _commands = self.run_with_page(
            self.sample_request(), applied=json.dumps({"missed": ["weather Rain"]})
        )

        self.assertEqual(result["status"], "fallback")
        self.assertIn("weather Rain", result["failure_reason"])

    def test_labels_without_figures_downgrade_to_fallback(self):
        result, _commands = self.run_with_page(
            self.sample_request(), summary="Damage: Chance to KO:"
        )

        self.assertEqual(result["status"], "fallback")

    def test_each_run_uses_and_closes_its_own_browser_session(self):
        sessions = []
        for _ in range(2):
            _result, commands = self.run_with_page(self.sample_request())
            self.assertEqual({command[0] for command in commands}, {"--session"})
            self.assertEqual(len({command[1] for command in commands}), 1)
            self.assertEqual(commands[-1][2:], ["close"])
            sessions.append(commands[0][1])

        self.assertNotEqual(*sessions)

    def test_apply_script_reports_each_setting_the_page_lacks(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        payload = self.sample_request()
        payload["field"].update({"weather": "rain", "terrain": "Lava"})
        payload["attacker"].update({"status": "Burned", "boosts": {"spa": 2}})
        script = self.module._build_apply_script(self.module.parse_request(payload))
        # Only what the script uses: radios, and selects that reject unknown values.
        page = """
globalThis.Event = class {};
const base = { dispatchEvent() {}, closest: () => null };
const radio = (name, value) => ({ ...base, name, className: 'calc-trigger terrain-trigger',
  value, checked: false, click() { this.checked = true; } });
const radios = [radio('format', 'Doubles'), radio('weather', ''), radio('weather', 'Rain')];
const select = (values) => ({ ...base, options: values.map((value) => ({ value })), current: values[0],
  get value() { return this.current; },
  set value(v) { this.current = values.includes(v) ? v : ''; } });
const panel = () => {
  const boosts = [0, 1, 2, 3].map(() => select(['0', '1', '2']));
  const status = select(['Healthy', 'Poisoned']);
  return { boosts, querySelectorAll: () => boosts,
    querySelector: (query) => (query === 'select.status' ? status : null) };
};
const panels = [panel(), panel()];
globalThis.document = { querySelectorAll: (query) => (query.startsWith('.panel') ? panels : radios) };
"""
        check = f"const out = {script}; console.log(out, panels[0].boosts[2].value, radios[2].checked);"
        output = subprocess.run(
            [node, "-e", page + check], capture_output=True, text=True, check=True
        ).stdout

        reported, boost, rain = output.rsplit(maxsplit=2)
        self.assertEqual(json.loads(reported)["missed"], ["terrain Lava", "attacker status Burned"])
        self.assertEqual((boost, rain), ("2", "true"))

    def test_missing_move_causes_blocked_result(self):
        payload = self.sample_request()
        payload["move"] = ""

        result = self.module.run_from_payload(payload, runner=lambda req: None)

        self.assertEqual(result["status"], "blocked")
        self.assertIn("move", result["failure_reason"].lower())

    def test_runner_failure_downgrades_to_fallback(self):
        request = self.module.parse_request(self.sample_request())

        def failing_runner(_request):
            raise self.module.BrowserCalcError("selector drift")

        result = self.module.execute_exact_calc(request, runner=failing_runner)

        self.assertEqual(result.status, "fallback")
        self.assertEqual(result.site, "pikalytics")
        self.assertIn("selector drift", result.failure_reason)

    def fake_agent_browser(self, directory, body):
        executable = pathlib.Path(directory) / "agent-browser"
        executable.write_text(f"#!{sys.executable}\n" + body)
        executable.chmod(0o755)
        return executable

    def exact_runner_after_command(self, args, *, stdin=None):
        def runner(_request):
            self.module._run_agent_browser_command(args, stdin=stdin)
            return self.module.CalcResult(
                status="exact",
                backend="agent-browser",
                site="pikalytics",
                numeric_result={},
                assumptions_used={},
                retrieval_timestamp="2026-08-06T00:00:00Z",
                failure_reason=None,
            )

        return runner

    def process_exists(self, pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def test_agent_browser_stdout_limit_returns_clear_fallback(self):
        request = self.module.parse_request(self.sample_request())

        with tempfile.TemporaryDirectory() as tmp:
            self.fake_agent_browser(tmp, "print('x' * 1024)\n")

            with mock.patch.dict(os.environ, {"PATH": tmp}), mock.patch.object(
                self.module, "MAX_AGENT_BROWSER_STDOUT_BYTES", 128, create=True
            ):
                result = self.module.execute_exact_calc(
                    request,
                    runner=self.exact_runner_after_command(["open", "test"]),
                )

        self.assertEqual(result.status, "fallback")
        self.assertIn("stdout exceeded", result.failure_reason.lower())
        self.assertNotIn("x" * 128, result.failure_reason)

    def test_agent_browser_stderr_limit_returns_clear_fallback(self):
        request = self.module.parse_request(self.sample_request())

        with tempfile.TemporaryDirectory() as tmp:
            self.fake_agent_browser(
                tmp,
                "import sys\nsys.stderr.write('e' * 1024)\nsys.exit(1)\n",
            )
            with mock.patch.dict(os.environ, {"PATH": tmp}), mock.patch.object(
                self.module, "MAX_AGENT_BROWSER_STDERR_BYTES", 128, create=True
            ):
                result = self.module.execute_exact_calc(
                    request,
                    runner=lambda _req: self.module._run_agent_browser_command(["open", "test"]),
                )

        self.assertEqual(result.status, "fallback")
        self.assertIn("stderr exceeded", result.failure_reason.lower())
        self.assertNotIn("e" * 128, result.failure_reason)

    def test_agent_browser_stdin_backpressure_obeys_command_deadline(self):
        request = self.module.parse_request(self.sample_request())
        payload = "x" * (2 * 1024 * 1024)

        with tempfile.TemporaryDirectory() as tmp:
            self.fake_agent_browser(tmp, "import time\ntime.sleep(1)\n")
            started = time.monotonic()
            with mock.patch.dict(os.environ, {"PATH": tmp}), mock.patch.object(
                self.module, "MAX_AGENT_BROWSER_STDIN_BYTES", len(payload) + 1, create=True
            ), mock.patch.object(
                self.module, "AGENT_BROWSER_TIMEOUT_SECONDS", 0.05
            ), mock.patch.object(self.module, "PROCESS_TERMINATE_GRACE_SECONDS", 0.05):
                result = self.module.execute_exact_calc(
                    request,
                    runner=self.exact_runner_after_command(
                        ["eval", "--stdin"],
                        stdin=payload,
                    ),
                )
            elapsed = time.monotonic() - started

        self.assertEqual(result.status, "fallback")
        self.assertIn("timed out", result.failure_reason.lower())
        self.assertLess(elapsed, 0.8)

    def test_agent_browser_stdin_limit_fails_before_process_start(self):
        request = self.module.parse_request(self.sample_request())

        with tempfile.TemporaryDirectory() as tmp:
            marker = pathlib.Path(tmp) / "started"
            self.fake_agent_browser(
                tmp,
                f"from pathlib import Path\nPath({str(marker)!r}).write_text('started')\n",
            )
            with mock.patch.dict(os.environ, {"PATH": tmp}), mock.patch.object(
                self.module, "MAX_AGENT_BROWSER_STDIN_BYTES", 128, create=True
            ):
                result = self.module.execute_exact_calc(
                    request,
                    runner=self.exact_runner_after_command(
                        ["eval", "--stdin"],
                        stdin="x" * 1024,
                    ),
                )

            self.assertFalse(marker.exists())

        self.assertEqual(result.status, "fallback")
        self.assertIn("stdin exceeded", result.failure_reason.lower())

    @unittest.skipUnless(os.name == "posix", "POSIX process-group regression")
    def test_timeout_kills_sigterm_ignoring_process_group_descendant(self):
        request = self.module.parse_request(self.sample_request())
        child_pid = None

        with tempfile.TemporaryDirectory() as tmp:
            pid_file = pathlib.Path(tmp) / "child.pid"
            # Shell, not Python: the pid file must exist before the 0.5 s timeout,
            # and two interpreters can take longer than that to start on a busy
            # machine. An ignored SIGTERM stays ignored across exec.
            executable = pathlib.Path(tmp) / "agent-browser"
            executable.write_text(
                "#!/bin/sh\n"
                "/bin/sh -c 'trap \"\" TERM; echo $$ > \"$1\"; exec /bin/sleep 30' child \"$2\" &\n"
                "exec /bin/sleep 30\n"
            )
            executable.chmod(0o755)
            try:
                with mock.patch.dict(os.environ, {"PATH": tmp}), mock.patch.object(
                    self.module, "AGENT_BROWSER_TIMEOUT_SECONDS", 0.5
                ), mock.patch.object(
                    self.module, "PROCESS_TERMINATE_GRACE_SECONDS", 0.5
                ):
                    result = self.module.execute_exact_calc(
                        request,
                        runner=self.exact_runner_after_command(
                            ["test-descendant", str(pid_file)]
                        ),
                    )
                child_pid = int(pid_file.read_text())
                self.assertFalse(self.process_exists(child_pid))
            finally:
                if child_pid is None and pid_file.exists():
                    child_pid = int(pid_file.read_text())
                if child_pid is not None and self.process_exists(child_pid):
                    os.kill(child_pid, signal.SIGKILL)

        self.assertEqual(result.status, "fallback")
        self.assertIn("timed out", result.failure_reason.lower())

    @unittest.skipUnless(os.name == "posix", "POSIX process-group regression")
    def test_termination_accepts_a_group_that_exited_but_is_not_reaped(self):
        process = subprocess.Popen(["/bin/sh", "-c", "exit 0"], start_new_session=True)
        self.addCleanup(process.wait)

        # macOS refuses to signal such a group. Do the same on every platform.
        def killpg(_group, _signal):
            raise PermissionError if process.returncode is None else ProcessLookupError

        with mock.patch.object(self.module.os, "killpg", killpg):
            self.module._terminate_bounded(process, process.pid)

        self.assertEqual(process.returncode, 0)

    @unittest.skipUnless(os.name == "posix", "POSIX process-group regression")
    def test_termination_reports_a_group_that_it_may_not_signal(self):
        process = subprocess.Popen(["/bin/sleep", "30"], start_new_session=True)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)

        with mock.patch.object(
            self.module.os, "killpg", side_effect=PermissionError
        ), mock.patch.object(self.module, "PROCESS_TERMINATE_GRACE_SECONDS", 0.05):
            with self.assertRaisesRegex(self.module.BrowserCalcError, "survived"):
                self.module._terminate_bounded(process, process.pid)

    def test_non_posix_platform_fails_closed_before_process_start(self):
        request = self.module.parse_request(self.sample_request())

        with tempfile.TemporaryDirectory() as tmp:
            marker = pathlib.Path(tmp) / "started"
            self.fake_agent_browser(
                tmp,
                f"from pathlib import Path\nPath({str(marker)!r}).write_text('started')\n",
            )
            with mock.patch.dict(os.environ, {"PATH": tmp}), mock.patch.object(
                self.module.os, "name", "nt"
            ):
                result = self.module.execute_exact_calc(
                    request,
                    runner=self.exact_runner_after_command(["open", "test"]),
                )

            self.assertFalse(marker.exists())

        self.assertEqual(result.status, "fallback")
        self.assertIn("posix", result.failure_reason.lower())

    def test_oversized_extracted_remote_text_returns_clear_fallback(self):
        oversized = json.dumps({"summary": "remote" * 100})

        with mock.patch.object(self.module, "MAX_EXTRACTED_TEXT_BYTES", 128):
            result = self._fallback_for_extracted(oversized)

        self.assertEqual(result.status, "fallback")
        self.assertIn("extracted calc text exceeded", result.failure_reason.lower())

    def _fallback_for_extracted(self, extracted):
        request = self.module.parse_request(self.sample_request())
        responses = iter(["", "", APPLIED, "", extracted, ""])

        with mock.patch.object(
            self.module,
            "_run_agent_browser_command",
            side_effect=lambda *_args, **_kwargs: next(responses),
        ):
            return self.module.execute_exact_calc(
                request, runner=self.module.run_agent_browser_backend
            )

    def test_unparseable_summary_downgrades_to_fallback_not_empty_exact(self):
        result = self._fallback_for_extracted(
            json.dumps({"summary": "Pikalytics redesigned layout 42%"})
        )

        self.assertEqual(result.status, "fallback")
        self.assertIn("could not read damage", result.failure_reason.lower())

    def test_non_object_extracted_json_downgrades_to_fallback(self):
        for payload in ("null", "[1]", "42", '"just text"'):
            with self.subTest(payload=payload):
                result = self._fallback_for_extracted(payload)

                self.assertEqual(result.status, "fallback")
                self.assertIsNotNone(result.failure_reason)

    def test_bounded_browser_backend_preserves_exact_damage_contract(self):
        request = self.module.parse_request(self.sample_request())
        extracted = json.dumps(
            {
                "summary": "Damage: 145-171 (92.3 - 108.9%) Chance to KO: 50% chance to OHKO"
            }
        )
        responses = iter(["", "", APPLIED, "", extracted, ""])

        with mock.patch.object(
            self.module,
            "_run_agent_browser_command",
            side_effect=lambda *_args, **_kwargs: next(responses),
        ):
            result = self.module.execute_exact_calc(
                request, runner=self.module.run_agent_browser_backend
            )

        self.assertEqual(result.status, "exact")
        self.assertEqual(result.numeric_result["damage"], "145-171 (92.3 - 108.9%)")
        self.assertEqual(result.numeric_result["ko_chance"], "50% chance to OHKO")
        self.assertEqual(result.assumptions_used["field"]["weather"], "Rain")

    def test_speed_request_remains_blocked_without_invoking_browser(self):
        payload = self.sample_request()
        payload["calc_type"] = "speed"
        payload["move"] = ""
        runner = mock.Mock(side_effect=AssertionError("browser must not run"))

        result = self.module.run_from_payload(payload, runner=runner)

        self.assertEqual(result["status"], "blocked")
        self.assertIn("only damage, ko, and survival", result["failure_reason"].lower())
        runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
