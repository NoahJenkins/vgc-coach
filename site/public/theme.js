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

  // Collapsed navigation (phones, tablets, and small laptops). It is here, on the
  // document, so that the menu button works as soon as it is visible. data-menu
  // tells the CSS that the links can hide behind the button.
  function setMenuOpen(isOpen) {
    const menuToggle = document.querySelector(".header-menu-toggle");
    document.querySelector(".site-nav-shell").dataset.open = String(isOpen);
    menuToggle.setAttribute("aria-expanded", String(isOpen));
    menuToggle.querySelector("[data-menu-label]").textContent = isOpen ? "Close" : "Menu";
  }

  document.addEventListener("click", (event) => {
    const menuToggle = event.target.closest(".header-menu-toggle");
    if (menuToggle) {
      setMenuOpen(menuToggle.getAttribute("aria-expanded") !== "true");
    } else if (event.target.closest(".site-nav a")) {
      setMenuOpen(false);
    }
  });
  root.dataset.menu = "ready";
})();
