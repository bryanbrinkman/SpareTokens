// Shared helpers for every page. Text from the server is only ever inserted with
// textContent or setAttribute, never as HTML.
(function () {
  "use strict";
  var ST = (window.ST = {});
  var SVG = "http://www.w3.org/2000/svg";

  try { ST.boot = JSON.parse(document.getElementById("boot").textContent); } catch (e) { ST.boot = {}; }
  ST.reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function build(node, props, children) {
    for (var key in props || {}) {
      var value = props[key];
      if (value === null || value === undefined || value === false) continue;
      if (key === "class") node.setAttribute("class", value);
      else if (key === "text") node.textContent = value;
      else if (key.slice(0, 2) === "on") node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : value);
    }
    children.forEach(function add(child) {
      if (child === null || child === undefined || child === false) return;
      if (Array.isArray(child)) return child.forEach(add);
      node.appendChild(child.nodeType ? child : document.createTextNode(String(child)));
    });
    return node;
  }
  ST.h = function (tag, props) {
    return build(document.createElement(tag), props, Array.prototype.slice.call(arguments, 2));
  };
  ST.s = function (tag, props) {
    return build(document.createElementNS(SVG, tag), props, Array.prototype.slice.call(arguments, 2));
  };
  ST.clear = function (node) { while (node.firstChild) node.removeChild(node.firstChild); return node; };

  var ICONS = {
    check: "m5 12.5 4.5 4.5L19 7.5",
    copy: "M9 9h10v11H9zM5 15V4h10",
    arrow: "M5 12h14M13 6l6 6-6 6",
    alert: "M12 8v5M12 16.5v.5M4 20h16L12 4z",
    refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
    download: "M12 4v11M7 11l5 5 5-5M5 20h14",
    share: "M12 15V4M8 8l4-4 4 4M5 13v6h14v-6",
  };
  ST.icon = function (name, size) {
    return ST.s("svg", { class: "icon", width: size || 16, height: size || 16, viewBox: "0 0 24 24", fill: "none",
      stroke: "currentColor", "stroke-width": 1.75, "stroke-linecap": "round", "stroke-linejoin": "round",
      "aria-hidden": "true", focusable: "false" }, ST.s("path", { d: ICONS[name] }));
  };

  // --- formatting ---------------------------------------------------------
  ST.fmt = function (n) { return Number(n).toLocaleString("en-US"); };
  ST.plural = function (n, word) { return ST.fmt(n) + " " + word + (n === 1 ? "" : "s"); };
  ST.ago = function (seconds) {
    var d = Date.now() / 1000 - seconds;
    if (d < 45) return "just now";
    if (d < 3600) return Math.round(d / 60) + " min ago";
    if (d < 86400) return Math.round(d / 3600) + " h ago";
    if (d < 86400 * 14) return Math.round(d / 86400) + " d ago";
    return ST.day(seconds);
  };
  ST.day = function (seconds) {
    return new Date(seconds * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  };
  ST.time = function (date) {
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  };

  ST.LABELS = {
    disease: { buruli_ulcer: "Buruli ulcer", chagas: "Chagas disease", dengue: "Dengue",
      human_african_trypanosomiasis: "Sleeping sickness", leishmaniasis: "Leishmaniasis", leprosy: "Leprosy",
      lymphatic_filariasis: "Lymphatic filariasis", onchocerciasis: "River blindness", rabies: "Rabies",
      schistosomiasis: "Schistosomiasis", soil_transmitted_helminths: "Intestinal worms", trachoma: "Trachoma",
      other: "Another disease" },
    design: { rct: "Randomised trial", cohort: "Cohort study", case_control: "Case-control study",
      cross_sectional: "Cross-sectional survey", case_series: "Case series", modelling: "Modelling study",
      review: "Review of other studies", lab_or_animal: "Lab or animal study", other: "Another kind of study" },
    outcome: { favourable: "Favoured the treatment", unfavourable: "Went against the treatment",
      mixed_or_inconclusive: "Mixed or unclear", not_applicable: "No treatment was tested" },
    state: { awaiting: "Awaiting contributions", in_progress: "In progress", consensus: "Consensus reached",
      review: "Flagged for future human review", verified: "Reviewed by a person" },
  };
  ST.label = function (kind, value) { return ST.LABELS[kind][value] || String(value).replace(/_/g, " "); };
  ST.titleCase = function (text) {
    return String(text).replace(/(^|[\s-])([a-z])/g, function (m, a, b) { return a + b.toUpperCase(); });
  };

  // --- network ------------------------------------------------------------
  ST.api = function (path) {
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, 10000);
    return fetch(path, { signal: ctrl.signal, headers: { Accept: "application/json" }, cache: "no-store" })
      .then(function (r) {
        clearTimeout(timer);
        if (!r.ok && r.status !== 404) throw new Error("HTTP " + r.status);
        return r.json();
      }, function (err) { clearTimeout(timer); throw err; });
  };

  // --- small interactions ---------------------------------------------------
  ST.countTo = function (node, value, decimals) {
    var from = Number(node.dataset.value || 0);
    node.dataset.value = value;
    var show = function (v) { node.textContent = decimals ? v.toFixed(decimals) : ST.fmt(Math.round(v)); };
    if (ST.reducedMotion || from === value) return show(value);
    var start = performance.now(), span = 700;
    (function frame(now) {
      var t = Math.min(1, (now - start) / span), eased = 1 - Math.pow(1 - t, 3);
      show(from + (value - from) * eased);
      if (t < 1) requestAnimationFrame(frame);
    })(start);
  };

  var toastNode, toastTimer;
  ST.toast = function (message) {
    if (!toastNode) {
      toastNode = ST.h("div", { class: "toast", role: "status", "aria-live": "polite" });
      document.body.appendChild(toastNode);
    }
    toastNode.textContent = message;
    toastNode.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastNode.classList.remove("show"); }, 2200);
  };

  ST.copyText = function (text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (resolve, reject) {
      var area = ST.h("textarea", { "aria-hidden": "true", style: "position:fixed;opacity:0" });
      area.value = text;
      document.body.appendChild(area);
      area.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { /* fall through */ }
      area.remove();
      ok ? resolve() : reject(new Error("copy failed"));
    });
  };
  // A labelled box with the text and a button that copies exactly that text.
  ST.copyBox = function (text, what) {
    var label = ST.h("span", { text: "Copy " + what });
    var button = ST.h("button", { class: "btn small", type: "button" }, ST.icon("copy"), label);
    button.addEventListener("click", function () {
      ST.copyText(text).then(function () {
        label.textContent = "Copied";
        setTimeout(function () { label.textContent = "Copy " + what; }, 1600);
      }, function () { ST.toast("Could not copy. Select the text and copy it by hand."); });
    });
    return ST.h("div", { class: "copybox" }, ST.h("code", { text: text, tabindex: "0" }), button);
  };

  // --- generated artwork ----------------------------------------------------
  function hash(text) {
    var hsh = 2166136261;
    for (var i = 0; i < text.length; i++) { hsh ^= text.charCodeAt(i); hsh = Math.imul(hsh, 16777619); }
    return hsh >>> 0;
  }
  var AVATAR_COLOURS = [["#14503a", "#cdeedd"], ["#1f9d6b", "#e6f4ec"], ["#0d7a52", "#fbefd3"],
    ["#2b6f8f", "#dcedf3"], ["#7a5a14", "#fbefd3"], ["#3d5a80", "#e4ebf3"]];
  // A symmetric 5x5 pattern derived from the profile's random id. Same id, same picture.
  ST.avatar = function (seed, size) {
    size = size || 34;
    if (!seed) {
      return ST.s("svg", { class: "avatar", width: size, height: size, viewBox: "0 0 5 5", role: "img", "aria-label": "Anonymous contributor" },
        ST.s("rect", { width: 5, height: 5, fill: "#d9d6cb" }), ST.s("circle", { cx: 2.5, cy: 2.5, r: 1.1, fill: "#8a8f89" }));
    }
    var bits = hash(seed), pair = AVATAR_COLOURS[hash(seed + "c") % AVATAR_COLOURS.length];
    var svg = ST.s("svg", { class: "avatar", width: size, height: size, viewBox: "0 0 5 5", "aria-hidden": "true", focusable: "false" },
      ST.s("rect", { width: 5, height: 5, fill: pair[1] }));
    for (var y = 0; y < 5; y++) for (var x = 0; x < 3; x++) {
      if ((bits >> (y * 3 + x)) & 1) {
        svg.appendChild(ST.s("rect", { x: x, y: y, width: 1.02, height: 1.02, fill: pair[0] }));
        if (x < 2) svg.appendChild(ST.s("rect", { x: 4 - x, y: y, width: 1.02, height: 1.02, fill: pair[0] }));
      }
    }
    return svg;
  };

  var BADGE_TEXT = { first: "1", c10: "10", c50: "50", c100: "100", c500: "500", c1000: "1K", days7: "7", days30: "30", projects5: "5" };
  var BADGE_RINGS = { first: 1, c10: 2, c50: 3, c100: 4, c500: 5, c1000: 6 };
  function hexPoints(cx, cy, r) {
    var pts = [];
    for (var i = 0; i < 6; i++) { var a = Math.PI / 180 * (60 * i - 90); pts.push((cx + r * Math.cos(a)).toFixed(2) + "," + (cy + r * Math.sin(a)).toFixed(2)); }
    return pts.join(" ");
  }
  // Hexagonal badges. The shape echoes the logo; earned badges are filled, locked ones are outlines.
  ST.badge = function (item, size) {
    size = size || 72;
    var on = item.earned, id = item.id;
    var ink = on ? "var(--on-primary)" : "var(--line-2)";
    var svg = ST.s("svg", { width: size, height: size, viewBox: "0 0 72 72", role: "img",
      "aria-label": item.name + (on ? " (earned)" : " (not yet earned)") },
      ST.s("polygon", { points: hexPoints(36, 36, 33), fill: on ? "var(--primary)" : "none", stroke: on ? "var(--primary)" : "var(--line-2)",
        "stroke-width": 1.5, "stroke-dasharray": on ? null : "4 4", "stroke-linejoin": "round" }),
      ST.s("polygon", { points: hexPoints(36, 36, 27), fill: "none", stroke: on ? "var(--emerald-fill)" : "var(--line)", "stroke-width": 1.2, "stroke-linejoin": "round" }));
    if (id === "founding") {
      [[36, 36, 5.2], [36, 24, 3.9], [25.6, 30, 3.9], [25.6, 42, 3.9], [36, 48, 3.9], [46.4, 42, 3.9], [46.4, 30, 3.9]].forEach(function (c, i) {
        svg.appendChild(ST.s("circle", { cx: c[0], cy: c[1], r: c[2], fill: i === 6 && on ? "#6fd6a6" : ink }));
      });
      return svg;
    }
    var rings = BADGE_RINGS[id] || 0;
    for (var i = 0; i < rings; i++) {
      var a = Math.PI / 180 * (60 * i - 90);
      svg.appendChild(ST.s("circle", { cx: 36 + 27 * Math.cos(a), cy: 36 + 27 * Math.sin(a), r: 2.6, fill: on ? "#6fd6a6" : "var(--line-2)" }));
    }
    if (id === "days7" || id === "days30") {
      for (var d = 0; d < 7; d++) svg.appendChild(ST.s("rect", { x: 18.5 + d * 5.2, y: 49, width: 3.6, height: 3.6, rx: 1, fill: on ? "#6fd6a6" : "var(--line-2)" }));
    }
    if (id === "projects5") {
      for (var p = 0; p < 5; p++) svg.appendChild(ST.s("polygon", { points: hexPoints(20 + p * 8, 51, 3.2), fill: on ? "#6fd6a6" : "var(--line-2)" }));
    }
    var text = BADGE_TEXT[id] || "";
    svg.appendChild(ST.s("text", { x: 36, y: id === "days7" || id === "days30" || id === "projects5" ? 40 : 43, "text-anchor": "middle",
      "font-family": "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace", "font-weight": 700,
      "font-size": text.length > 2 ? 17 : 21, fill: ink, text: text }));
    return svg;
  };

  ST.status = function (state) { return ST.h("span", { class: "status " + state, text: ST.LABELS.state[state] || state }); };

  // --- header -----------------------------------------------------------------
  var root = document.documentElement;
  var themeButton = document.getElementById("theme-toggle");
  if (themeButton) themeButton.addEventListener("click", function () {
    var dark = root.dataset.theme ? root.dataset.theme === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("st-theme", root.dataset.theme); } catch (e) { /* not saved, still applied */ }
    document.dispatchEvent(new Event("st-theme"));
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", function () { document.dispatchEvent(new Event("st-theme")); });

  var menuButton = document.getElementById("menu-toggle"), nav = document.getElementById("site-nav");
  if (menuButton && nav) {
    var setMenu = function (open) {
      nav.classList.toggle("open", open);
      menuButton.setAttribute("aria-expanded", String(open));
      menuButton.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    };
    menuButton.addEventListener("click", function () { setMenu(!nav.classList.contains("open")); });
    nav.addEventListener("click", function (e) { if (e.target.closest("a")) setMenu(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });
  }
})();
