// The live dashboard. Every figure comes from /api/dashboard; nothing is invented here.
(function () {
  "use strict";
  var h = ST.h, s = ST.s;
  var REFRESH_MS = 30000;

  var TILES = [
    { key: "processed", label: "Papers processed", note: function (d) { return "of " + ST.fmt(d.papers); } },
    { key: "submissions", label: "Total contributions" },
    { key: "active_30d", label: "Active volunteers, last 30 days" },
    { key: "accepted", label: "Papers reaching consensus", tone: "accent" },
    { key: "needs_review", label: "Papers flagged for future human review", tone: "pending" },
    { key: "completion", label: "Project completion", suffix: "%", decimals: 0 },
  ];

  function segments(d) {
    var inProgress = Math.max(0, d.processed - d.accepted - d.needs_review);
    return [
      { cls: "s-consensus", n: d.accepted, text: "reached consensus", colour: "var(--emerald-fill)" },
      { cls: "s-progress", n: inProgress, text: "in progress", colour: "var(--amber-fill)" },
      { cls: "s-review", n: d.needs_review, text: "flagged for future human review", colour: "var(--amber-fill)" },
      { cls: "s-awaiting", n: Math.max(0, d.papers - d.processed), text: "awaiting contributions", colour: "var(--line-2)" },
    ];
  }

  function chart(history) {
    if (!history.length) {
      return h("div", { class: "empty" }, h("h4", { text: "No history yet" }),
        h("p", { text: "This chart starts on the day of the first contribution." }));
    }
    var W = 600, H = 110, max = Math.max.apply(null, history.map(function (p) { return p.contributions; })) || 1;
    var slot = W / Math.max(history.length, 14), width = Math.max(2, Math.min(26, slot - 3));
    var svg = s("svg", { viewBox: "0 0 " + W + " " + (H + 22), role: "img",
      "aria-label": "Contributions per day. Highest day: " + max + "." });
    history.forEach(function (p, i) {
      var bar = Math.max(p.contributions ? 3 : 1.5, (p.contributions / max) * (H - 14));
      var rect = s("rect", { class: "bar-rect" + (p.contributions ? "" : " zero"), x: (i * slot + (slot - width) / 2).toFixed(1),
        y: (H - bar).toFixed(1), width: width.toFixed(1), height: bar.toFixed(1), rx: 2 });
      rect.appendChild(s("title", { text: p.date + ": " + ST.plural(p.contributions, "contribution") }));
      svg.appendChild(rect);
    });
    svg.appendChild(s("line", { x1: 0, x2: W, y1: H + 0.5, y2: H + 0.5, stroke: "var(--line)" }));
    svg.appendChild(s("text", { x: 0, y: H + 16, text: history[0].date }));
    if (history.length > 1) svg.appendChild(s("text", { x: W, y: H + 16, "text-anchor": "end", text: history[history.length - 1].date }));
    svg.appendChild(s("text", { x: W, y: 9, "text-anchor": "end", text: "peak " + max + " / day" }));
    return svg;
  }

  ST.feedItem = function (e) {
    var who = e.profile ? h("a", { href: "/u/" + e.profile, text: e.name }) : h("span", { text: e.name || "" });
    var what;
    if (e.type === "contribution") what = [who, " contributed to ", h("em", { text: e.paper })];
    else if (e.type === "consensus") what = ["Consensus reached on ", h("em", { text: e.paper })];
    else if (e.type === "review") what = ["Flagged for future human review: ", h("em", { text: e.paper })];
    else what = [who, " joined"];
    return h("li", null, h("span", { class: "dot " + e.type, "aria-hidden": "true" }), h("span", { class: "what" }, what),
      h("time", { datetime: new Date(e.at * 1000).toISOString(), text: ST.ago(e.at) }));
  };
  ST.feed = function (events, emptyText) {
    if (!events.length) {
      return h("div", { class: "empty" }, h("h4", { text: "Nothing has happened yet" }), h("p", { text: emptyText }),
        h("a", { class: "btn primary small", href: "/join", text: "Make the first contribution" }));
    }
    return h("ul", { class: "feed" }, events.map(ST.feedItem));
  };

  ST.dashboard = function (root, initial) {
    var values = {}, bar, legend, chartBox, feedBox, stateText, dot, last = null, lastOk = null, timer;

    var tiles = h("div", { class: "tiles" }, TILES.map(function (t) {
      var value = h("span", { class: initial ? "" : "skeleton" });
      var note = h("small");
      values[t.key] = { value: value, note: note, tile: t };
      return h("div", { class: "card tile" + (t.tone ? " " + t.tone : "") }, h("div", { class: "label", text: t.label }),
        h("div", { class: "value" }, value, t.suffix ? h("small", { text: t.suffix }) : null, note));
    }));
    bar = h("div", { class: "segbar", role: "img" });
    legend = h("ul", { class: "seg-legend" });
    chartBox = h("div", { class: "chart" });
    feedBox = h("div");
    dot = h("span", { class: "live-dot", "aria-hidden": "true" });
    stateText = h("span", { text: "Loading the latest numbers…" });
    var fictional = h("span");

    var panels = h("div", { class: "dash-row" },
      h("div", { class: "card panel" }, h("h3", null, "Where every paper stands", h("span", { text: "all papers in the project" })), bar, legend,
        h("div", { class: "chart-wrap" }, h("h3", { style: "margin-top:22px" }, "Contributions per day", h("span", { text: "UTC, from the first contribution" })), chartBox)),
      h("div", { class: "card panel" }, h("h3", null, "Recent activity", h("span", { text: "real events only" })), feedBox));
    // With no contributions at all, one invitation replaces the empty tiles, chart and feed.
    var invite = h("div", { class: "card invite", hidden: true });
    ST.clear(root).appendChild(tiles);
    root.appendChild(panels);
    root.appendChild(invite);
    root.appendChild(h("div", { class: "dash-foot" }, h("span", { class: "state" }, dot, stateText), fictional));

    function render(d) {
      last = d;
      var empty = !d.submissions;
      tiles.hidden = panels.hidden = empty;
      invite.hidden = !empty;
      if (empty) ST.invite(invite, d);
      TILES.forEach(function (t) {
        var v = values[t.key];
        v.value.classList.remove("skeleton");
        ST.countTo(v.value, d[t.key], 0);
        v.note.textContent = t.note ? " " + t.note(d) : "";
      });
      var parts = segments(d);
      ST.clear(bar);
      ST.clear(legend);
      parts.forEach(function (p) {
        if (p.n) bar.appendChild(h("i", { class: p.cls, style: "flex-grow:" + p.n }));
        legend.appendChild(h("li", null, h("i", { class: p.cls === "s-progress" ? "segbar-swatch s-progress" : "", style: p.cls === "s-progress" ? "" : "background:" + p.colour }),
          h("b", { text: ST.fmt(p.n) }), p.text));
      });
      bar.setAttribute("aria-label", parts.map(function (p) { return p.n + " " + p.text; }).join(", "));
      ST.clear(chartBox).appendChild(chart(d.history));
      ST.clear(feedBox).appendChild(ST.feed(d.activity.slice(0, 6), "When volunteers contribute, their activity appears here within 30 seconds."));
      fictional.textContent = d.papers && d.fictional_papers === d.papers ? "Pilot: all " + d.papers + " papers are fictional test studies."
        : d.fictional_papers ? d.fictional_papers + " of " + d.papers + " papers are fictional test studies." : "";
      document.dispatchEvent(new CustomEvent("st-dashboard", { detail: d }));
    }
    function status(kind) {
      dot.className = "live-dot" + (kind === "ok" ? "" : " warn");
      var since = lastOk ? " Showing numbers from " + ST.time(lastOk) + "." : "";
      stateText.textContent = kind === "ok" ? "Updated " + ST.time(lastOk) + ". Refreshes every 30 seconds."
        : kind === "offline" ? "You are offline." + since + " This will update when you reconnect."
        : "Could not reach the server." + since + " Trying again in 30 seconds.";
    }
    function refresh() {
      if (!navigator.onLine) return status("offline");
      ST.api("/api/dashboard").then(function (d) { lastOk = new Date(); render(d); status("ok"); }, function () {
        status(navigator.onLine ? "error" : "offline");
        if (!last) TILES.forEach(function (t) { var v = values[t.key].value; v.classList.remove("skeleton"); v.textContent = "–"; });
      });
    }
    if (initial) { lastOk = new Date(); render(initial); status("ok"); } else refresh();
    timer = setInterval(function () { if (!document.hidden) refresh(); }, REFRESH_MS);
    window.addEventListener("online", refresh);
    window.addEventListener("offline", function () { status("offline"); });
    document.addEventListener("visibilitychange", function () { if (!document.hidden && lastOk && Date.now() - lastOk > REFRESH_MS) refresh(); });
    return { refresh: refresh, stop: function () { clearInterval(timer); } };
  };

  // Shown once, in place of empty charts and lists, while the project has no contributions.
  ST.invite = function (box, d) {
    ST.clear(box);
    var ready = d.available_now;
    box.appendChild(h("div", null, h("h3", { text: "Nothing has been contributed yet. Help test the pilot." }),
      h("p", { text: d.papers ? "The pilot is waiting for its first volunteers. One task takes your assistant about as long as reading a paragraph and filling in a short form. " +
        "The history chart, activity feed and contributor list appear here as soon as there is something real to show." :
        "No papers are loaded in this project yet, so there is nothing to work on. Check back later." }),
      d.papers ? h("div", { class: "actions" }, h("a", { class: "btn primary", href: "/join" }, "Make the first contribution ", ST.icon("arrow", 14)),
        h("a", { class: "btn", href: "/#demo", text: "See how it works first" })) : null));
    box.appendChild(h("ul", null,
      h("li", null, h("b", { text: ST.fmt(d.papers) }), h("span", { text: d.papers === 1 ? "paper in the pilot" : "papers in the pilot" })),
      h("li", null, h("b", { text: ST.fmt(ready) }), h("span", { text: (ready === 1 ? "paper is" : "papers are") + " open to a new volunteer right now" })),
      h("li", null, h("b", { text: "0" }), h("span", { text: "contributions so far" }))));
  };

  // The compact row of genuine counts under the page headline.
  ST.strip = function (root, d) {
    var figs = [[d.papers, d.papers === 1 ? "paper in the pilot" : "papers in the pilot"], [d.submissions, d.submissions === 1 ? "contribution" : "contributions"],
      [d.contributors, d.contributors === 1 ? "volunteer" : "volunteers"], [d.accepted, "at consensus"]];
    if (d.needs_review) figs.push([d.needs_review, "flagged for future human review"]);
    ST.clear(root);
    root.appendChild(h("span", { class: "live-dot", "aria-hidden": "true" }));
    figs.forEach(function (f) { root.appendChild(h("span", { class: "fig" }, h("b", { text: ST.fmt(f[0]) }), h("span", { text: f[1] }))); });
    root.appendChild(h("a", { class: "more", href: "#dashboard" }, d.submissions ? "Full dashboard " : "Live from the project database ", ST.icon("arrow", 14)));
  };

  // The compact progress block used on project cards.
  ST.projectProgress = function (root, d) {
    var parts = segments(d);
    ST.clear(root);
    root.appendChild(h("div", { class: "big num" }, ST.fmt(d.accepted), h("small", { text: " of " + ST.fmt(d.papers) + " papers at consensus" })));
    var bar = h("div", { class: "segbar", style: "margin-top:14px", role: "img", "aria-label": parts.map(function (p) { return p.n + " " + p.text; }).join(", ") });
    parts.forEach(function (p) { if (p.n) bar.appendChild(h("i", { class: p.cls, style: "flex-grow:" + p.n })); });
    root.appendChild(bar);
    root.appendChild(h("p", { class: "muted small", style: "margin-top:12px", text:
      ST.plural(d.submissions, "contribution") + " from " + ST.plural(d.contributors, "volunteer") + " so far." }));
  };
})();
