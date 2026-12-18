// Research explorer: search, filter, sort and expand papers.
(function () {
  "use strict";
  var form = document.getElementById("filters"), list = document.getElementById("papers");
  if (!form || !list) return;
  var h = ST.h, PAGE = 12;
  var count = document.getElementById("result-count"), more = document.getElementById("more");
  var offset = 0, total = 0, request = 0, facetsLoaded = false, rule = { quorum: 2, target: 3, max: 5 };

  // Restore filters from the address so a filtered view can be linked to.
  var params = new URLSearchParams(location.search);
  ["q", "state", "sort"].forEach(function (name) { if (params.get(name)) form.elements[name].value = params.get(name); });

  function query() {
    var out = new URLSearchParams();
    ["q", "state", "disease", "design", "sort"].forEach(function (name) {
      var value = form.elements[name].value.trim();
      if (value && !(name === "sort" && value === "recent")) out.set(name, value);
    });
    return out;
  }

  function progressText(p) {
    var n = p.contributions;
    if (p.state === "awaiting") return "No contributions yet. A paper needs at least " + rule.quorum + " matching answers.";
    if (p.state === "consensus") return "Consensus from " + ST.plural(n, "contribution") + ".";
    if (p.state === "review") return ST.plural(n, "contribution") + " without agreement on all six structured fields. Not published.";
    if (n < rule.quorum) return ST.plural(n, "contribution") + " so far. It needs a matching answer from another volunteer.";
    return ST.plural(n, "contribution") + " that do not all agree. Up to " + rule.max + " volunteers are asked.";
  }
  function reviewText(p) {
    if (p.human_verified) return "Reviewed by a person.";
    if (p.state === "review") return "Flagged for future human review. No reviewer has been assigned: there are no reviewers and no review tool yet, so this paper stays unpublished.";
    if (p.state === "consensus") return "Not reviewed by a person. This record reflects agreement between AI assistants on six structured fields only.";
    return "Not reviewed by a person.";
  }
  function sourceNode(p) {
    if (p.fictional) return h("p", null, h("span", { class: "mono", text: p.source_id }), ". Fictional test study written for the pilot. There is no real source.");
    var m = /^(MED|PMC):(.+)$/.exec(p.source_id);
    return h("p", null, h("span", { class: "mono", text: p.source_id }), m ? [" ", h("a", { href: "https://europepmc.org/abstract/" + m[1] + "/" + encodeURIComponent(m[2]),
      target: "_blank", rel: "noopener noreferrer", text: "View on Europe PMC" })] : null);
  }
  function facts(p) {
    var f = p.fields, v = p.votes || {};
    var rows = [["Disease", ST.label("disease", f.disease), v.disease], ["Kind of study", ST.label("design", f.study_design), v.study_design],
      ["Treatments tested", (f.interventions || []).join(", ") || "None", v.interventions],
      ["Participants", f.sample_size === null || f.sample_size === undefined ? "Not stated" : ST.fmt(f.sample_size), v.sample_size],
      ["Countries", (f.countries || []).map(ST.titleCase).join(", ") || "Not stated", v.countries],
      ["Direction of result", ST.label("outcome", f.outcome_direction), v.outcome_direction]];
    return [h("dl", { class: "facts" }, rows.map(function (r) {
      return h("div", null, h("dt", { text: r[0] }), h("dd", null, r[1], r[2] ? h("span", { class: "votes", title: "Volunteers who gave this answer, out of all answers", text: r[2] + " agreed" }) : null));
    })), h("h4", { text: "Key finding" }), h("p", { text: f.key_finding || "" }),
      h("p", { class: "muted small" }, h("span", { class: "pill amber", text: "AI-generated summary, not independently verified" }),
        " One assistant's sentence. It was not compared with any other answer.")];
  }

  function card(p) {
    var id = "paper-" + p.order;
    var detail = h("div", { class: "detail", id: id, hidden: true });
    var button = h("button", { type: "button", "aria-expanded": "false", "aria-controls": id },
      h("span", { class: "title", text: p.title }), ST.status(p.state),
      h("span", { class: "meta" }, h("span", { class: "pill " + (p.fictional ? "amber" : "green"), text: p.fictional ? "Fictional test study" : "Published study" }),
        h("span", { class: "id", text: p.source_id }),
        h("span", { text: ST.plural(p.contributions, "contribution") }),
        p.last_activity ? h("span", { text: "active " + ST.ago(p.last_activity) }) : null));
    var article = h("article", { class: "paper" }, button, detail);
    button.addEventListener("click", function () {
      var open = detail.hidden;
      if (open && !detail.firstChild) {
        detail.appendChild(h("h4", { text: "Study summary" })); detail.appendChild(h("p", { text: p.summary }));
        detail.appendChild(h("h4", { text: "Source" })); detail.appendChild(sourceNode(p));
        detail.appendChild(h("h4", { text: "Contribution progress" })); detail.appendChild(h("p", { text: progressText(p) }));
        if (p.fields) { detail.appendChild(h("h4", { text: "Six structured fields, agreed by volunteers' assistants" })); facts(p).forEach(function (n) { detail.appendChild(n); }); }
        else if (p.state !== "awaiting") detail.appendChild(h("p", { class: "muted small", text: "Individual answers are not shown. The six structured fields appear here only once volunteers have reached agreement." }));
        detail.appendChild(h("h4", { text: "Human review" })); detail.appendChild(h("p", { text: reviewText(p) }));
      }
      detail.hidden = !open;
      article.classList.toggle("open", open);
      button.setAttribute("aria-expanded", String(open));
    });
    return article;
  }

  function fillFacets(facets) {
    if (facetsLoaded) return;
    facetsLoaded = true;
    [["disease", "disease"], ["design", "design"]].forEach(function (pair) {
      var select = form.elements[pair[0]];
      facets[pair[0]].forEach(function (value) { select.appendChild(h("option", { value: value, text: ST.label(pair[1], value) })); });
      if (params.get(pair[0])) select.value = params.get(pair[0]);
    });
  }

  function load(append) {
    var mine = ++request, q = query();
    if (!append) { offset = 0; history.replaceState(null, "", q.toString() ? "?" + q : location.pathname); }
    q.set("offset", offset); q.set("limit", PAGE);
    if (!append) { ST.clear(list); for (var i = 0; i < 3; i++) list.appendChild(h("div", { class: "paper skeleton", style: "min-height:74px" })); count.textContent = "Loading papers…"; }
    more.disabled = true;
    ST.api("/api/papers?" + q).then(function (r) {
      if (mine !== request) return;
      rule = r.rule; total = r.total;
      fillFacets(r.facets);
      if (!append) ST.clear(list);
      r.items.forEach(function (p) { list.appendChild(card(p)); });
      offset += r.items.length;
      var filtered = query().toString().replace(/(^|&)sort=[^&]*/, "") !== "";
      count.textContent = total ? "Showing " + offset + " of " + ST.plural(total, "paper") + (filtered ? " matching your filters." : ".") : "";
      if (!total) list.appendChild(h("div", { class: "card empty" }, h("h4", { text: filtered ? "No papers match those filters" : "No papers are loaded yet" }),
        h("p", { text: filtered ? "Try a different search, or clear a filter." : "Papers appear here as soon as the project adds them." }),
        filtered ? h("button", { class: "btn small", type: "button", text: "Clear filters", onclick: function () { form.reset(); load(false); } }) : null));
      more.hidden = offset >= total;
      more.disabled = false;
    }, function () {
      if (mine !== request) return;
      if (!append) ST.clear(list);
      count.textContent = "";
      list.appendChild(h("div", { class: "card empty" }, h("h4", { text: "Papers could not be loaded" }),
        h("p", { text: navigator.onLine ? "The server did not answer. It may be waking up." : "You appear to be offline." }),
        h("button", { class: "btn small", type: "button", text: "Try again", onclick: function () { load(false); } })));
      more.hidden = true;
    });
  }

  var timer;
  form.addEventListener("input", function (e) {
    clearTimeout(timer);
    timer = setTimeout(function () { load(false); }, e.target.name === "q" ? 260 : 0);
  });
  form.addEventListener("submit", function (e) { e.preventDefault(); load(false); });
  more.addEventListener("click", function () { load(true); });

  if (ST.boot.pilot !== "all") {
    var note = document.getElementById("export-note");
    if (note && ST.boot.pilot === "none") note.hidden = true;
    else if (note) note.textContent = "Rows with synthetic set to True are invented test studies, not real research.";
  }
  load(false);
})();
