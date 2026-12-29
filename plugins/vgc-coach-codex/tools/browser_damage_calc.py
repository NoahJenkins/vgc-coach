#!/usr/bin/env python3
"""Browser-assisted exact damage calc wrapper for vgc-coach.

This module keeps the request/result contract backend-agnostic while using
Pikalytics plus `agent-browser` as the first exact backend. Browser subprocess
execution is POSIX-only so process-group cleanup can fail closed without
silently leaving descendants.
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
from dataclasses import dataclass, field as dc_field
import json
import os
import re
import secrets
import selectors
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import parse_qs, quote, urlparse


DEFAULT_RULESET = "champions"
DEFAULT_FORMAT = "Doubles"
DEFAULT_TERRAIN = "None"
DEFAULT_WEATHER = "None"
SUPPORTED_EXACT_TYPES = {"damage", "ko", "survival"}
# The page's short stat names, which its EV fields use, and the usual long ones.
STATS = (("hp", "hp"), ("at", "atk"), ("df", "def"), ("sa", "spa"), ("sd", "spd"), ("sp", "spe"))
RULESET_ALIASES = {"pokemon-champions": "champions"}
FORMATS = {"singles": "Singles", "doubles": "Doubles"}
REQUEST_KEYS = {"goal", "calc_type", "move", "attacker", "defender", "field", "notes", "ruleset"}
FIELD_KEYS = {"format", "weather", "terrain"}
AGENT_BROWSER_TIMEOUT_SECONDS = 30.0
PROCESS_TERMINATE_GRACE_SECONDS = 1.0
MAX_AGENT_BROWSER_STDOUT_BYTES = 1024 * 1024
MAX_AGENT_BROWSER_STDERR_BYTES = 1024 * 1024
MAX_AGENT_BROWSER_STDIN_BYTES = 64 * 1024
MAX_EXTRACTED_TEXT_BYTES = 64 * 1024


class BrowserCalcError(RuntimeError):
    """Raised when browser-backed exact execution fails."""


@dataclass
class CalcSide:
    species: str
    level: int
    ability: str
    item: str
    nature: str
    evs: dict[str, int]
    ivs: dict[str, int]
    moves: list[str]
    boosts: dict[str, int]
    current_hp_percent: int | None
    status: str
    tera_type: str
    terastallized: bool


SIDE_KEYS = {side_field.name for side_field in dataclasses.fields(CalcSide)}


@dataclass
class FieldState:
    format: str = DEFAULT_FORMAT
    weather: str = DEFAULT_WEATHER
    terrain: str = DEFAULT_TERRAIN


@dataclass
class CalcRequest:
    goal: str
    calc_type: str
    move: str
    attacker: CalcSide
    defender: CalcSide
    field: FieldState = dc_field(default_factory=FieldState)
    ruleset: str = DEFAULT_RULESET
    # Inputs that cannot be used as given. Any of them blocks the calc.
    problems: list[str] = dc_field(default_factory=list)


@dataclass
class CalcResult:
    status: str
    backend: str
    site: str | None
    numeric_result: dict[str, Any] | None
    assumptions_used: dict[str, Any]
    retrieval_timestamp: str
    failure_reason: str | None

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def _object(value: Any, label: str, problems: list[str]) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        problems.append(f"{label} must be a JSON object.")
        return {}
    return value


def _text(value: Any, label: str, problems: list[str], default: str = "") -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        problems.append(f"{label} must be text.")
        return default
    return value.strip() or default


def _integer(value: Any, label: str, problems: list[str], default: int | None) -> int | None:
    if value is None:
        return default
    try:
        if isinstance(value, bool) or int(value) != float(value):
            raise ValueError
        return int(value)
    except (TypeError, ValueError, OverflowError):
        problems.append(f"{label} must be a whole number.")
        return default


def _reject_unknown(payload: dict[str, Any], known: set[str], prefix: str, problems: list[str]) -> None:
    """A dropped input, such as a screen, would make the result wrong but still exact."""
    for key, value in payload.items():
        if key not in known and value:
            problems.append(f"{prefix}{key} is not supported by the exact calc.")


def _stats(
    raw: Any, label: str, problems: list[str], *, long_names: bool, default: int
) -> dict[str, int]:
    names = {alias: pair[long_names] for pair in STATS for alias in pair}
    values = {pair[long_names]: default for pair in STATS}
    seen = set()
    for key, value in _object(raw, label, problems).items():
        name = names.get(str(key).lower())
        if name is None:
            problems.append(f"{label}.{key} is not a stat; use hp, atk, def, spa, spd, or spe.")
            continue
        if name in seen:
            problems.append(f"{label}.{key} is given twice under different names.")
        seen.add(name)
        values[name] = _integer(value, f"{label}.{key}", problems, default)
    return values


def _move_set(raw: Any, first: str, label: str, problems: list[str]) -> list[str]:
    """Four moves with `first` in the first slot, whose damage the page reports."""
    raw = raw or []
    if not isinstance(raw, list) or not all(move is None or isinstance(move, str) for move in raw):
        problems.append(f"{label} must be a list of move names.")
        raw = []
    others = [move for move in raw if move and move.strip().lower() != first.lower()]
    return [first, *others, "Protect", "Protect", "Protect"][:4]


def parse_side(raw: Any, label: str, problems: list[str], *, first_move: str) -> CalcSide:
    payload = _object(raw, label, problems)
    _reject_unknown(payload, SIDE_KEYS, f"{label}.", problems)
    for key in ("nature", "ability"):
        if not payload.get(key):
            problems.append(f"{label}.{key} is required.")
    if payload.get("evs") is None:
        problems.append(f"{label}.evs is required.")
    if payload.get("item") is None:
        problems.append(f'{label}.item is required; use "" for no item.')
    boosts = _stats(payload.get("boosts"), f"{label}.boosts", problems, long_names=True, default=0)
    for stat in ("hp", "spe"):
        if boosts.pop(stat):
            problems.append(f"{label}.boosts.{stat} is not supported by the exact calc.")

    def text(key: str, default: str = "") -> str:
        return _text(payload.get(key), f"{label}.{key}", problems, default)

    return CalcSide(
        species=text("species"),
        level=_integer(payload.get("level"), f"{label}.level", problems, 50),
        ability=text("ability"),
        item=text("item"),
        nature=text("nature", "Hardy"),
        evs=_stats(payload.get("evs"), f"{label}.evs", problems, long_names=False, default=0),
        ivs=_stats(payload.get("ivs"), f"{label}.ivs", problems, long_names=True, default=31),
        moves=_move_set(payload.get("moves"), first_move, f"{label}.moves", problems),
        boosts=boosts,
        current_hp_percent=_integer(
            payload.get("current_hp_percent"), f"{label}.current_hp_percent", problems, None
        ),
        status=text("status", "Healthy"),
        tera_type=text("tera_type"),
        terastallized=bool(payload.get("terastallized", False)),
    )


def parse_request(raw: Any) -> CalcRequest:
    problems: list[str] = []
    payload = _object(raw, "The request", problems)
    _reject_unknown(payload, REQUEST_KEYS, "", problems)
    field = _object(payload.get("field"), "field", problems)
    _reject_unknown(field, FIELD_KEYS, "field.", problems)
    move = _text(payload.get("move"), "move", problems)
    battle_format = _text(field.get("format"), "field.format", problems, DEFAULT_FORMAT)
    if battle_format.lower() not in FORMATS:
        problems.append("field.format must be Singles or Doubles.")
    ruleset = _text(payload.get("ruleset"), "ruleset", problems, DEFAULT_RULESET).lower()
    return CalcRequest(
        goal=_text(payload.get("goal"), "goal", problems),
        calc_type=_text(payload.get("calc_type"), "calc_type", problems, "damage").lower(),
        move=move,
        attacker=parse_side(payload.get("attacker"), "attacker", problems, first_move=move),
        defender=parse_side(payload.get("defender"), "defender", problems, first_move="Protect"),
        field=FieldState(
            format=FORMATS.get(battle_format.lower(), battle_format),
            weather=_text(field.get("weather"), "field.weather", problems, DEFAULT_WEATHER),
            terrain=_text(field.get("terrain"), "field.terrain", problems, DEFAULT_TERRAIN),
        ),
        ruleset=RULESET_ALIASES.get(ruleset, ruleset),
        problems=problems,
    )


def is_exact_eligible(request: CalcRequest) -> bool:
    return not validation_errors(request)


def validation_errors(request: CalcRequest) -> list[str]:
    errors = list(request.problems)
    if request.calc_type not in SUPPORTED_EXACT_TYPES:
        errors.append(
            "Only damage, ko, and survival requests are eligible for exact browser execution, "
            f"not calc_type {request.calc_type!r}."
        )
    if not request.move:
        errors.append("A move is required for exact browser execution.")
    if not request.attacker.species or not request.defender.species:
        errors.append("Both attacker and defender species are required for exact browser execution.")

    if request.ruleset != DEFAULT_RULESET:
        errors.append(f"ruleset {request.ruleset!r} is not supported; only champions is.")
    for label, side in (("attacker", request.attacker), ("defender", request.defender)):
        if sum(side.evs.values()) > 66:
            errors.append(f"The {label} stat-point total exceeds the Champions cap of 66.")
        per_stat_over = [stat for stat, value in side.evs.items() if value > 32]
        if per_stat_over:
            errors.append(f"The {label} has Champions stat points above 32 in: {', '.join(per_stat_over)}.")
    return errors


def _encode_set_payload(species: str, ruleset: str, side: CalcSide) -> str:
    payload = {
        "name": species,
        "ruleset": ruleset,
        "set": {
            "ability": side.ability,
            "evs": side.evs,
            "item": side.item,
            "level": side.level,
            "moves": side.moves,
            "ivs": side.ivs,
            "nature": side.nature,
        },
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def build_calc_url(request: CalcRequest) -> str:
    att_set = _encode_set_payload(request.attacker.species, request.ruleset, request.attacker)
    def_set = _encode_set_payload(request.defender.species, request.ruleset, request.defender)
    return f"https://www.pikalytics.com/calc?attSet={quote(att_set)}&defSet={quote(def_set)}"


def decode_calc_url(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    output = {}
    for key in ("attSet", "defSet"):
        raw = qs[key][0]
        padding = "=" * (-len(raw) % 4)
        output[key] = json.loads(base64.b64decode(raw + padding))
    return output


def blocked_result(request: CalcRequest, reason: str) -> CalcResult:
    return CalcResult(
        status="blocked",
        backend="agent-browser",
        site="pikalytics",
        numeric_result=None,
        assumptions_used=request_summary(request),
        retrieval_timestamp=timestamp_now(),
        failure_reason=reason,
    )


def fallback_result(request: CalcRequest, reason: str) -> CalcResult:
    return CalcResult(
        status="fallback",
        backend="agent-browser",
        site="pikalytics",
        numeric_result=None,
        assumptions_used=request_summary(request),
        retrieval_timestamp=timestamp_now(),
        failure_reason=reason,
    )


def request_summary(request: CalcRequest) -> dict[str, Any]:
    return {
        "calc_type": request.calc_type,
        "goal": request.goal,
        "move": request.move,
        "attacker": dataclasses.asdict(request.attacker),
        "defender": dataclasses.asdict(request.defender),
        "field": dataclasses.asdict(request.field),
        "ruleset": request.ruleset,
    }


def timestamp_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def execute_exact_calc(
    request: CalcRequest,
    *,
    runner: Callable[[CalcRequest], CalcResult] | None = None,
) -> CalcResult:
    errors = validation_errors(request)
    if errors:
        return blocked_result(request, " ".join(errors))

    runner = runner or run_agent_browser_backend
    try:
        return runner(request)
    except BrowserCalcError as exc:
        return fallback_result(request, str(exc))


def run_from_payload(
    payload: Any,
    *,
    runner: Callable[[CalcRequest], CalcResult] | None = None,
) -> dict[str, Any]:
    request = parse_request(payload)
    result = execute_exact_calc(request, runner=runner)
    return result.to_dict()


def _process_group_exists(process_group_id: int) -> bool:
    try:
        os.killpg(process_group_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Treat an unverifiable group as present. Cleanup may continue, but it
        # cannot report success unless the group later disappears.
        return True
    return True


def _signal_process_group(process_group_id: int, sig: int) -> None:
    try:
        os.killpg(process_group_id, sig)
    except ProcessLookupError:
        return
    except PermissionError as exc:
        raise BrowserCalcError(
            f"Cannot signal agent-browser process group {process_group_id}: {exc}"
        ) from exc


def _wait_for_process_group_exit(
    process: subprocess.Popen[bytes],
    process_group_id: int,
    deadline: float,
) -> bool:
    while True:
        process.poll()
        if not _process_group_exists(process_group_id):
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(0.01, remaining))


def _terminate_bounded(
    process: subprocess.Popen[bytes],
    process_group_id: int,
) -> None:
    _signal_process_group(process_group_id, signal.SIGTERM)
    if _wait_for_process_group_exit(
        process,
        process_group_id,
        time.monotonic() + PROCESS_TERMINATE_GRACE_SECONDS,
    ):
        return

    _signal_process_group(process_group_id, signal.SIGKILL)
    if not _wait_for_process_group_exit(
        process,
        process_group_id,
        time.monotonic() + PROCESS_TERMINATE_GRACE_SECONDS,
    ):
        raise BrowserCalcError(
            f"agent-browser process group {process_group_id} survived bounded termination"
        )


def _close_process_pipes(process: subprocess.Popen[bytes]) -> None:
    for stream in (process.stdin, process.stdout, process.stderr):
        if stream is not None:
            stream.close()


def _run_agent_browser_command(args: list[str], *, stdin: str | None = None) -> str:
    stdin_bytes = stdin.encode("utf-8") if stdin is not None else b""
    if len(stdin_bytes) > MAX_AGENT_BROWSER_STDIN_BYTES:
        raise BrowserCalcError(
            f"agent-browser stdin exceeded the {MAX_AGENT_BROWSER_STDIN_BYTES}-byte safety limit"
        )
    if os.name != "posix":
        raise BrowserCalcError(
            "Bounded agent-browser process-group cleanup is supported only on POSIX platforms"
        )
    if not shutil.which("agent-browser"):
        raise BrowserCalcError("agent-browser is not installed on this machine")

    try:
        process = subprocess.Popen(
            ["agent-browser", *args],
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
        )
    except OSError as exc:
        raise BrowserCalcError(f"Could not start agent-browser: {exc}") from exc
    process_group_id = process.pid

    stdout = bytearray()
    stderr = bytearray()
    streams = {
        process.stdout: ("stdout", stdout, MAX_AGENT_BROWSER_STDOUT_BYTES),
        process.stderr: ("stderr", stderr, MAX_AGENT_BROWSER_STDERR_BYTES),
    }
    selector = selectors.DefaultSelector()
    deadline = time.monotonic() + AGENT_BROWSER_TIMEOUT_SECONDS
    stdin_offset = 0

    try:
        for stream in streams:
            if stream is not None:
                selector.register(stream, selectors.EVENT_READ, streams[stream])
        if process.stdin is not None:
            os.set_blocking(process.stdin.fileno(), False)
            selector.register(process.stdin, selectors.EVENT_WRITE, ("stdin", None, None))

        while process.poll() is None or selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise BrowserCalcError(
                    f"agent-browser command timed out after {AGENT_BROWSER_TIMEOUT_SECONDS:g} seconds"
                )
            if not selector.get_map():
                time.sleep(min(0.01, remaining))
                continue
            events = selector.select(remaining)
            if not events:
                raise BrowserCalcError(
                    f"agent-browser command timed out after {AGENT_BROWSER_TIMEOUT_SECONDS:g} seconds"
                )
            for key, _mask in events:
                stream_name, buffer, limit = key.data
                if stream_name == "stdin":
                    try:
                        written = os.write(
                            key.fd,
                            stdin_bytes[stdin_offset : stdin_offset + 65536],
                        )
                    except BlockingIOError:
                        continue
                    except BrokenPipeError as exc:
                        selector.unregister(key.fileobj)
                        key.fileobj.close()
                        raise BrowserCalcError(
                            "agent-browser closed stdin before accepting the command payload"
                        ) from exc
                    stdin_offset += written
                    if stdin_offset == len(stdin_bytes):
                        selector.unregister(key.fileobj)
                        key.fileobj.close()
                    continue
                chunk = os.read(key.fd, min(65536, limit + 1 - len(buffer)))
                if not chunk:
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    continue
                buffer.extend(chunk)
                if len(buffer) > limit:
                    raise BrowserCalcError(
                        f"agent-browser {stream_name} exceeded the {limit}-byte safety limit"
                    )
        returncode = process.returncode
    except BrowserCalcError:
        _terminate_bounded(process, process_group_id)
        raise
    except (BrokenPipeError, OSError) as exc:
        _terminate_bounded(process, process_group_id)
        raise BrowserCalcError(f"agent-browser subprocess I/O failed: {exc}") from exc
    finally:
        selector.close()
        _close_process_pipes(process)

    decoded_stdout = stdout.decode("utf-8", errors="replace").strip()
    decoded_stderr = stderr.decode("utf-8", errors="replace").strip()
    if returncode != 0:
        detail = decoded_stderr or decoded_stdout or "agent-browser command failed"
        raise BrowserCalcError(detail)
    return decoded_stdout


def _build_apply_script(request: CalcRequest) -> str:
    payload = {
        "format": request.field.format,
        "weather": request.field.weather,
        "terrain": request.field.terrain,
        "attacker": {
            "boosts": request.attacker.boosts,
            "current_hp_percent": request.attacker.current_hp_percent,
            "status": request.attacker.status,
            "tera_type": request.attacker.tera_type,
            "terastallized": request.attacker.terastallized,
        },
        "defender": {
            "boosts": request.defender.boosts,
            "current_hp_percent": request.defender.current_hp_percent,
            "status": request.defender.status,
            "tera_type": request.defender.tera_type,
            "terastallized": request.defender.terastallized,
        },
    }
    js_payload = json.dumps(payload)
    return f"""
