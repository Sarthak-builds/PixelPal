// htmx skips 4xx bodies by default. Our routes send a small error fragment, so swap it in.
document.addEventListener("htmx:beforeSwap", (event) => {
  const status = event.detail.xhr.status;
  if (status >= 400 && status < 500) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});

// Theme toggle: System / Light / Dark. "system" removes the attribute so the media query decides.
(function () {
  const buttons = document.querySelectorAll("[data-theme-choice]");
  const current = document.documentElement.getAttribute("data-theme") || "system";
  function mark(choice) {
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.themeChoice === choice)));
  }
  mark(current);
  buttons.forEach((b) => b.addEventListener("click", () => {
    const choice = b.dataset.themeChoice;
    if (choice === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", choice);
    try { localStorage.setItem("pp-theme", choice); } catch (e) { /* kept for this tab only */ }
    mark(choice);
  }));
})();

// Sidebar menu on narrow screens.
(function () {
  const toggle = document.querySelector("[data-menu-toggle]");
  const shell = document.querySelector(".shell");
  if (!toggle || !shell) return;
  toggle.addEventListener("click", () => {
    const open = shell.classList.toggle("menu-open");
    toggle.setAttribute("aria-expanded", String(open));
  });
})();

// Copy buttons on code blocks.
document.querySelectorAll("[data-copy]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const text = document.getElementById(btn.dataset.copy).innerText;
    try { await navigator.clipboard.writeText(text); } catch (e) { return; }
    const label = btn.textContent;
    btn.textContent = "Copied";
    setTimeout(() => { btn.textContent = label; }, 1500);
  });
});

// Collapsible sidebar: icon rail when collapsed. The choice is kept in the browser.
(function () {
  const btn = document.querySelector("[data-sidebar-toggle]");
  if (!btn) return;
  const root = document.documentElement;
  function sync() {
    const collapsed = root.getAttribute("data-sidebar") === "collapsed";
    btn.setAttribute("aria-expanded", String(!collapsed));
    const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
    btn.setAttribute("aria-label", label); btn.title = label;
  }
  sync();
  btn.addEventListener("click", () => {
    const collapsed = root.getAttribute("data-sidebar") === "collapsed";
    if (collapsed) root.removeAttribute("data-sidebar"); else root.setAttribute("data-sidebar", "collapsed");
    try { localStorage.setItem("pp-sidebar", collapsed ? "open" : "collapsed"); } catch (e) { /* this tab only */ }
    sync();
  });
})();

// Count-up for stat numbers. Skipped when the user prefers reduced motion.
(function () {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.querySelectorAll("[data-count]").forEach((el) => {
    const end = Number(el.dataset.count);
    if (!Number.isFinite(end) || end === 0) return;
    const start = performance.now(), dur = 600;
    (function tick(now) {
      const t = Math.min(1, (now - start) / dur);
      el.textContent = Math.round(end * (1 - Math.pow(1 - t, 3))).toLocaleString();
      if (t < 1) requestAnimationFrame(tick);
    })(start);
  });
})();
