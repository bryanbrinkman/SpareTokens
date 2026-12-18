// Share cards, drawn on a canvas from the contributor's server-side record only.
(function () {
  "use strict";
  var FORMATS = { landscape: [1200, 630, "Landscape 1200 × 630"], square: [1080, 1080, "Square 1080 × 1080"], story: [1080, 1920, "Story 1080 × 1920"] };
  var SANS = "Inter, 'Inter Variable', system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif";
  var MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace";
  var C = { bg: "#f7f5ef", ink: "#1d2320", muted: "#59625c", forest: "#14503a", emerald: "#1f9d6b", mint: "#cdeedd", line: "#d9d5c7", amber: "#9a5a06", amberSoft: "#fbefd3", amberLine: "#e6c27a" };
  ST.SHARE_FORMATS = FORMATS;

  function wrap(ctx, text, maxWidth) {
    var words = text.split(/\s+/), lines = [], line = "";
    words.forEach(function (word) {
      var test = line ? line + " " + word : word;
      if (ctx.measureText(test).width > maxWidth && line) { lines.push(line); line = word; } else line = test;
    });
    if (line) lines.push(line);
    return lines;
  }
  function fit(ctx, text, maxWidth, size, weight, family) {
    do { ctx.font = weight + " " + size + "px " + family; size -= 2; } while (ctx.measureText(text).width > maxWidth && size > 18);
  }
  function logo(ctx, x, y, s, a, b) {
    [[16, 16, 4.2], [16, 6.6, 3.3], [7.9, 11.3, 3.3], [7.9, 20.7, 3.3], [16, 25.4, 3.3], [24.1, 20.7, 3.3]].forEach(function (c) {
      ctx.beginPath(); ctx.arc(x + c[0] * s, y + c[1] * s, c[2] * s, 0, Math.PI * 2); ctx.fillStyle = a; ctx.fill();
    });
    ctx.beginPath(); ctx.arc(x + 26.4 * s, y + 9 * s, 3.3 * s, 0, Math.PI * 2); ctx.fillStyle = b; ctx.fill();
  }
  function pill(ctx, text, x, y, size, fg, bg, border) {
    ctx.font = "600 " + size + "px " + SANS;
    var w = ctx.measureText(text).width + size * 1.5, hgt = size * 2;
    ctx.beginPath(); ctx.roundRect(x, y, w, hgt, hgt / 2); ctx.fillStyle = bg; ctx.fill(); ctx.strokeStyle = border; ctx.lineWidth = 2; ctx.stroke();
    ctx.fillStyle = fg; ctx.textBaseline = "middle"; ctx.fillText(text, x + size * 0.75, y + hgt / 2 + 1); ctx.textBaseline = "alphabetic";
    return w;
  }

  var LAYOUT = {
    landscape: { pad: 64, logo: 1.5, brand: 28, head: 56, lead: 66, headY: 198, count: 96, countY: 394, label: 28, proj: 26, projY: 440, name: 24, nameY: 478, pillY: 502, pill: 19, url: 22, spread: 1.95, text: 700 },
    square: { pad: 84, logo: 2, brand: 36, head: 80, lead: 94, headY: 300, count: 160, countY: 630, label: 40, proj: 36, projY: 704, name: 32, nameY: 758, pillY: 800, pill: 26, url: 30, spread: 1.5, text: 912, note: 24 },
    story: { pad: 84, logo: 2.2, brand: 40, head: 96, lead: 112, headY: 600, count: 200, countY: 1100, label: 46, proj: 40, projY: 1184, name: 36, nameY: 1246, pillY: 1300, pill: 28, url: 32, spread: 1.6, text: 912, note: 26 },
  };

  // `p` is the profile object from the server; `site` and `project` come from the page.
  ST.drawCard = function (canvas, format, p, site, project) {
    var W = FORMATS[format][0], H = FORMATS[format][1], L = LAYOUT[format], pad = L.pad;
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext("2d");
    ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);

    // small units gathering into a solid mass in one corner, like the logo
    for (var i = 0; i * 46 < W; i++) for (var j = 0; j * 46 < H; j++) {
      var near = 1 - Math.hypot((W - i * 46) / W, (H - j * 46) / H) * L.spread;
      if (near <= 0.02) continue;
      ctx.beginPath(); ctx.arc(i * 46 + 23, j * 46 + 23, 3 + near * 13, 0, Math.PI * 2);
      ctx.fillStyle = near > 0.55 ? C.forest : near > 0.3 ? C.emerald : C.mint; ctx.globalAlpha = 0.3 + near * 0.7; ctx.fill();
    }
    ctx.globalAlpha = 1;

    logo(ctx, pad, pad - 4, L.logo, C.forest, C.emerald);
    ctx.fillStyle = C.ink; ctx.font = "650 " + L.brand + "px " + SANS; ctx.fillText("Spare Tokens", pad + 40 * L.logo, pad + 22 * L.logo);

    var y = L.headY;
    ctx.font = "680 " + L.head + "px " + SANS;
    wrap(ctx, "I put my spare AI tokens to work.", L.text).forEach(function (line) { ctx.fillText(line, pad, y); y += L.lead; });

    var count = Number(p.contributions).toLocaleString("en-US");
    ctx.fillStyle = C.forest; ctx.font = "700 " + L.count + "px " + MONO; ctx.fillText(count, pad, L.countY);
    var cw = ctx.measureText(count).width;
    ctx.fillStyle = C.muted; ctx.font = "500 " + L.label + "px " + SANS;
    ctx.fillText(p.contributions === 1 ? "contribution" : "contributions", pad + cw + L.label * 0.6, L.countY);

    ctx.fillStyle = C.ink; fit(ctx, "to " + project, L.text, L.proj, "550", SANS); ctx.fillText("to " + project, pad, L.projY);
    var pillY = L.pillY;
    if (!p.anonymous) { ctx.fillStyle = C.muted; fit(ctx, "Contributed as " + p.name, L.text, L.name, "500", SANS); ctx.fillText("Contributed as " + p.name, pad, L.nameY); }
    else pillY -= L.nameY - L.projY;

    var earned = (p.achievements || []).filter(function (a) { return a.earned; });
    var top = ["c1000", "c500", "c100", "c50", "c10", "days30", "days7", "founding", "first"]
      .map(function (id) { return earned.filter(function (a) { return a.id === id; })[0]; }).filter(Boolean)[0];
    var px = pad;
    if (top) px += pill(ctx, top.name, px, pillY, L.pill, C.forest, "#e6f4ec", C.emerald) + 12;
    if (p.all_fictional) pill(ctx, "Fictional-data pilot", px, pillY, L.pill, C.amber, C.amberSoft, C.amberLine);

    ctx.fillStyle = C.muted; ctx.font = "500 " + L.url + "px " + MONO;
    ctx.fillText(site.replace(/^https?:\/\//, ""), pad, H - pad + 6);
    if (p.all_fictional && L.note) {
      ctx.font = "450 " + L.note + "px " + SANS;
      // two short lines, so the note stays clear of the dot field
      ctx.fillText("Pilot tasks use invented studies.", pad, H - pad - L.url - 16 - L.note * 1.35);
      ctx.fillText("Not real research results.", pad, H - pad - L.url - 16);
    }
  };
})();
