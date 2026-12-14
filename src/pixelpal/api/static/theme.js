// Runs in <head>, before first paint, so the saved theme and sidebar state never flash.
// No theme attribute means "system".
(function () {
  try {
    var saved = localStorage.getItem("pp-theme");
    if (saved === "light" || saved === "dark") document.documentElement.setAttribute("data-theme", saved);
    if (localStorage.getItem("pp-sidebar") === "collapsed") document.documentElement.setAttribute("data-sidebar", "collapsed");
  } catch (e) { /* storage blocked: defaults */ }
})();
