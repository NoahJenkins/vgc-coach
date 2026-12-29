// Progressive enhancement for the prebuilt page. theme.js has already set
// data-theme on <html> before first paint.
const find = (selector, root = document) => root.querySelector(selector);
const findAll = (selector, root = document) => [...root.querySelectorAll(selector)];

// Theme
const root = document.documentElement;
const themeToggle = find(".theme-toggle");

function setTheme(theme) {
  root.dataset.theme = theme;
  themeToggle.setAttribute("aria-pressed", String(theme === "dark"));
  themeToggle.setAttribute(
    "aria-label",
    `Switch to ${theme === "dark" ? "light" : "dark"} mode`,
  );
}

setTheme(root.dataset.theme);
themeToggle.addEventListener("click", () => {
  setTheme(root.dataset.theme === "dark" ? "light" : "dark");
  // Save only a choice, so other visitors keep following their system theme.
  try {
    localStorage.setItem("vgc-coach-theme", root.dataset.theme);
  } catch {
    // Not persisting the theme is fine when storage is blocked.
  }
});

// Collapsed navigation (phones, tablets, and small laptops)
const menuToggle = find(".header-menu-toggle");
const navShell = find(".site-nav-shell");

function setMenuOpen(isOpen) {
  navShell.dataset.open = String(isOpen);
  menuToggle.setAttribute("aria-expanded", String(isOpen));
  find("[data-menu-label]", menuToggle).textContent = isOpen ? "Close" : "Menu";
}

menuToggle.addEventListener("click", () => {
  setMenuOpen(navShell.dataset.open !== "true");
});
navShell.addEventListener("click", (event) => {
  if (event.target.closest("a")) {
    setMenuOpen(false);
  }
});
root.dataset.menu = "ready";

// Coaching examples
const tabs = findAll(".example-tab");
const panels = findAll(".example-panel");

function resetCopyStatus() {
  for (const panel of panels) {
    find(".copy-button", panel).textContent = "Copy prompt";
    find(".copy-status", panel).textContent = "";
  }
}

function selectTab(selectedIndex) {
  tabs.forEach((tab, index) => {
    const isSelected = index === selectedIndex;
    tab.setAttribute("aria-selected", String(isSelected));
    tab.tabIndex = isSelected ? 0 : -1;
    panels[index].hidden = !isSelected;
  });
  resetCopyStatus();
}

function getNextTabIndex(key, index) {
  switch (key) {
    case "ArrowRight":
    case "ArrowDown":
      return (index + 1) % tabs.length;
    case "ArrowLeft":
    case "ArrowUp":
      return (index - 1 + tabs.length) % tabs.length;
    case "Home":
      return 0;
    case "End":
      return tabs.length - 1;
    default:
      return null;
  }
}

tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => selectTab(index));
  tab.addEventListener("keydown", (event) => {
    const nextIndex = getNextTabIndex(event.key, index);
    if (nextIndex === null) {
      return;
    }
    event.preventDefault();
    selectTab(nextIndex);
    tabs[nextIndex].focus();
  });
});

for (const panel of panels) {
  const copyButton = find(".copy-button", panel);
  copyButton.addEventListener("click", async () => {
    let buttonText = "Copied";
    let statusText = "Prompt copied to your clipboard.";
    try {
      await navigator.clipboard.writeText(find("[data-prompt]", panel).textContent);
    } catch {
      buttonText = "Try copy again";
      statusText =
        "Copy was blocked. Select the prompt text and copy it manually.";
    }
    resetCopyStatus();
    copyButton.textContent = buttonText;
    find(".copy-status", panel).textContent = statusText;
  });
}

// Facts that depend on today's date rather than the build date
const freshness = find("[data-fresh-until]");

if (Date.now() > Date.parse(freshness.dataset.freshUntil)) {
  find(".ticket-status", freshness).classList.replace("fresh", "stale");
  for (const element of findAll("[data-stale-text]", freshness)) {
    element.textContent = element.dataset.staleText;
  }
}

find("[data-current-year]").textContent = new Date().getFullYear();
