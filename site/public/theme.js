(() => {
  let theme = null;
  try {
    theme = window.localStorage.getItem("vgc-coach-theme");
  } catch {
    // Storage can be blocked (privacy modes, embedded contexts); use the system theme.
  }
  if (theme !== "dark" && theme !== "light") {
    theme = window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }
  const root = document.documentElement;
  root.dataset.theme = theme;

  // Collapse the menu from the first paint. If site.js did not start by the time
  // the page has loaded, show the links again, because the menu button is dead.
  root.dataset.menu = "loading";
  window.addEventListener("load", () => {
    if (root.dataset.menu !== "ready") {
      delete root.dataset.menu;
    }
  });
})();
