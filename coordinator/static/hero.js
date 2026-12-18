// The hero illustration. It is a scripted simulation and is labelled as one on the page:
// it never reads project data and nothing in it represents a real contribution.
(function () {
  "use strict";
  var canvas = document.getElementById("hero-canvas");
  if (!canvas || !canvas.getContext) return;
  var ctx = canvas.getContext("2d");
  var W = 560, H = 460, CX = 280, CY = 238;
  var colours = {};

  function readColours() {
    var css = getComputedStyle(document.documentElement);
    ["surface", "ink", "muted", "line", "line-2", "primary", "emerald-fill", "mint", "mint-soft", "amber-fill", "amber-soft"].forEach(function (name) {
      colours[name] = css.getPropertyValue("--" + name).trim();
    });
  }
  function resize() {
    var ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = W * ratio; canvas.height = H * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  // Central collection: 19 cells in a hexagon, the same shape as the logo.
  var cells = [];
  for (var q = -2; q <= 2; q++) for (var r = -2; r <= 2; r++) {
    if (Math.abs(q + r) > 2) continue;
    cells.push({ x: CX + 27 * (q + r / 2), y: CY + 23.4 * r, filled: 0, reserved: false });
  }
  cells.sort(function (a, b) { return Math.hypot(a.x - CX, a.y - CY) - Math.hypot(b.x - CX, b.y - CY); });

  var nodes = [];
  for (var i = 0; i < 6; i++) {
    var angle = Math.PI / 180 * (-90 + 30 + i * 60);
    nodes.push({ x: CX + 212 * Math.cos(angle), y: CY + 172 * Math.sin(angle), busy: 0, pulse: 0 });
  }
  var INBOX = { x: CX, y: 34 };

  function ease(t) { return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }
  function along(a, b, t, bend) {
    var mx = (a.x + b.x) / 2 + (b.y - a.y) * bend, my = (a.y + b.y) / 2 - (b.x - a.x) * bend, u = 1 - t;
    return { x: u * u * a.x + 2 * u * t * mx + t * t * b.x, y: u * u * a.y + 2 * u * t * my + t * t * b.y };
  }

  function doc(x, y, scale, fill, stroke) {
    var w = 13 * scale, h = 16 * scale, c = 4 * scale;
    ctx.beginPath();
    ctx.moveTo(x - w / 2, y - h / 2); ctx.lineTo(x + w / 2 - c, y - h / 2); ctx.lineTo(x + w / 2, y - h / 2 + c);
    ctx.lineTo(x + w / 2, y + h / 2); ctx.lineTo(x - w / 2, y + h / 2); ctx.closePath();
    ctx.fillStyle = fill; ctx.fill(); ctx.strokeStyle = stroke; ctx.lineWidth = 1.25; ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x - w / 2 + 3 * scale, y); ctx.lineTo(x + w / 2 - 3 * scale, y);
    ctx.moveTo(x - w / 2 + 3 * scale, y + 3.5 * scale); ctx.lineTo(x + 1 * scale, y + 3.5 * scale);
    ctx.stroke();
  }
  function hexCell(x, y, radius) {
    ctx.beginPath();
    for (var k = 0; k < 6; k++) {
      var a = Math.PI / 180 * (60 * k - 90);
      ctx[k ? "lineTo" : "moveTo"](x + radius * Math.cos(a), y + radius * Math.sin(a));
    }
    ctx.closePath();
  }

  // One job: copies of a paper go to two volunteers, answers come back, and either match
  // (green) or differ (amber), in which case a third volunteer is asked.
  var jobs = [], clock = 0, nextJob = 0.3, script = 0;
  function freeNodes(count, except) {
    var pool = nodes.filter(function (n) { return !n.busy && except.indexOf(n) < 0; });
    var out = [];
    while (out.length < count && pool.length) out.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]);
    return out.length === count ? out : null;
  }
  function startJob() {
    var cell = cells.filter(function (c) { return !c.reserved; })[0];
    var pair = freeNodes(2, []);
    if (!cell || !pair) return;
    cell.reserved = true;
    pair.forEach(function (n) { n.busy++; });
    script++;
    // The answers meet just outside the collection, on the side their readers are on.
    var mx = pair[0].x + pair[1].x - 2 * CX, my = pair[0].y + pair[1].y - 2 * CY, len = Math.hypot(mx, my);
    if (len < 40) { mx = pair[0].x - CX; my = pair[0].y - CY; len = Math.hypot(mx, my); }
    jobs.push({ cell: cell, readers: pair, contested: script % 4 === 0, phase: "out", t: 0, meet: { x: CX + mx / len * 104, y: CY + my / len * 96 } });
  }
  var SPAN = { out: 1.25, read: 0.7, back: 1.1, check: 0.55, out2: 1.0, read2: 0.6, back2: 1.0, check2: 0.5, file: 0.6 };
  var ORDER = ["out", "read", "back", "check", "out2", "read2", "back2", "check2", "file"];

  function step(dt) {
    clock += dt;
    if (clock > nextJob && jobs.length < 3) { startJob(); nextJob = clock + 0.8 + Math.random() * 0.4; }
    nodes.forEach(function (n) { n.pulse = Math.max(0, n.pulse - dt * 1.6); });
    cells.forEach(function (c) { if (c.filled > 0 && c.filled < 1) c.filled = Math.min(1, c.filled + dt * 2.2); });

    jobs.forEach(function (job) {
      job.t += dt / SPAN[job.phase];
      if (job.phase === "read" || job.phase === "read2") job.readers.forEach(function (n) { n.pulse = 1; });
      if (job.t < 1) return;
      job.t = 0;
      var next = ORDER[ORDER.indexOf(job.phase) + 1];
      if (job.phase === "check" && !job.contested) next = "file";
      if (job.phase === "check" && job.contested) {
        var extra = freeNodes(1, job.readers);
        if (extra) { extra[0].busy++; job.third = extra[0]; job.readers.forEach(function (n) { n.busy--; }); job.firstTwo = job.readers; job.readers = extra; }
        else next = "file";
      }
      if (job.phase === "file") { job.done = true; job.cell.filled = 0.01; job.readers.forEach(function (n) { n.busy--; }); }
      job.phase = next;
    });
    jobs = jobs.filter(function (j) { return !j.done; });

    // When the collection is complete, clear it and start again.
    if (cells.every(function (c) { return c.filled >= 1; }) && !jobs.length) {
      resetAt = resetAt || clock + 1.6;
      if (clock > resetAt) { cells.forEach(function (c) { c.filled = 0; c.reserved = false; }); resetAt = 0; }
    }
  }
  var resetAt = 0;

  function label(text, x, y, align) {
    ctx.font = "500 11px Inter, system-ui, sans-serif";
    ctx.textAlign = align || "center"; ctx.fillStyle = colours.muted; ctx.fillText(text, x, y);
  }

  function draw() {
    ctx.clearRect(0, 0, W, H);
    // connectors
    ctx.setLineDash([2, 5]); ctx.strokeStyle = colours["line-2"]; ctx.lineWidth = 1;
    nodes.forEach(function (n) { ctx.beginPath(); ctx.moveTo(n.x, n.y); ctx.lineTo(CX + (n.x - CX) * 0.47, CY + (n.y - CY) * 0.47); ctx.stroke(); });
    ctx.setLineDash([]);

    // inbox
    doc(INBOX.x - 5, INBOX.y + 2, 1, colours.surface, colours["line-2"]);
    doc(INBOX.x, INBOX.y, 1, colours.surface, colours["line-2"]);
    doc(INBOX.x + 5, INBOX.y - 2, 1, colours.surface, colours.muted);
    label("Papers to read", INBOX.x + 22, INBOX.y + 4, "left");

    // collection
    cells.forEach(function (c) {
      hexCell(c.x, c.y, 12);
      ctx.fillStyle = colours.surface; ctx.fill();
      ctx.strokeStyle = colours["line-2"]; ctx.lineWidth = 1; ctx.stroke();
      if (c.filled > 0) {
        hexCell(c.x, c.y, 12 * Math.min(1, 0.4 + c.filled * 0.6));
        ctx.globalAlpha = Math.min(1, c.filled * 1.4); ctx.fillStyle = colours["emerald-fill"]; ctx.fill(); ctx.globalAlpha = 1;
      }
    });
    label("Shared dataset", CX, CY + 86);

    // volunteers
    nodes.forEach(function (n) {
      if (n.pulse > 0) {
        ctx.beginPath(); ctx.arc(n.x, n.y, 17 + (1 - n.pulse) * 9, 0, Math.PI * 2);
        ctx.strokeStyle = colours["emerald-fill"]; ctx.globalAlpha = n.pulse * 0.5; ctx.lineWidth = 1.5; ctx.stroke(); ctx.globalAlpha = 1;
      }
      ctx.beginPath(); ctx.arc(n.x, n.y, 16, 0, Math.PI * 2);
      ctx.fillStyle = colours["mint-soft"]; ctx.fill(); ctx.strokeStyle = colours.primary; ctx.lineWidth = 1.5; ctx.stroke();
      ctx.beginPath(); ctx.arc(n.x, n.y - 3.5, 3.6, 0, Math.PI * 2); ctx.fillStyle = colours.primary; ctx.fill();
      ctx.beginPath(); ctx.arc(n.x, n.y + 9.5, 7.5, Math.PI * 1.15, Math.PI * 1.85); ctx.lineWidth = 2.4; ctx.stroke();
    });
    label("Volunteers' assistants", CX, H - 12);

    // travelling papers and answers
    jobs.forEach(function (job) {
      var t = ease(job.t);
      if (job.phase === "out" || job.phase === "out2") {
        job.readers.forEach(function (n, k) { var p = along(INBOX, n, t, k ? 0.12 : -0.12); doc(p.x, p.y, 0.95, colours.surface, colours.muted); });
      }
      if (job.phase === "back" || job.phase === "back2") {
        job.readers.forEach(function (n, k) { var p = along(n, job.meet, t, k ? 0.1 : -0.1); doc(p.x, p.y, 0.8, colours.surface, colours.primary); });
        if (job.phase === "back2") (job.firstTwo || []).forEach(function (n, k) { doc(job.meet.x + (k ? 9 : -9), job.meet.y, 0.8, colours["amber-soft"], colours["amber-fill"]); });
      }
      if (job.phase === "read2") (job.firstTwo || []).forEach(function (n, k) { doc(job.meet.x + (k ? 9 : -9), job.meet.y, 0.8, colours["amber-soft"], colours["amber-fill"]); });
      if (job.phase === "out2") (job.firstTwo || []).forEach(function (n, k) { doc(job.meet.x + (k ? 9 : -9), job.meet.y, 0.8, colours["amber-soft"], colours["amber-fill"]); });
      if (job.phase === "check" || job.phase === "check2") {
        var differ = job.phase === "check" && job.contested;
        var fill = differ ? colours["amber-soft"] : colours.mint, stroke = differ ? colours["amber-fill"] : colours["emerald-fill"];
        var gap = differ ? 9 : 9 * (1 - t);
        doc(job.meet.x - gap, job.meet.y, 0.8, fill, stroke); doc(job.meet.x + gap, job.meet.y, 0.8, fill, stroke);
        ctx.beginPath(); ctx.arc(job.meet.x, job.meet.y, 12 + t * 8, 0, Math.PI * 2);
        ctx.strokeStyle = stroke; ctx.globalAlpha = 0.6 * (1 - t); ctx.lineWidth = 1.5; ctx.stroke(); ctx.globalAlpha = 1;
      }
      if (job.phase === "file") {
        var p = along(job.meet, job.cell, t, 0);
        doc(p.x, p.y, 0.8 * (1 - t * 0.45), colours.mint, colours["emerald-fill"]);
      }
    });
  }

  var last = 0, running = false, visible = true;
  function frame(now) {
    if (!running) return;
    var dt = Math.min(0.05, (now - last) / 1000 || 0);
    last = now;
    step(dt); draw();
    requestAnimationFrame(frame);
  }
  function setRunning(on) {
    if (on === running) return;
    running = on;
    if (on) { last = performance.now(); requestAnimationFrame(frame); }
  }

  readColours(); resize();
  if (window.ST && ST.reducedMotion) {
    // A single composed frame: some finished cells and one paper mid-way through.
    cells.slice(0, 9).forEach(function (c) { c.filled = 1; c.reserved = true; });
    startJob(); jobs[0].phase = "back"; jobs[0].t = 0.6;
    draw();
  } else {
    for (var warm = 0; warm < 420; warm++) step(1 / 30);   // start mid-story, not on an empty canvas
    draw();
    new IntersectionObserver(function (entries) { visible = entries[0].isIntersecting; setRunning(visible && !document.hidden); }, { threshold: 0.05 }).observe(canvas);
    document.addEventListener("visibilitychange", function () { setRunning(visible && !document.hidden); });
  }
  document.addEventListener("st-theme", function () { readColours(); draw(); });
  window.addEventListener("resize", function () { resize(); draw(); });
})();
