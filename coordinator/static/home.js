// Wires up the home page: dashboard, project progress, community preview, demo button.
(function () {
  "use strict";
  var h = ST.h;
  // The old page used #join for its instructions; send those links to the new guided setup.
  if (location.hash === "#join") { location.replace("/join"); return; }

  var progress = document.getElementById("project-progress");
  document.addEventListener("st-dashboard", function (e) { if (progress) ST.projectProgress(progress, e.detail); });
  var dash = document.getElementById("dash");
  if (dash) ST.dashboard(dash, ST.boot.dashboard || null);

  var demoButton = document.getElementById("hero-demo");
  if (demoButton) demoButton.addEventListener("click", function () { setTimeout(function () { if (ST.playDemo) ST.playDemo(); }, 450); });

  var preview = document.getElementById("community-preview");
  if (preview) {
    ST.api("/api/community").then(function (c) {
      ST.clear(preview);
      var pct = c.goal.papers ? Math.round(100 * c.goal.accepted / c.goal.papers) : 0;
      preview.appendChild(h("div", { class: "card panel goal" }, h("h3", null, "Shared goal", h("span", { text: "current pilot" })),
        h("div", { class: "big num" }, ST.fmt(c.goal.accepted), h("small", { text: " of " + ST.fmt(c.goal.papers) + " papers at consensus" })),
        h("div", { class: "meter", role: "img", "aria-label": pct + "% of papers at consensus" }, h("i", { style: "width:" + pct + "%" })),
        h("p", { class: "muted small", style: "margin-top:12px", text: "Bring every paper in the pilot to consensus. Each contribution moves one paper forward." })));
      var board = c.leaderboard.slice(0, 5);
      preview.appendChild(h("div", { class: "card panel" }, h("h3", null, "Contributors", h("span", { text: "all time" })),
        board.length ? h("ol", { class: "board" }, board.map(function (p, i) {
          return h("li", null, h("span", { class: "rank", text: i + 1 }), ST.avatar(p.profile),
            h("span", { class: "who" }, p.profile ? h("a", { href: "/u/" + p.profile, text: p.name }) : p.name),
            h("span", { class: "n", text: ST.fmt(p.contributions) }));
        })) : h("div", { class: "empty" }, h("h4", { text: "No contributors yet" }),
          h("p", { text: "The first person to contribute will appear here, and earns the Founding Contributor badge." }),
          h("a", { class: "btn primary small", href: "/join", text: "Start Contributing" }))));
    }, function () {
      ST.clear(preview).appendChild(h("div", { class: "card panel empty" }, h("p", { text: "Community details could not be loaded just now. Reload the page to try again." })));
    });
  }
})();
