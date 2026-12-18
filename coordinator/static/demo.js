// The interactive demo. Everything in it is a fixed, invented example held in this file.
// It never contacts the server, so it cannot affect project data or statistics.
// Nothing advances on a timer: the visitor moves through it with the buttons or the keyboard.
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
      "Twice-yearly treatment was more effective.",
  };
  // [label, assistant A, assistant B]. The first six are the structured fields.
  var FIELDS = [
    ["Disease", "River blindness", "River blindness"],
    ["Kind of study", "Randomised trial", "Randomised trial"],
    ["Treatments tested", "ivermectin", "ivermectin"],
    ["Participants", "240", "240"],
    ["Countries", "Ghana", "Ghana"],
    ["Direction of result", "Favoured the treatment", "Favoured the treatment"],
  ];
  var FINDING = ["Twice-yearly ivermectin cleared parasites in more adults than yearly treatment.",
    "More participants were parasite-free with two doses a year than with one."];
  var SUMMARY_NOTE = "AI-generated summary, not independently verified.";

  var STAGES = [
    { t: "Study", title: "One study summary is sent to a volunteer's assistant",
      text: "A title and a short summary are all it receives. This one is made up for the demo." },
    { t: "Extract", title: "Two assistants read it separately",
      text: "Each fills in the same six structured fields and writes one sentence on the key finding. Neither can see the other's answers." },
    { t: "Compare", title: "Six structured fields are checked for agreement",
      text: "A field is settled when at least two assistants gave the same answer and they are a majority. Here all six match." },
    { t: "Published example", title: "The agreed record joins the dataset",
      text: "Agreement shows the assistants were consistent. It does not prove they were right, and no person has reviewed this record." },
  ];
  // The optional branch: one field differs, with the two ways it can end.
  var OUTCOMES = [
    { id: "resolved", tab: "More answers settle it",
      answers: ["240", "204", "240"], winner: "240",
      text: "The paper stays open and a third volunteer is asked. Its answer makes 240 the majority, with two of three. All six fields are now settled.",
      verdict: ["ok", "Resolved by an additional independent answer. The record can be published, exactly like the main example."] },
    { id: "flagged", tab: "They never agree",
      answers: ["240", "204", "240", "204", "236"], winner: null,
      text: "More volunteers are asked, up to five. No answer ever has both two votes and a majority of all answers.",
      verdict: ["wait", "Flagged for future human review. This record is not published and does not enter the dataset. There are no reviewers yet, so it stays unpublished."] },
  ];

  var current = 0, branch = false, outcome = 0;
  var list = h("ol", { class: "demo-steps", "aria-label": "Demo stages" });
  var stage = h("div", { class: "demo-stage", "aria-live": "polite" });
  var progress = h("i");
  var bar = h("div", { class: "demo-progress", "aria-hidden": "true" }, progress);
  var prev = h("button", { class: "btn small", type: "button", text: "Previous" });
  var next = h("button", { class: "btn small primary", type: "button", text: "Next" });
  var replay = h("button", { class: "btn small", type: "button", text: "Replay" });

  STAGES.forEach(function (s, i) {
    var button = h("button", { type: "button", "aria-label": "Stage " + (i + 1) + " of " + STAGES.length + ": " + s.t },
      h("span", { class: "n", text: i + 1 }), h("span", { class: "t", text: s.t }));
    button.addEventListener("click", function () { show(i); });
    list.appendChild(h("li", null, button));
  });
  var branchButton = h("button", { type: "button", class: "branch", "aria-label": "Optional: what happens when answers disagree?" },
    h("span", { class: "n", "aria-hidden": "true", text: "?" }), h("span", { class: "t", text: "What happens when answers disagree?" }));
  branchButton.addEventListener("click", function () { showBranch(0); });
  list.appendChild(h("li", { class: "branch-item" }, branchButton));

  function verdict(kind, text) {
    return h("div", { class: "verdict " + kind }, ST.icon(kind === "ok" ? "check" : "alert"), h("span", { text: text }));
  }
  function table(compare) {
    var body = h("tbody");
    FIELDS.forEach(function (row, r) {
      body.appendChild(h("tr", { class: compare ? "" : "reveal", style: "animation-delay:" + (r * 70) + "ms" }, h("td", { text: row[0] }),
        h("td", { class: "cell" + (compare ? " match" : ""), text: row[1] }), h("td", { class: "cell" + (compare ? " match" : ""), text: row[2] })));
    });
    body.appendChild(h("tr", { class: "summary-row" }, h("td", null, "Key finding", h("small", { text: compare ? "Not compared" : "One sentence" })),
      h("td", { class: "cell na", text: FINDING[0] }), h("td", { class: "cell na", text: FINDING[1] })));
    return h("table", { class: "compare" }, h("thead", null, h("tr", null, h("th", { text: "Field" }), h("th", { text: "Assistant A" }), h("th", { text: "Assistant B" }))), body);
  }
  function branchLink() {
    return h("button", { class: "btn small branch-link", type: "button", onclick: function () { showBranch(0); } },
      "What happens when answers disagree? ", ST.icon("arrow", 14));
  }

  function body(i) {
    if (i === 0) return [h("div", { class: "abstract" }, h("h4", { text: STUDY.title }), h("p", { text: STUDY.text }))];
    if (i === 1) return [table(false)];
    if (i === 2) return [table(true),
      verdict("ok", "All six structured fields match, so the paper is accepted."),
      h("p", { class: "hint", text: "The key finding is free text and is not compared. It is published as an " + SUMMARY_NOTE.charAt(0).toLowerCase() + SUMMARY_NOTE.slice(1) }),
      branchLink()];
    return [h("div", { class: "table-scroll", style: "margin-top:14px" }, h("table", null,
        h("thead", null, h("tr", null, ["Paper", "Disease", "Study", "Treatments", "Participants", "Countries", "Result"].map(function (c) { return h("th", { text: c }); }))),
        h("tbody", null, h("tr", null, [STUDY.id, "River blindness", "Randomised trial", "ivermectin", "240", "Ghana", "Favoured the treatment"].map(function (c) { return h("td", { text: c }); }))))),
      h("p", { class: "finding" }, h("b", { text: "Key finding: " }), FINDING[0], " ", h("span", { class: "pill amber", text: SUMMARY_NOTE })),
      verdict("ok", "Demonstration dataset: 1 record. This row exists only on this page and is not part of the project's data."),
      branchLink()];
  }

  function mark() {
    Array.prototype.forEach.call(list.querySelectorAll("button"), function (b, n) {
      var isBranch = b === branchButton;
      b.classList.toggle("done", !branch && !isBranch && n < current);
      if ((branch && isBranch) || (!branch && !isBranch && n === current)) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
  }
  function show(i) {
    branch = false;
    bar.classList.remove("branch");
    current = Math.max(0, Math.min(STAGES.length - 1, i));
    var s = STAGES[current];
    mark();
    ST.clear(stage);
    stage.appendChild(h("p", { class: "stage-count", text: "Stage " + (current + 1) + " of " + STAGES.length }));
    stage.appendChild(h("h3", { text: s.title }));
    stage.appendChild(h("p", { text: s.text }));
    body(current).forEach(function (node) { stage.appendChild(node); });
    prev.hidden = next.hidden = false;
    // Keep keyboard focus inside the demo when the focused button has just been disabled.
    var focused = document.activeElement;
    next.disabled = current === STAGES.length - 1;
    if (focused === next && next.disabled) prev.focus({ preventScroll: true });
    prev.disabled = current === 0;
    if (focused === prev && prev.disabled) next.focus({ preventScroll: true });
    progress.style.width = ((current + 1) / STAGES.length * 100) + "%";
  }

  function showBranch(which) {
    branch = true;
    outcome = which;
    var o = OUTCOMES[outcome];
    mark();
    ST.clear(stage);
    stage.appendChild(h("p", { class: "stage-count", text: "Optional branch" }));
    stage.appendChild(h("h3", { text: "What happens when answers disagree?" }));
    stage.appendChild(h("p", { text: "Suppose the two assistants had read the number of participants differently: 240 enrolled against 204 who finished. " +
      "With one answer each, that field is not settled. There are two ways this can end." }));
    var tabs = h("div", { class: "tabs", role: "group", "aria-label": "Possible outcomes" }, OUTCOMES.map(function (x, i) {
      return h("button", { type: "button", "aria-pressed": String(i === outcome), text: (i + 1) + ". " + x.tab, onclick: function () { showBranch(i); } });
    }));
    stage.appendChild(tabs);
    stage.appendChild(h("p", { style: "margin-top:12px", text: o.text }));
    stage.appendChild(h("div", { class: "five" }, o.answers.map(function (v, i) {
      return h("div", { class: o.winner ? (v === o.winner ? "match" : "differ") : "differ" }, h("b", { text: v }), "Assistant " + "ABCDE"[i]);
    })));
    stage.appendChild(verdict(o.verdict[0], o.verdict[1]));
    stage.appendChild(h("div", { class: "branch-nav" },
      outcome === 0 ? h("button", { class: "btn small", type: "button", text: "See the other outcome", onclick: function () { showBranch(1); } }) : null,
      h("button", { class: "btn small primary", type: "button", onclick: function () { show(outcome === 0 ? 3 : 2); } },
        outcome === 0 ? "Continue to the published example " : "Return to the successful example ", ST.icon("arrow", 14))));
    if (outcome === 1) stage.appendChild(h("p", { class: "hint", text: "The successful example is a different case, where the answers matched. A flagged record never moves on to publication." }));
    prev.hidden = next.hidden = true;
    progress.style.width = "100%";
    bar.classList.add("branch");
  }
  function restart() { show(0); }
  // Used by the "Try Interactive Demo" button in the page header area.
  ST.playDemo = function () { restart(); var first = list.querySelector("button"); if (first) first.focus({ preventScroll: true }); };

  prev.addEventListener("click", function () { show(current - 1); });
  next.addEventListener("click", function () { show(current + 1); });
  replay.addEventListener("click", restart);
  // Left and right arrow keys step through the main stages when focus is inside the demo.
  root.addEventListener("keydown", function (e) {
    if (branch || e.altKey || e.ctrlKey || e.metaKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    if (e.key === "ArrowRight" && current < STAGES.length - 1) { show(current + 1); e.preventDefault(); }
    if (e.key === "ArrowLeft" && current > 0) { show(current - 1); e.preventDefault(); }
  });

  root.appendChild(list);
  root.appendChild(h("div", { class: "demo-main" },
    h("div", { class: "demo-label" }, h("span", { class: "pill amber", text: "Demonstration" }),
      h("span", { class: "muted small", text: "Fictional study, scripted assistants. Not project data." })),
    stage,
    bar,
    h("div", { class: "demo-controls" }, prev, next, replay, h("span", { class: "spacer" }),
      h("a", { class: "btn small", href: "/join" }, "Start Contributing ", ST.icon("arrow", 14)))));
  show(0);
})();
