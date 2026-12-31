"""Run site/src/site.js in Node against a small fake DOM of the page that ships."""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path


SITE_ROOT = Path(__file__).resolve().parents[1] / "site"

# Parses the output of renderPage() into fake elements that have only what site.js
# uses. Anything else that site.js starts to use fails here instead of passing unseen.
HARNESS = r"""
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const { renderPage } = await import("./src/page.ts");
const { coachingExamples } = await import("./src/siteContent.ts");
const { trustData } = await import("./src/generated/trustData.ts");

const entities = { "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&amp;": "&" };
const decode = (text) => text.replace(/&(?:lt|gt|quot|#39|amp);/g, (entity) => entities[entity]);

class FakeElement {
  children = [];
  listeners = {};
  constructor(attributes) {
    this.attributes = attributes;
    this.dataset = new Proxy({}, {
      get: (_, name) => attributes[dataName(name)],
      set: (_, name, value) => {
        attributes[dataName(name)] = String(value);
        return true;
      },
    });
    this.classList = {
      replace: (from, to) => {
        const names = this.classes;
        if (!names.includes(from)) return false;
        attributes.class = names.map((name) => (name === from ? to : name)).join(" ");
        return true;
      },
    };
  }
  get classes() { return (this.attributes.class ?? "").split(/\s+/); }
  get hidden() { return "hidden" in this.attributes; }
  set hidden(value) {
    if (value) this.attributes.hidden = "";
    else delete this.attributes.hidden;
  }
  get tabIndex() { return Number(this.attributes.tabindex); }
  set tabIndex(value) { this.attributes.tabindex = String(value); }
  get textContent() {
    return this.children
      .map((child) => (typeof child === "string" ? child : child.textContent))
      .join("");
  }
  set textContent(value) { this.children = [String(value)]; }
  getAttribute(name) { return this.attributes[name] ?? null; }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(type, listener) { (this.listeners[type] ??= []).push(listener); }
  focus() { document.activeElement = this; }
  matches(selector) {
    const [, className, attribute] = selector.match(/^(?:\.([\w-]+)|\[([\w-]+)\])$/) ?? [];
    if (className) return this.classes.includes(className);
    if (attribute) return attribute in this.attributes;
    throw new Error(`The fake DOM does not support the selector ${selector}`);
  }
  querySelectorAll(selector) {
    return this.children
      .filter((child) => typeof child !== "string")
      .flatMap((child) => [
        ...(child.matches(selector) ? [child] : []),
        ...child.querySelectorAll(selector),
      ]);
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
  async dispatch(type, event = {}) {
    for (const listener of this.listeners[type] ?? []) await listener(event);
  }
}

function dataName(name) {
  return `data-${name.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)}`;
}

function parse(markup) {
  const page = new FakeElement({});
  const open = [{ tag: "html", element: page }];
  const tokens = /<(\/?)([\w-]+)((?:\s+[\w:-]+(?:="[^"]*")?)*)\s*(\/?)>|([^<]+)|(<)/g;
  for (const [, closing, tag, attributes, selfClosing, text, stray] of markup.matchAll(tokens)) {
    if (stray) throw new Error("The fake DOM could not parse the page");
    const parent = open.at(-1);
    if (text !== undefined) {
      parent.element.children.push(decode(text));
    } else if (closing) {
      if (parent.tag !== tag) throw new Error(`Expected </${parent.tag}>, got </${tag}>`);
      open.pop();
    } else {
      const element = new FakeElement(Object.fromEntries(
        [...attributes.matchAll(/([\w:-]+)(?:="([^"]*)")?/g)]
          .map(([, name, value]) => [name, decode(value ?? "")]),
      ));
      parent.element.children.push(element);
      if (!selfClosing) open.push({ tag, element });
    }
  }
  if (open.length !== 1) throw new Error(`<${open.at(-1).tag}> is not closed`);
  return page;
}

const options = JSON.parse(process.argv[1]);
const freshUntil = Date.parse(trustData.regulation.fresh_until);
const visitedAt = freshUntil + options.msAfterFreshUntil;

// The build ran while the snapshot was fresh; only the visit can be later.
const page = parse(renderPage(freshUntil - 1000));
page.dataset.theme = options.theme;
const document = {
  documentElement: page,
  activeElement: null,
  querySelector: (selector) => page.querySelector(selector),
  querySelectorAll: (selector) => page.querySelectorAll(selector),
};

const saved = {};
const copied = [];
const clipboard = {
  blocked: false,
  async writeText(text) {
    if (clipboard.blocked) throw new Error("NotAllowedError");
    copied.push(text);
  },
};
const browser = {
  document,
  navigator: { clipboard },
  Date: class extends Date {
    constructor(...values) { super(...(values.length ? values : [visitedAt])); }
    static now() { return visitedAt; }
  },
  get localStorage() {
    if (options.storage === "no access") throw new Error("SecurityError");
    return {
      setItem(name, value) {
        if (options.storage === "no writes") throw new Error("QuotaExceededError");
        saved[name] = String(value);
      },
    };
  },
};

const tabs = page.querySelectorAll(".example-tab");
const panels = page.querySelectorAll(".example-panel");
const themeToggle = page.querySelector(".theme-toggle");
const ticket = page.querySelector(".regulation-ticket");

const tabState = () => ({
  selected: tabs.filter((tab) => tab.getAttribute("aria-selected") === "true").map((tab) => tab.getAttribute("id")),
  tabbable: tabs.filter((tab) => tab.tabIndex === 0).map((tab) => tab.getAttribute("id")),
  visible: panels.filter((panel) => !panel.hidden).map((panel) => panel.getAttribute("id")),
  focused: document.activeElement?.getAttribute("id") ?? null,
});
const copyState = () => panels.map((panel) => [
  panel.querySelector(".copy-button").textContent,
  panel.querySelector(".copy-status").textContent,
]);
const copy = (index) => panels[index].querySelector(".copy-button").dispatch("click");
const themeState = () => ({
  theme: page.dataset.theme,
  label: themeToggle.getAttribute("aria-label"),
  pressed: themeToggle.getAttribute("aria-pressed"),
  saved: { ...saved },
});
const ticketState = () => ({
  classes: ticket.querySelector(".ticket-status").classes,
  status: ticket.querySelector(".ticket-status").textContent,
  text: ticket.textContent,
});

const ticketAsBuilt = ticketState();
// The page loads site.js as a module, so it runs in strict mode here too.
vm.runInNewContext(`"use strict";${await readFile("src/site.js", "utf8")}`, browser);

const result = await (async () => {
  SCENARIO
})();
console.log(JSON.stringify(result));
"""


