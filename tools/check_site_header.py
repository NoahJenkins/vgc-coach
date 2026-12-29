#!/usr/bin/env python3
"""Fail when the built site's header does not fit at a supported screen width.

Loads site/dist in headless Chrome or Chromium, for each width and theme, with a
classic scrollbar and without one, and also with scripts turned off
and while the page is still loading.
Set CHROME_PATH to choose the browser.
"""

from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = Path("site/dist")
BROWSER_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
TIMEOUT_SECONDS = 90

# Common screens, and both sides of each width where the header changes.
WIDTHS = (
    320, 356, 357, 360, 375, 390, 412, 430, 431, 560, 760,
    761, 768, 820, 900, 960, 1024, 1180, 1280, 1360,
    1361, 1440,
)  # fmt: skip

HARNESS = """<!doctype html><meta charset="utf-8"><body><script type="module">
const WIDTHS = __WIDTHS__;
const problems = [];

async function openPage(width, scripts) {
  const frame = document.createElement("iframe");
  // A short screen also shows whether the whole open menu can be reached.
  frame.style.cssText = `width:${width}px;height:400px;border:0`;
  if (!scripts) frame.sandbox = "allow-same-origin";
  frame.src = "/index.html";
  await new Promise((resolve) => {
    frame.onload = resolve;
    document.body.append(frame);
  });
  await frame.contentDocument.fonts.ready;
  return frame;
}

const shown = (element) => element.getClientRects().length > 0;

async function checkWithoutScripts(width) {
  const frame = await openPage(width, false);
  const doc = frame.contentDocument;
  const fail = (text) => problems.push(`${width}px without scripts: ${text}`);
  if (doc.documentElement.dataset.theme) fail("the page scripts ran");
  if (shown(doc.querySelector(".header-menu-toggle"))) fail("a menu button that does nothing is visible");
  for (const link of doc.querySelectorAll(".site-nav a:not(.site-nav-link-external)")) {
    if (!shown(link)) fail(`${link.textContent.trim()} is hidden`);
  }
  if (doc.documentElement.scrollWidth > doc.documentElement.clientWidth) fail("the page scrolls sideways");
  frame.remove();
}

async function checkWhileLoading(width) {
  const frame = document.createElement("iframe");
  frame.style.cssText = `width:${width}px;height:400px;border:0`;
  frame.src = "/loading";
  let loaded = false;
  frame.onload = () => (loaded = true);
  document.body.append(frame);
  const fail = (text) => problems.push(`${width}px while loading: ${text}`);
  const find = (selector) => frame.contentDocument.querySelector(selector);
  while (!find(".site-footer")) await new Promise((resolve) => setTimeout(resolve, 10));
  const menuButton = find(".header-menu-toggle");
  if (shown(menuButton)) menuButton.click();
  for (const link of frame.contentDocument.querySelectorAll(".site-nav a:not(.site-nav-link-external)")) {
    if (!shown(link)) fail(`${link.textContent.trim()} is hidden`);
  }
  if (loaded) fail("the page finished loading, so this check proves nothing");
  frame.remove();
}

async function check(width, theme, scrollbar) {
  const frame = await openPage(width, true);
  const doc = frame.contentDocument;
  // A styled scrollbar takes up room on every system. 17px is the width on Windows.
  const style = doc.createElement("style");
  style.textContent = `::-webkit-scrollbar { width: ${scrollbar}px }`;
  doc.head.append(style);
  const find = (selector) => doc.querySelector(selector);
  const fail = (text) => problems.push(`${width}px ${theme}, ${scrollbar}px scrollbar: ${text}`);
  const room = doc.documentElement.clientWidth;
  if (room !== width - scrollbar) fail(`the page has ${room}px of room, so the scrollbar is wrong`);
  const header = find(".site-header");
  const menuButton = find(".header-menu-toggle");
  const themeToggle = find(".theme-toggle");
  const links = [...doc.querySelectorAll(".site-nav a")];
  const repoLinks = [find(".site-nav-link-external"), find(".header-repo-link")];

  if (doc.documentElement.dataset.theme !== theme) themeToggle.click();
  if (doc.documentElement.dataset.theme !== theme) fail("the theme switch does not work");

  function checkRow(state) {
    const name = doc.createRange();
    name.selectNodeContents(find(".brand strong"));
    const row = [
      ["logo", find(".brand-mark")],
      ["name", name],
      ["full menu", menuButton.offsetParent ? null : find(".site-nav")],
      ["theme switch", themeToggle],
      ["repository link", repoLinks[1]],
      ["menu button", menuButton],
    ]
      .filter(([, item]) => item?.getClientRects().length)
      .map(([label, item]) => ({ label, item, box: item.getBoundingClientRect() }))
      .sort((a, b) => a.box.left - b.box.left);
    const edge = header.getBoundingClientRect();
    row.forEach(({ label, item, box }, index) => {
      if (box.left < edge.left || box.right > edge.right) fail(`${state}: ${label} leaves the header`);
      if (item.scrollWidth > item.clientWidth + 1) fail(`${state}: ${label} is cut off`);
      const next = row[index + 1];
      if (next && next.box.left - box.right < 7.5) {
        fail(`${state}: ${label} and ${next.label} are ${Math.round(next.box.left - box.right)}px apart`);
      }
    });
    if (doc.documentElement.scrollWidth > room) fail(`${state}: the page scrolls sideways`);
  }

  function checkReachable(element) {
    const label = element.textContent.trim() || element.getAttribute("aria-label");
    element.focus();
    if (doc.activeElement !== element || element.tabIndex < 0) return fail(`${label} cannot get focus`);
    element.scrollIntoView({ block: "nearest", behavior: "instant" });
    const box = element.getBoundingClientRect();
    const hit = doc.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
    if (!element.contains(hit)) fail(`${label} cannot be reached`);
    if (element.scrollWidth > element.clientWidth + 1) fail(`${label} is cut off`);
  }

  checkRow("menu closed");
  if (header.offsetHeight < 76 || header.offsetHeight > 80) fail(`the header is ${header.offsetHeight}px tall`);
  if (width >= 1440 && shown(menuButton)) fail("the full menu is not in the header");
  if (shown(menuButton)) {
    checkReachable(menuButton);
    // Tab must go from the button into the menu that it opens.
    if (!(menuButton.compareDocumentPosition(links[0]) & Node.DOCUMENT_POSITION_FOLLOWING)) {
      fail("the menu links come before the menu button");
    }
    menuButton.click();
    checkRow("menu open");
  }
  // Scrolled down is the hard case: then the page cannot bring more of the menu into view.
  frame.contentWindow.scrollTo({ top: 1500, behavior: "instant" });
  links.filter((link) => link !== repoLinks[0]).forEach(checkReachable);
  checkReachable(themeToggle);
  if (repoLinks.filter(shown).length !== 1) fail("there is not exactly one repository link");
  repoLinks.filter(shown).forEach(checkReachable);
  frame.remove();
}

try {
  for (const theme of ["light", "dark"]) {
    for (const width of WIDTHS) {
      for (const scrollbar of [0, 17]) await check(width, theme, scrollbar);
    }
  }
  for (const width of WIDTHS) await checkWithoutScripts(width);
  for (const width of [390, 768, 1280, 1440]) await checkWhileLoading(width);
} catch (error) {
  problems.push(`the check stopped: ${error.stack}`);
}
await fetch("/result", { method: "POST", body: JSON.stringify(problems) });
</script>"""


