// The interactive demo. Everything in it is a fixed, invented example held in this file.
// It never contacts the server, so it cannot affect project data or statistics.
(function () {
  "use strict";
  var root = document.getElementById("demo-root");
  if (!root) return;
  var h = ST.h;

  var STUDY = {
    id: "DEMO-001",
    title: "Twice-yearly ivermectin for river blindness in two districts",
    text: "We randomly assigned 240 adults in two districts of Ghana to ivermectin once a year or twice a year. " +
      "After 24 months, skin parasites were undetectable in 71% of the twice-yearly group and 52% of the yearly group. " +
      "204 participants completed follow-up. Twice-yearly treatment was more effective.",
  };
  // [label, assistant A, assistant B, assistant C]; null label marks the fact that is not voted on.
  var FACTS = [
    ["Disease", "River blindness", "River blindness", "River blindness"],
    ["Kind of study", "Randomised trial", "Randomised trial", "Randomised trial"],
    ["Treatments tested", "ivermectin", "ivermectin", "ivermectin"],
    ["Participants", "240", "204", "240"],
    ["Countries", "Ghana", "Ghana", "Ghana"],
    ["Direction of result", "Favoured the treatment", "Favoured the treatment", "Favoured the treatment"],
    ["Key finding", "Twice-yearly ivermectin cleared parasites in more adults than yearly treatment.",
      "More participants were parasite-free with two doses a year than with one.", "Two doses a year worked better than one."],
  ];
  var STEPS = [
    { t: "The study", title: "A volunteer's assistant receives one study summary",
      text: "This is everything it is sent: a title and a short summary. This one is made up for the demo." },
    { t: "First assistant", title: "It notes down seven facts",
      text: "The same seven facts for every study, taken only from what the summary says." },
    { t: "Second assistant", title: "Another volunteer's assistant reads the same summary",
      text: "It works independently. Neither assistant can see the other's answers." },
    { t: "Compare", title: "The answers are compared, fact by fact",
      text: "Six of the seven facts are voted on. Where the two assistants gave the same answer, the fact turns green." },
    { t: "A disagreement", title: "One fact does not match",
      text: "One assistant counted everyone enrolled, the other counted those who finished. With one vote each, nothing is settled, so the paper stays open." },
    { t: "Third opinion", title: "A third volunteer is asked",
      text: "Its answer makes 240 the majority, with two of three votes. Every voted fact is now settled." },
    { t: "No agreement", title: "And when volunteers never agree?",
      text: "Up to five are asked. If no answer has both two votes and a majority, the paper is not published. It goes to a person to decide." },
    { t: "Into the dataset", title: "The agreed record joins the dataset",
      text: "Agreement shows the assistants were consistent. It does not prove they were right, which is why real projects also need expert spot-checks." },
  ];
  var STEP_MS = 3400;

  var current = 0, playing = false, timer = null, started = false;
  var list = h("ol", { class: "demo-steps", "aria-label": "Demo steps" });
  var stage = h("div", { class: "demo-stage", "aria-live": "polite" });
  var progress = h("i");
  var prev = h("button", { class: "btn small", type: "button", text: "Previous" });
  var next = h("button", { class: "btn small", type: "button", text: "Next" });
  var replayLabel = h("span", { text: "Play" });
  var replay = h("button", { class: "btn small primary", type: "button" }, replayLabel);

  STEPS.forEach(function (step, i) {
    var button = h("button", { type: "button", "aria-label": "Step " + (i + 1) + ": " + step.t },
      h("span", { class: "n", text: i + 1 }), h("span", { class: "t", text: step.t }));
    button.addEventListener("click", function () { stop(); show(i); });
    list.appendChild(h("li", null, button));
  });

  function table(step) {
    var cols = step >= 5 ? 3 : step >= 2 ? 2 : 1;
    var head = h("tr", null, h("th", { text: "Fact" }), h("th", { text: "Assistant A" }),
      cols > 1 ? h("th", { text: "Assistant B" }) : null, cols > 2 ? h("th", { text: "Assistant C" }) : null);
    var body = h("tbody");
    FACTS.forEach(function (row, r) {
      var voted = r < 6, differs = row[1] !== row[2];
      var tr = h("tr", { class: (step === 1 || step === 2 || step === 5) ? "reveal" : "", style: "animation-delay:" + (r * 90) + "ms" }, h("td", { text: row[0] }));
      for (var c = 1; c <= cols; c++) {
        var cls = "cell";
        if (!voted && step >= 3) cls = "cell na";
        else if (step >= 3 && cols >= 2) {
          if (!differs) cls += " match";
          else if (step === 3) cls += "";
          else if (step === 4) cls += " differ";
          else cls += row[c] === "240" ? " match" : " differ";
        }
        tr.appendChild(h("td", { class: cls, text: row[c] }));
      }
      body.appendChild(tr);
    });
    return h("table", { class: "compare" }, h("thead", null, head), body);
  }

  function verdict(kind, text) {
    return h("div", { class: "verdict " + kind }, ST.icon(kind === "ok" ? "check" : "alert"), h("span", { text: text }));
  }

  function body(step) {
    if (step === 0) return h("div", { class: "abstract" }, h("h4", { text: STUDY.title }), h("p", { text: STUDY.text }));
    if (step === 6) {
      return [h("div", { class: "five" }, ["240", "204", "240", "204", "236"].map(function (v, i) {
        return h("div", null, h("b", { text: v }), "Assistant " + "ABCDE"[i]);
      })), verdict("wait", "A different, made-up outcome for the same fact: two votes at most, never a majority of five. Status: human review required.")];
    }
    if (step === 7) {
      return [h("div", { class: "table-scroll", style: "margin-top:14px" }, h("table", null,
        h("thead", null, h("tr", null, ["Paper", "Disease", "Study", "Treatments", "Participants", "Countries", "Result"].map(function (c) { return h("th", { text: c }); }))),
        h("tbody", null, h("tr", null, [STUDY.id, "River blindness", "Randomised trial", "ivermectin", "240", "Ghana", "Favoured the treatment"].map(function (c) { return h("td", { text: c }); }))))),
        verdict("ok", "Demonstration dataset: 1 record. This row exists only on this page and is not part of the project's data.")];
    }
    var parts = [table(step)];
    if (step === 3) parts.push(h("p", { class: "hint", text: "The key finding is free text, so it is carried along and not voted on." }));
    if (step === 4) parts.push(verdict("wait", "Participants: 240 against 204. No majority yet, so another volunteer is asked."));
    if (step === 5) parts.push(verdict("ok", "Participants: 240 has two of three votes. All six voted facts are settled."));
    return parts;
  }

  function show(i) {
    current = Math.max(0, Math.min(STEPS.length - 1, i));
    var step = STEPS[current];
    Array.prototype.forEach.call(list.querySelectorAll("button"), function (b, n) {
      b.classList.toggle("done", n < current);
      if (n === current) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
    ST.clear(stage);
    stage.appendChild(h("h3", { text: step.title }));
    stage.appendChild(h("p", { text: step.text }));
    [].concat(body(current)).forEach(function (node) { stage.appendChild(node); });
    prev.disabled = current === 0;
    next.disabled = current === STEPS.length - 1;
    if (!playing) progress.style.width = ((current + 1) / STEPS.length * 100) + "%";
  }

  function stop() {
    playing = false;
    clearTimeout(timer);
    progress.style.transition = "none";
  }
  function tick() {
    if (!playing) return;
    progress.style.transition = "none";
    progress.style.width = (current / STEPS.length * 100) + "%";
    void progress.offsetWidth;
    progress.style.transition = "width " + STEP_MS + "ms linear";
    progress.style.width = ((current + 1) / STEPS.length * 100) + "%";
    timer = setTimeout(function () {
      if (current === STEPS.length - 1) { stop(); return; }
      show(current + 1);
      tick();
    }, STEP_MS);
  }
  function play() {
    stop();
    started = true;
    replayLabel.textContent = "Replay";
    show(0);
    if (ST.reducedMotion) return;          // step through by hand instead of auto-advancing
    playing = true;
    tick();
  }
  ST.playDemo = play;

  prev.addEventListener("click", function () { stop(); show(current - 1); });
  next.addEventListener("click", function () { stop(); started = true; replayLabel.textContent = "Replay"; show(current + 1); });
  replay.addEventListener("click", play);

  root.appendChild(list);
  root.appendChild(h("div", { class: "demo-main" },
    h("div", { class: "demo-label" }, h("span", { class: "pill amber", text: "Demonstration" }),
      h("span", { class: "muted small", text: "Fictional study, scripted assistants. Not project data." })),
    stage,
    h("div", { class: "demo-progress", "aria-hidden": "true" }, progress),
    h("div", { class: "demo-controls" }, prev, next, replay, h("span", { class: "spacer" }),
      h("a", { class: "btn small", href: "/join" }, "Start Contributing ", ST.icon("arrow", 14)))));
  show(0);
  progress.style.width = "0";
})();
