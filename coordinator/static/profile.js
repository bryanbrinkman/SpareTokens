// Contributor profile. All figures are from the server's record for this profile id.
(function () {
  "use strict";
  var root = document.getElementById("profile"), p = ST.boot.profile;
  if (!root || !p) return;
  var h = ST.h, s = ST.s, site = ST.boot.site, project = ST.boot.project;
  var link = site + "/u/" + p.id;

  function shareLink() {
    var data = { title: p.name + " on Spare Tokens", url: link };
    if (navigator.share) navigator.share(data).catch(function () { /* cancelled */ });
    else ST.copyText(link).then(function () { ST.toast("Profile link copied"); }, function () { ST.toast(link); });
  }

  function calendar() {
    var cell = 11, gap = 3, step = cell + gap, weeks = 53, top = 16, left = 26;
    var today = new Date(); today = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate()));
    var end = new Date(today); end.setUTCDate(end.getUTCDate() + (6 - (end.getUTCDay() + 6) % 7));   // Sunday ending this week
    var svg = s("svg", { viewBox: "0 0 " + (left + weeks * step) + " " + (top + 7 * step), role: "img",
      "aria-label": "Activity calendar: " + ST.plural(p.active_days, "active day") + " in the last year." });
    ["Mon", "Wed", "Fri"].forEach(function (d, i) { svg.appendChild(s("text", { x: 0, y: top + (i * 2) * step + 9, text: d })); });
    var lastMonth = -1;
    for (var w = 0; w < weeks; w++) for (var d = 0; d < 7; d++) {
      var date = new Date(end); date.setUTCDate(end.getUTCDate() - ((weeks - 1 - w) * 7 + (6 - d)));
      if (date > today) continue;
      var key = date.toISOString().slice(0, 10), n = p.calendar[key] || 0;
      var rect = s("rect", { x: left + w * step, y: top + d * step, width: cell, height: cell, class: n >= 5 ? "l3" : n >= 2 ? "l2" : n ? "l1" : "" });
      rect.appendChild(s("title", { text: key + ": " + ST.plural(n, "contribution") }));
      svg.appendChild(rect);
      if (d === 0 && date.getUTCMonth() !== lastMonth && date.getUTCDate() <= 7) {
        lastMonth = date.getUTCMonth();
        svg.appendChild(s("text", { x: left + w * step, y: 9, text: date.toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" }) }));
      }
    }
    var box = h("div", { class: "calendar" }, svg);
    // On narrow screens the calendar scrolls; start at the most recent weeks.
    requestAnimationFrame(function () { box.scrollLeft = box.scrollWidth; });
    return box;
  }

  function achievements() {
    var seenKey = "st-seen-" + p.id, seen = [];
    try { seen = JSON.parse(localStorage.getItem(seenKey) || "[]"); } catch (e) { /* treat as none seen */ }
    var earned = p.achievements.filter(function (a) { return a.earned; }).map(function (a) { return a.id; });
    try { localStorage.setItem(seenKey, JSON.stringify(earned)); } catch (e) { /* animation may repeat */ }
    var parts = [];
    var next = p.next_achievement;
    if (next) parts.push(h("div", { class: "nextup" }, h("span", null, "Next: ", h("b", { text: next.name }), h("span", { class: "muted mono", text: "  " + next.current + " / " + next.target })),
      h("div", { class: "meter", role: "img", "aria-label": next.current + " of " + next.target }, h("i", { style: "width:" + (100 * next.current / next.target) + "%" })),
      h("span", { class: "muted small", text: "There is no deadline. Contribute only when you have capacity to spare." })));
    parts.push(h("div", { class: "badges" }, p.achievements.map(function (a) {
      var fresh = a.earned && seen.indexOf(a.id) < 0;
      return h("div", { class: "badge" + (a.earned ? "" : " locked") + (fresh ? " new" : ""), title: a.description }, ST.badge(a),
        a.name, a.earned ? null : h("span", { class: "prog", text: a.current + " / " + a.target }));
    })));
    return parts;
  }

  function sharePanel() {
    if (!p.contributions) return h("div", { class: "empty" }, h("h4", { text: "Nothing to share yet" }),
      h("p", { text: "Share cards use your real contribution count, so they appear after your first task." }));
    var format = "landscape", canvas = h("canvas", { role: "img", "aria-label": "Share card preview showing " + ST.plural(p.contributions, "contribution") + "." });
    var text = "I put my spare AI tokens to work: " + ST.plural(p.contributions, "contribution") + " to " + project + " on Spare Tokens" +
      (p.all_fictional ? " (a pilot using fictional studies)." : ".");
    var tabs = h("div", { class: "tabs", role: "group", "aria-label": "Card format" }, Object.keys(ST.SHARE_FORMATS).map(function (key) {
      var button = h("button", { type: "button", "aria-pressed": String(key === format), text: ST.SHARE_FORMATS[key][2].split(" ")[0], title: ST.SHARE_FORMATS[key][2] });
      button.addEventListener("click", function () {
        format = key;
        Array.prototype.forEach.call(tabs.children, function (b) { b.setAttribute("aria-pressed", String(b === button)); });
        draw();
      });
      return button;
    }));
    function draw() { ST.drawCard(canvas, format, p, site, project); }
    function blob() { return new Promise(function (resolve) { canvas.toBlob(resolve, "image/png"); }); }
    var buttons = [
      h("button", { class: "btn small primary", type: "button", onclick: function () {
        blob().then(function (b) {
          var a = h("a", { href: URL.createObjectURL(b), download: "spare-tokens-" + format + ".png" });
          document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
        });
      } }, ST.icon("download"), " Download PNG"),
      h("button", { class: "btn small", type: "button", onclick: function () {
        ST.copyText(text + " " + link).then(function () { ST.toast("Share text copied"); }, function () { ST.toast("Could not copy"); });
      } }, ST.icon("copy"), " Copy share text"),
      h("a", { class: "btn small", target: "_blank", rel: "noopener noreferrer",
        href: "https://twitter.com/intent/tweet?text=" + encodeURIComponent(text) + "&url=" + encodeURIComponent(link) }, "Share to X"),
    ];
    if (navigator.share) buttons.push(h("button", { class: "btn small", type: "button", onclick: function () {
      blob().then(function (b) {
        var file = new File([b], "spare-tokens.png", { type: "image/png" });
        var data = navigator.canShare && navigator.canShare({ files: [file] }) ? { files: [file], text: text, url: link } : { text: text, url: link };
        return navigator.share(data);
      }).catch(function () { /* cancelled */ });
    } }, ST.icon("share"), " Share…"));
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(draw); else draw();
    return [tabs, h("div", { class: "share-preview" }, canvas), h("div", { class: "share-actions" }, buttons),
      h("p", { class: "hint", text: "The card shows this profile's recorded contribution count" + (p.anonymous ? " and no nickname, because this profile is anonymous." : " and nickname.") })];
  }

  function tile(value, label, tone) {
    return h("div", { class: "card tile" + (tone ? " " + tone : "") }, h("div", { class: "label", text: label }), h("div", { class: "value", text: ST.fmt(value) }));
  }

  ST.clear(root);
  root.appendChild(h("div", { class: "profile-head" }, ST.avatar(p.anonymous ? null : p.id, 84),
    h("div", null, h("p", { class: "eyebrow", text: "Contributor" }), h("h1", { text: p.name }),
      h("p", { class: "meta", text: "Joined " + ST.day(p.joined_at) + " · " + ST.plural(p.active_days, "active day") + (p.anonymous ? " · anonymous display" : "") })),
    h("div", { class: "actions" }, h("button", { class: "btn", type: "button", onclick: shareLink }, ST.icon("share"), " Share profile"))));
  if (p.all_fictional) root.appendChild(h("p", { class: "notice small", style: "margin-top:20px", text: "Every contribution on this profile was made during the fictional-data pilot, on invented test studies." }));
  root.appendChild(h("div", { class: "stat-row" }, tile(p.contributions, "Contributions (papers reviewed)"), tile(p.consensus, "Papers that reached consensus", "accent"),
    tile(p.awaiting + p.in_review, "Papers still awaiting consensus", "pending"), tile(p.projects, p.projects === 1 ? "Project supported" : "Projects supported")));

  var left = h("div", { style: "display:grid;gap:12px;align-content:start;min-width:0" },
    h("section", { class: "card panel" }, h("h3", null, "Activity", h("span", { text: "last 12 months, UTC" })), calendar(),
      h("p", { class: "hint", text: "Shows days with a contribution. It is a record, not a streak: gaps cost nothing." })),
    h("section", { class: "card panel" }, h("h3", null, "Contribution history", h("span", { text: p.history.length < p.contributions ? "latest " + p.history.length : "" })),
      p.history.length ? h("ul", { class: "history" }, p.history.map(function (e) {
        return h("li", null, h("span", null, e.paper, " ", h("span", { class: "muted small mono", text: e.source_id })),
          h("time", { datetime: new Date(e.at * 1000).toISOString(), text: ST.day(e.at) }), ST.status(e.state));
      })) : h("div", { class: "empty" }, h("h4", { text: "No contributions yet" }), h("p", { text: "This contributor has joined and has not submitted a task so far." }))));
  var right = h("div", { style: "display:grid;gap:12px;align-content:start;min-width:0" },
    h("section", { class: "card panel" }, h("h3", null, "Achievements", h("span", { text: p.achievements.filter(function (a) { return a.earned; }).length + " of " + p.achievements.length })), achievements()),
    p.fields_checked ? h("section", { class: "card panel" }, h("h3", { text: "Agreement with other volunteers" }),
      h("p", null, h("b", { class: "num", text: Math.round(p.agreement_rate * 100) + "%" }), " of " + ST.fmt(p.fields_checked) + " fields matched the agreed answer."),
      h("p", { class: "hint", text: "This measures consistency with other volunteers on finished papers. It is not a measure of accuracy, and nothing is ranked by it." })) : null,
    h("section", { class: "card panel", id: "share" }, h("h3", { text: "Share" }), sharePanel()));
  root.appendChild(h("div", { class: "profile-grid" }, left, right));
  if (location.hash === "#share") document.getElementById("share").scrollIntoView();
})();