(() => {{
  const payload = {js_payload};
  // Every requested setting that the page did not take. The caller then falls back.
  const missed = [];
  const same = (a, b) => String(a).toLowerCase() === String(b).toLowerCase();
  function dispatch(el) {{
    el.dispatchEvent(new Event('input', {{ bubbles: true }}));
    el.dispatchEvent(new Event('change', {{ bubbles: true }}));
  }}
  function clickRadio(name, value, label) {{
    const radio = Array.from(document.querySelectorAll('input[type="radio"]')).find((el) => same(el.value, value) && !el.closest('.panel.poke-info') && (!name || el.name === name || el.className.includes(name)));
    if (radio) {{
      radio.click();
      dispatch(radio);
    }}
    if (radio ? !radio.checked : value !== '') missed.push(`${{label}} ${{value}}`);
  }}
  function setSelect(select, value, label, initial) {{
    const option = select && Array.from(select.options).find((el) => same(el.value, value));
    if (option) {{
      select.value = option.value;
      dispatch(select);
    }}
    if (option ? !same(select.value, value) : !same(value, initial)) missed.push(`${{label}} ${{value}}`);
  }}
  function setPanel(panelIndex, side, label) {{
    const panel = document.querySelectorAll('.panel.poke-info')[panelIndex];
    if (!panel) {{
      missed.push(`${{label}} panel`);
      return;
    }}
    const boosts = Array.from(panel.querySelectorAll('select.boost'));
    ['atk', 'def', 'spa', 'spd'].forEach((stat, idx) => {{
      setSelect(boosts[idx], side.boosts[stat], `${{label}} ${{stat}} boost`, 0);
    }});
    if (side.current_hp_percent !== null) {{
      const hpPercent = panel.querySelector('input.percent-hp');
      if (hpPercent) {{
        hpPercent.value = String(side.current_hp_percent);
        dispatch(hpPercent);
      }}
      if (!hpPercent || Number(hpPercent.value) !== side.current_hp_percent) missed.push(`${{label}} HP percent`);
    }}
    setSelect(panel.querySelector('select.status'), side.status, `${{label}} status`, 'Healthy');
    if (side.tera_type) setSelect(panel.querySelector('select.teraType'), side.tera_type, `${{label}} Tera type`, '');
    const teraToggle = panel.querySelector('input.teraToggle');
    if (teraToggle) {{
      if (teraToggle.checked !== side.terastallized) teraToggle.click();
      dispatch(teraToggle);
    }}
    if (teraToggle ? teraToggle.checked !== side.terastallized : side.terastallized) missed.push(`${{label}} Terastallization`);
  }}
  const orEmpty = (value) => (same(value, 'None') ? '' : value);
  clickRadio('calc-trigger', payload.format, 'format');
  clickRadio('calc-trigger', orEmpty(payload.weather), 'weather');
  clickRadio('terrain-trigger', orEmpty(payload.terrain), 'terrain');
  setPanel(0, payload.attacker, 'attacker');
  setPanel(1, payload.defender, 'defender');
  return JSON.stringify({{ missed }});
}})()
""".strip()


EXTRACT_SCRIPT = r"""
(() => {
  const group = document.querySelector('.main-result-group');
  if (!group) return JSON.stringify({ error: 'main-result-group not found' });
  const summary = group.textContent.replace(/\s+/g, ' ').trim();
  return JSON.stringify({ summary });
})()
""".strip()


def _read_page_json(text: str) -> dict[str, Any]:
    if len(text.encode("utf-8")) > MAX_EXTRACTED_TEXT_BYTES:
        raise BrowserCalcError(
            f"Extracted calc text exceeded the {MAX_EXTRACTED_TEXT_BYTES}-byte safety limit"
        )
    try:
        parsed = json.loads(text)
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
    except json.JSONDecodeError as exc:
        raise BrowserCalcError(f"Could not parse extracted calc result: {exc}") from exc
    if not isinstance(parsed, dict):
        raise BrowserCalcError("Extracted calc result was not an object")
    return parsed


def run_agent_browser_backend(request: CalcRequest) -> CalcResult:
    url = build_calc_url(request)
    # Without a session name, calcs that run at the same time share one page.
    session = ["--session", f"vgc-coach-{secrets.token_hex(8)}"]
    try:
        _run_agent_browser_command([*session, "open", url])
        _run_agent_browser_command([*session, "wait", "--load", "networkidle"])
        applied = _run_agent_browser_command(
            [*session, "eval", "--stdin"], stdin=_build_apply_script(request)
        )
        _run_agent_browser_command([*session, "wait", "800"])
        extracted = _run_agent_browser_command([*session, "eval", "--stdin"], stdin=EXTRACT_SCRIPT)
    finally:
        try:
            _run_agent_browser_command([*session, "close"])
        except BrowserCalcError:
            pass

    missed = _read_page_json(applied).get("missed")
    if missed != []:
        raise BrowserCalcError(f"The calc page did not apply: {missed}")
    parsed = _read_page_json(extracted)
    if parsed.get("error"):
        raise BrowserCalcError(parsed["error"])

    summary = parsed.get("summary", "")
    if not isinstance(summary, str):
        raise BrowserCalcError("Extracted calc summary was not text")
    if len(summary.encode("utf-8")) > MAX_EXTRACTED_TEXT_BYTES:
        raise BrowserCalcError(
            f"Extracted calc text exceeded the {MAX_EXTRACTED_TEXT_BYTES}-byte safety limit"
        )
    match = re.search(r"Damage:\s*(.*?)\s*Chance to KO:\s*(.*)$", summary)
    if match and re.search(r"\d", match.group(1)):
        parsed["damage"] = match.group(1).strip()
        parsed["ko_chance"] = match.group(2).strip()
    else:
        # An exact result without figures is worse than an honest fallback.
        raise BrowserCalcError("Could not read damage from calc summary")

    assumptions = request_summary(request)
    assumptions["calc_url"] = url

    return CalcResult(
        status="exact",
        backend="agent-browser",
        site="pikalytics",
        numeric_result=parsed,
        assumptions_used=assumptions,
        retrieval_timestamp=timestamp_now(),
        failure_reason=None,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run an exact browser-backed damage calc.")
    parser.add_argument("--request-file", help="Path to a JSON CalcRequest payload.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print the JSON result.")
    args = parser.parse_args(argv)

    if args.request_file:
        with open(args.request_file, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    else:
        payload = json.load(sys.stdin)

    result = run_from_payload(payload)
    if args.pretty:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(json.dumps(result, separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