def find_browser() -> str | None:
    if chosen := os.environ.get("CHROME_PATH"):
        return chosen
    for name in BROWSER_NAMES:
        if path := shutil.which(name):
            return path
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    found = [mac]
    for cache in (".cache", "Library/Caches"):  # Linux, macOS
        playwright = Path.home() / cache / "ms-playwright"
        found += sorted(playwright.glob("chromium_headless_shell-*/*/chrome-headless-shell"))
    return next((str(path) for path in reversed(found) if path.is_file()), None)


def measure(browser: str, dist: Path) -> list[str]:
    """Return every problem that the browser finds in the header."""
    problems: list[str] = []
    done = threading.Event()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args):
            super().__init__(*args, directory=str(dist))

        def do_GET(self):
            if self.path == "/never":
                done.wait(TIMEOUT_SECONDS)
                return None
            if self.path == "/check":
                page = HARNESS.replace("__WIDTHS__", json.dumps(WIDTHS)).encode()
            elif self.path == "/loading":
                # The page before site.js arrives, and with another script that hangs.
                page = (dist / "index.html").read_bytes()
                page = page.replace(b"/assets/site.js", b"/never")
            else:
                return super().do_GET()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self):
            problems.extend(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()
            done.set()

        def log_message(self, *args):
            pass

    with (
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        # The browser opens only this local page, and its sandbox does not start on every CI host.
        # Without a mock keychain, Chrome on macOS can wait forever for access to the real one.
        process = subprocess.Popen(
            [
                browser, "--headless", "--no-sandbox", "--disable-gpu",
                "--no-first-run", "--use-mock-keychain", f"--user-data-dir={profile}",
                "--window-size=1600,900", "--remote-debugging-port=0",
                f"http://127.0.0.1:{server.server_port}/check",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )  # fmt: skip
        try:
            if not done.wait(TIMEOUT_SECONDS):
                problems.append(f"{browser} gave no result in {TIMEOUT_SECONDS} seconds")
        finally:
            process.terminate()
            process.wait()
            server.shutdown()
    return problems


def main(repo_root: Path = REPO_ROOT) -> int:
    dist = repo_root / DIST_DIR
    if not (dist / "index.html").is_file():
        print(f"Site header check needs a production build at {DIST_DIR.as_posix()}.")
        return 2
    browser = find_browser()
    if browser is None:
        print("Site header check needs Chrome or Chromium. Set CHROME_PATH to its location.")
        if os.environ.get("CI"):
            return 2
        print("SKIPPED: the header was not measured.")
        return 0
    problems = measure(browser, dist)
    if problems:
        print("Site header does not fit:")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print(f"Header fits at {len(WIDTHS)} widths from {WIDTHS[0]} to {WIDTHS[-1]}px, light and dark, "
          "with and without a scrollbar, and its links work without scripts and while loading.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
