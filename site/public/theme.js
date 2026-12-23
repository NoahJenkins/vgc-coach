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
  document.documentElement.dataset.theme = theme;
})();
