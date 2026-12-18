// Community page: shared goal, milestones actually reached, optional leaderboards, activity.
(function () {
  "use strict";
  var root = document.getElementById("community");
  if (!root) return;
  var h = ST.h;
  var NAMES = {
    contributions: function (n) { return n === 1 ? "First contribution" : ST.fmt(n) + " contributions"; },
    consensus: function (n) { return n === 1 ? "First paper at consensus" : ST.fmt(n) + " papers at consensus"; },
    contributors: function (n) { return n === 1 ? "First contributor" : ST.fmt(n) + " contributors"; },
  };
  var PERIODS = [["week", "This week"], ["month", "This month"], ["all", "All time"]];
  var period = "all", boardBox = h("div");

  function board(rows) {
    if (!rows.length) {
      return h("div", { class: "empty" }, h("h4", { text: period === "all" ? "No contributors yet" : "No contributions in this period" }),
        h("p", { text: period === "all" ? "The first person to contribute appears here." : "Nobody has contributed in this period yet. Yours could be the first." }),
        h("a", { class: "btn primary small", href: "/join", text: "Start Contributing" }));
    }
    return h("ol", { class: "board" }, rows.map(function (p, i) {
      return h("li", null, h("span", { class: "rank", text: i + 1 }), ST.avatar(p.profile),
        h("span", { class: "who" }, p.profile ? h("a", { href: "/u/" + p.profile, text: p.name }) : p.name),
        h("span", { class: "n", title: "Contributions", text: ST.fmt(p.contributions) }));
    }));
  }
  function loadBoard() {
    ST.api("/api/community?period=" + period).then(function (c) { ST.clear(boardBox).appendChild(board(c.leaderboard)); },
      function () { ST.clear(boardBox).appendChild(h("p", { class: "muted", text: "The list could not be loaded. Try again shortly." })); });
  }

  function render(c) {
    var pct = c.goal.papers ? Math.round(100 * c.goal.accepted / c.goal.papers) : 0;
    var tabs = h("div", { class: "tabs", role: "group", "aria-label": "Leaderboard period" }, PERIODS.map(function (p) {
      var button = h("button", { type: "button", "aria-pressed": String(p[0] === period), text: p[1] });
      button.addEventListener("click", function () {
        period = p[0];
        Array.prototype.forEach.call(tabs.children, function (b) { b.setAttribute("aria-pressed", String(b === button)); });
        loadBoard();
      });
      return button;
    }));
    ST.clear(boardBox).appendChild(board(c.leaderboard));
    ST.clear(root);
    root.appendChild(h("div", { class: "community-grid" },
      h("section", { class: "card panel goal", style: "padding:20px" }, h("h3", null, "Shared goal", h("span", { text: "current pilot" })),
        h("div", { class: "big num" }, ST.fmt(c.goal.accepted), h("small", { text: " of " + ST.fmt(c.goal.papers) + " papers at consensus" })),
        h("div", { class: "meter", role: "img", "aria-label": pct + "% of papers at consensus" }, h("i", { style: "width:" + pct + "%" })),
        h("p", { class: "muted small", style: "margin-top:12px", text: "Bring every paper in the pilot to consensus. There is no deadline and no target per person." })),
      h("section", { class: "card panel", style: "padding:20px" }, h("h3", null, "Community milestones", h("span", { text: "dates are when each was reached" })),
        h("ul", { class: "milestones" }, c.milestones.map(function (m) {
          var reached = m.reached_at !== null;
          return h("li", { class: reached ? "reached" : "" }, h("span", { class: "mark", "aria-hidden": "true" }, reached ? ST.icon("check", 12) : null),
            h("span", null, NAMES[m.kind](m.target), reached ? null : h("div", { class: "meter", role: "img", "aria-label": m.current + " of " + m.target }, h("i", { style: "width:" + (100 * m.current / m.target) + "%" }))),
            h("span", { class: "when", text: reached ? ST.day(m.reached_at) : ST.fmt(m.current) + " / " + ST.fmt(m.target) }));
        })))));
    if (!c.contributions) {
      // One invitation in place of an empty list and an empty feed.
      var invite = h("div", { class: "card invite" });
      ST.invite(invite, { papers: c.goal.papers, available_now: c.available_now, submissions: 0 });
      root.appendChild(invite);
      return;
    }
    root.appendChild(h("div", { class: "community-grid" },
      h("section", { class: "card panel", style: "padding:20px" }, h("h3", null, "Contributors", h("span", { text: "by number of contributions" })), tabs, boardBox),
      h("section", { class: "card panel", style: "padding:20px" }, h("h3", null, "Recent activity", h("span", { text: "real events only" })),
        ST.feed(c.activity, "When volunteers contribute, their activity appears here."))));
  }

  for (var i = 0; i < 2; i++) root.appendChild(h("div", { class: "card skeleton", style: "min-height:180px" }));
  ST.api("/api/community").then(render, function () {
    ST.clear(root).appendChild(h("div", { class: "card empty" }, h("h4", { text: "The community page could not be loaded" }),
      h("p", { text: navigator.onLine ? "The server did not answer. It may be waking up." : "You appear to be offline." }),
      h("button", { class: "btn small", type: "button", text: "Try again", onclick: function () { location.reload(); } })));
  });
})();