def run_site(scenario: str, **options):
    """Load the page, run site.js, then the scenario, and return the scenario's result."""
    settings = {"theme": "light", "storage": "works", "msAfterFreshUntil": -1000, **options}
    completed = subprocess.run(
        [
            "node",
            "--input-type=module",
            "--eval",
            HARNESS.replace("SCENARIO", scenario),
            json.dumps(settings),
        ],
        cwd=SITE_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    if completed.returncode != 0:
        raise AssertionError(f"site.js did not run:\n{completed.stderr}")
    return json.loads(completed.stdout)


class CoachingTabTests(unittest.TestCase):
    @staticmethod
    def state(selected_id: str) -> dict:
        tab = f"example-tab-{selected_id}"
        return {
            "selected": [tab],
            "tabbable": [tab],
            "visible": [f"example-panel-{selected_id}"],
            "focused": tab,
        }

    def test_clicks_and_keys_select_a_tab_show_only_its_panel_and_move_focus(self):
        # Every key from every tab, so that both ends wrap around.
        result = run_site(
            """
            const presses = [];
            for (const key of ["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp", "Home", "End"]) {
              for (const [from, tab] of tabs.entries()) {
                await tab.dispatch("click");
                tab.focus();
                const clicked = tabState();
                let prevented = false;
                await tab.dispatch("keydown", { key, preventDefault: () => { prevented = true; } });
                presses.push({ key, from, prevented, clicked, state: tabState() });
              }
            }
            return { ids: coachingExamples.map((example) => example.id), presses };
            """
        )
        ids = result["ids"]
        count = len(ids)
        self.assertGreaterEqual(count, 3)
        self.assertEqual(len(result["presses"]), 6 * count)

        for press in result["presses"]:
            key, start = press["key"], press["from"]
            expected = {
                "ArrowRight": (start + 1) % count,
                "ArrowDown": (start + 1) % count,
                "ArrowLeft": (start - 1) % count,
                "ArrowUp": (start - 1) % count,
                "Home": 0,
                "End": count - 1,
            }[key]
            with self.subTest(key=key, start=start):
                self.assertEqual(press["clicked"], self.state(ids[start]))
                self.assertEqual(press["state"], self.state(ids[expected]))
                self.assertTrue(press["prevented"])

    def test_other_keys_keep_their_default_and_the_selected_tab(self):
        result = run_site(
            """
            tabs[0].focus();
            const before = tabState();
            let prevented = false;
            await tabs[0].dispatch("keydown", { key: "Tab", preventDefault: () => { prevented = true; } });
            return { before, after: tabState(), prevented };
            """
        )
        self.assertEqual(result["after"], result["before"])
        self.assertFalse(result["prevented"])


class PromptCopyTests(unittest.TestCase):
    COPIED = ["Copied", "Prompt copied to your clipboard."]
    REJECTED = [
        "Try copy again",
        "Copy was blocked. Select the prompt text and copy it manually.",
    ]
    IDLE = ["Copy prompt", ""]

    def test_copy_writes_exactly_the_prompt_of_each_panel(self):
        result = run_site(
            """
            const steps = [];
            for (const index of tabs.keys()) {
              await tabs[index].dispatch("click");
              await copy(index);
              steps.push(copyState());
            }
            return {
              prompts: coachingExamples.map((example) => example.prompt),
              copied,
              steps,
            };
            """
        )
        prompts = result["prompts"]

        self.assertEqual(result["copied"], prompts)
        for index, step in enumerate(result["steps"]):
            with self.subTest(panel=index):
                expected = [self.IDLE] * len(prompts)
                expected[index] = self.COPIED
                self.assertEqual(step, expected)

    def test_switching_tabs_by_click_or_key_restores_the_copy_button(self):
        result = run_site(
            """
            const last = tabs.length - 1;
            const switches = [
              ["click", 0, last], ["click", last, 0],
              ["ArrowRight", 0, 1], ["ArrowDown", 0, 1], ["End", 0, last],
              ["ArrowLeft", last, last - 1], ["ArrowUp", last, last - 1], ["Home", last, 0],
            ];
            const steps = [];
            for (const blocked of [false, true]) {
              for (const [action, from, to] of switches) {
                await tabs[from].dispatch("click");
                clipboard.blocked = blocked;
                await copy(from);
                const before = copyState()[from];
                if (action === "click") await tabs[to].dispatch("click");
                else await tabs[from].dispatch("keydown", { key: action, preventDefault() {} });
                steps.push({
                  action, from, blocked, before, after: copyState(),
                  switched: tabState().selected[0] === tabs[to].getAttribute("id"),
                });
              }
            }
            return steps;
            """
        )
        self.assertEqual(len(result), 16)
        for step in result:
            with self.subTest(action=step["action"], start=step["from"], blocked=step["blocked"]):
                self.assertEqual(
                    step["before"], self.REJECTED if step["blocked"] else self.COPIED
                )
                self.assertTrue(step["switched"])
                self.assertEqual(step["after"], [self.IDLE] * len(step["after"]))

    def test_rejected_copy_asks_for_a_manual_copy_until_a_retry_works(self):
        result = run_site(
            """
            const steps = [];
            for (const index of tabs.keys()) {
              await tabs[index].dispatch("click");
              clipboard.blocked = true;
              await copy(index);
              const rejected = copyState();
              clipboard.blocked = false;
              await copy(index);
              steps.push({ rejected, retried: copyState() });
            }
            return steps;
            """
        )
        for index, step in enumerate(result):
            with self.subTest(panel=index):
                for name, message in (("rejected", self.REJECTED), ("retried", self.COPIED)):
                    expected = [self.IDLE] * len(result)
                    expected[index] = message
                    self.assertEqual(step[name], expected)


class ThemeToggleTests(unittest.TestCase):
    TOGGLE_TWICE = """
        const states = [themeState()];
        for (let click = 0; click < 2; click += 1) {
          await themeToggle.dispatch("click");
          states.push(themeState());
        }
        return states;
    """

    @staticmethod
    def state(theme: str, saved: dict[str, str]) -> dict:
        other = "light" if theme == "dark" else "dark"
        return {
            "theme": theme,
            "label": f"Switch to {other} mode",
            "pressed": "true" if theme == "dark" else "false",
            "saved": saved,
        }

    def test_toggle_switches_relabels_and_saves_only_a_chosen_theme(self):
        for first, second in (("light", "dark"), ("dark", "light")):
            with self.subTest(first=first):
                self.assertEqual(
                    run_site(self.TOGGLE_TWICE, theme=first),
                    [
                        self.state(first, {}),
                        self.state(second, {"vgc-coach-theme": second}),
                        self.state(first, {"vgc-coach-theme": first}),
                    ],
                )

    def test_toggle_still_switches_when_storage_throws(self):
        for storage in ("no access", "no writes"):
            with self.subTest(storage=storage):
                self.assertEqual(
                    run_site(self.TOGGLE_TWICE, storage=storage),
                    [self.state("light", {}), self.state("dark", {}), self.state("light", {})],
                )


class FreshnessTests(unittest.TestCase):
    SCENARIO = """
        return { built: ticketAsBuilt, visited: ticketState(), regulation: trustData.regulation };
    """

    def test_expired_date_shows_the_stale_status_and_text(self):
        result = run_site(self.SCENARIO, msAfterFreshUntil=1)
        built, visited, regulation = (result[key] for key in ("built", "visited", "regulation"))

        self.assertEqual(built["classes"], ["ticket-status", "fresh"])
        self.assertEqual(visited["classes"], ["ticket-status", "stale"])
        self.assertEqual(visited["status"], regulation["stale_label"])
        self.assertEqual(
            visited["text"],
            built["text"]
            .replace(regulation["fresh_label"], regulation["stale_label"])
            .replace(regulation["freshness_note"], regulation["stale_note"]),
        )
        self.assertIn(regulation["stale_note"], visited["text"])

    def test_current_date_leaves_the_status_unchanged(self):
        for offset in (-1000, 0):
            with self.subTest(ms_after_fresh_until=offset):
                result = run_site(self.SCENARIO, msAfterFreshUntil=offset)

                self.assertEqual(result["visited"], result["built"])
                self.assertEqual(result["visited"]["classes"], ["ticket-status", "fresh"])
                self.assertEqual(
                    result["visited"]["status"], result["regulation"]["fresh_label"]
                )


if __name__ == "__main__":
    unittest.main()
