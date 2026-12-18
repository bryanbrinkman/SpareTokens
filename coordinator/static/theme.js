// Runs before the page paints so a saved theme never flashes the wrong colours.
(function () {
  try {
    var saved = localStorage.getItem("st-theme");
    if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
  } catch (e) { /* storage unavailable: follow the system setting */ }
})();
