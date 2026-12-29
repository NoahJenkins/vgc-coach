#!/usr/bin/env python3
"""Install the generated Codex plugin into the user's local plugin marketplace."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_NAME = "vgc-coach-codex"
SOURCE_PLUGIN = ROOT / "plugins" / PLUGIN_NAME


def load_marketplace(path: Path) -> dict:
    """The user's marketplace may list other plugins, so keep everything in it."""
    if not path.exists():
        return {"name": "vgc-coach", "interface": {"displayName": "VGC Coach"}, "plugins": []}
    try:
        payload = json.loads(path.read_text())
    except ValueError as exc:
        raise ValueError(f"{path} is not valid JSON, so it was left as it is: {exc}") from exc
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("name"), str)
        or not isinstance(payload.get("plugins"), list)
    ):
        raise ValueError(f"{path} is not a plugin marketplace, so it was left as it is.")
    return payload


def install_plugin(home: Path) -> tuple[Path, str]:
    """Return the installed folder and the name of the marketplace that lists it."""
    if not SOURCE_PLUGIN.exists():
        raise FileNotFoundError(
            f"Build the plugin first with `python3 tools/build_plugins.py build`: {SOURCE_PLUGIN} is missing."
        )

    marketplace_path = home / ".agents" / "plugins" / "marketplace.json"
    marketplace = load_marketplace(marketplace_path)

    destination = home / "plugins" / PLUGIN_NAME
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(SOURCE_PLUGIN, destination)

    entry = {
        "name": PLUGIN_NAME,
        "source": {"source": "local", "path": f"./plugins/{PLUGIN_NAME}"},
        "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
        "category": "Productivity",
    }
    others = [
        plugin
        for plugin in marketplace["plugins"]
        if not (isinstance(plugin, dict) and plugin.get("name") == PLUGIN_NAME)
    ]
    marketplace_path.parent.mkdir(parents=True, exist_ok=True)
    marketplace_path.write_text(
        json.dumps({**marketplace, "plugins": [*others, entry]}, indent=2, ensure_ascii=False) + "\n"
    )
    return destination, marketplace["name"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    args = parser.parse_args(argv)
    try:
        destination, marketplace_name = install_plugin(args.home)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Copied the plugin to {destination}")
    print(f"To install or update it, run: codex plugin add {PLUGIN_NAME}@{marketplace_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
