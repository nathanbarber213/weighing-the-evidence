// "Where do you stand?": a reader survey that writes a one-page report in the reader's own browser.
// The page supplies <script type="application/json" id="belief-data"> (questions, rules, positions, arguments),
// so questions, scoring and wording are edited in pipelines/knowledge-and-god/sources/, not here.
// Privacy: answers live only in this page's memory. Nothing is sent, stored or logged.
(() => {
  const root = document.getElementById("belief-survey"), src = document.getElementById("belief-data");
  if (!root || !src) return;
  const D = JSON.parse(src.textContent), R = D.rules, POS = D.positions, ARG = D.arguments, STD = D.standards;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  // "a, b and c", or "a; b; and c" when an item has a comma or an "and" of its own
  const list = a => a.length < 2 ? a.join("") : a.some(x => /,| and /.test(x)) ? `${a.slice(0, -1).join("; ")}; and ${a.at(-1)}` : `${a.slice(0, -1).join(", ")} and ${a.at(-1)}`;
  const KIND = {a_priori: "Reasoning", empirical: "Observation", experience: "Personal experience", testimony: "Testimony and tradition", practical: "Practical effects"};

  const Q = [];
  for (const r of D.survey) {
    let q = Q.find(x => x.id === r.question);
    if (!q) Q.push(q = {id: r.question, part: r.part, prompt: r.prompt, many: r.type === "many", max: +r.max, options: []});
    q.options.push({id: r.option, label: r.label, phrase: r.phrase});
  }
  const parts = [...new Set(Q.map(q => q.part))], REQUIRED = ["belief", "sure", "picture"];
  let A = {}, words = "", step = 0;
  const phrase = (id, o = A[id]) => Q.find(q => q.id === id).options.find(x => x.id === o)?.phrase;
  const phrases = id => (A[id] ?? []).map(o => phrase(id, o)).filter(Boolean);
  const has = (id, o) => (A[id] ?? []).includes(o);

  // ---- scoring: 100 points, moved step by step, with a ledger that explains each move ----
  // whole numbers that still total the original amount (largest remainder)
  function whole(shares) {
    const e = Object.entries(shares).filter(([, v]) => v > 0), total = Math.round(e.reduce((s, [, v]) => s + v, 0));
    const out = e.map(([k, v]) => ({k, n: Math.floor(v + 1e-9), r: v - Math.floor(v + 1e-9)}));
    let left = total - out.reduce((s, d) => s + d.n, 0);
    for (const d of [...out].sort((a, b) => b.r - a.r)) if (left-- > 0) d.n++;
    return out.filter(d => d.n > 0).sort((a, b) => b.n - a.n);
  }
  const name = k => k === "affirmed" ? "positions that affirm a divine reality" : POS[k].name.toLowerCase().replace("buddhist", "Buddhist").replace("jain ", "Jain ");
  const say = shares => list(whole(shares).map(d => `${d.n} to ${name(d.k)}`));
  function score() {
    const led = [], pts = {...R.belief[A.belief][A.sure]};
    led.push(`You ${phrase("belief")}, and are ${phrase("sure")} of it. That placed ${say(pts).replace(/^(\d+)/, "$1 points").replace(/^1 points/, "1 point")}.`);
    const move = (to, share, from) => {
      let n = 0;
      for (const k of Object.keys(pts)) if (k !== to && (!from || from.includes(k))) { const m = pts[k] * share / 100; pts[k] -= m; n += m; }
      if (n) pts[to] = (pts[to] ?? 0) + n;
      return n;
    };
    const aff = pts.affirmed ?? 0;
    delete pts.affirmed;
    const add = {};
    if (aff) for (const [k, v] of Object.entries(R.picture[A.picture])) add[k] = aff * v / 100;
    const divided = {...add}, nt = R.nonbelief_to_nontheism[A.picture];
    let moved = 0;
    if (nt) { // a nontheistic picture also draws from the positions that deny or withhold belief in God
      for (const k of ["strong", "weak", "agnosticism"]) if (pts[k]) { const m = pts[k] * nt.share / 100; pts[k] -= m; moved += m; }
      if (moved) add[nt.to] = (add[nt.to] ?? 0) + moved;
    }
    for (const [k, v] of Object.entries(add)) pts[k] = (pts[k] ?? 0) + v;
    const did = [];
    if (aff) did.push(`That divided the ${Math.round(aff)} affirming points: ${say(divided)}.`);
    if (moved >= .5) did.push(`${aff ? "It also" : "That"} moved ${Math.round(moved)} points from atheism and agnosticism to ${name(nt.to)}.`);
    if (!did.length) did.push("No points depended on this, because your first answer affirmed no divine reality.");
    led.push(`You described ultimate reality as ${phrase("picture")}. ${did.join(" ")}`);
    if (A.knowable && R.knowable_to_agnosticism[A.knowable]) {
      const n = move("agnosticism", R.knowable_to_agnosticism[A.knowable]);
      if (n >= .5) led.push(`You ${phrase("knowable")}. That moved ${Math.round(n)} to agnosticism, a claim about knowledge.`);
    }
    if (A.matters && R.matters_to_apatheism[A.matters]) {
      const n = move("apatheism", R.matters_to_apatheism[A.matters]);
      led.push(`You said that your answer ${phrase("matters")}. That moved ${Math.round(n)} to apatheism.`);
    }
    if (led.length === 2) led.push("Your other answers did not move the percentages. They shape the rest of this report.");
    return {rows: whole(pts), led};
  }

  // what the chosen considerations rest on: each carries an equal share, split over the support it needs
  function grounds() {
    const w = A.weigh ?? [], out = {};
    for (const id of w) { const k = ARG[id].support.split("|"); for (const x of k) out[x] = (out[x] ?? 0) + 100 / w.length / k.length; }
    return whole(out);
  }
  function weightFor(id) { // same rule as the chart above, applied to the reader's own list of good reasons
    const k = ARG[id].support.split("|"), ok = k.filter(x => has("support", x)).length;
    return ok === k.length ? 2 : ok ? 1 : 0;
  }

  function tensions() {
    const t = [], believes = ["yes", "lean_yes"].includes(A.belief), denies = ["no", "lean_no"].includes(A.belief);
    const orphan = (A.weigh ?? []).filter(id => A.support?.length && weightFor(id) === 0);
    if (believes && A.picture === "nature") t.push("You affirm a divine reality and also describe reality as nature and nothing beyond it. Pantheism holds both together; is that your view?");
    if (denies && !["nature", "sacred", "buddhist", "jain", "ethical", "something", "animism"].includes(A.picture)) t.push(`You doubt or deny a divine reality, yet the description you chose was ${phrase("picture")}. Is that the God you reject, or one you are still drawn to?`);
    if (denies && A.ethics === "divine_command") t.push("You hold that acts are right because God wills them, yet doubt or deny that God exists. Does anything then make an act right?");
    if (A.mystical === "own" && A.support?.length && !has("support", "experience")) t.push("You have had what you would call a mystical experience, but did not list personal experience as a good reason for belief.");
    else if (orphan.length) t.push(`You are moved by ${phrase("weigh", orphan[0])}, which rests on ${ARG[orphan[0]].support.split("|").map(k => KIND[k].toLowerCase()).join(" and ")}, but you did not list that as a good reason.`);
    if (A.sure === "very" && A.knowable === "no" && A.belief !== "unsure" && A.belief !== "unclear") t.push("You are very sure of your answer and also think that nobody could know it. What is the sureness based on?");
    if (A.standard === "science" && believes) t.push("You hold belief to what science could test, a standard that most descriptions of the divine cannot meet.");
    if (A.standard === "fideism" && has("change", "evidence")) t.push("You hold that belief should not be judged by evidence, but say that new evidence could change your mind.");
    if (["evidentialism", "science"].includes(A.standard) && has("change", "nothing")) t.push("You tie belief to evidence, but can think of nothing that would change your mind.");
    if (A.sure === "very" && A.peers === "lower") t.push("You are very sure, although you think that informed disagreement should lower confidence noticeably.");
    return t.slice(0, 2);
  }

  // the strongest objection on file to the closest position, and a consideration from the other side that meets the reader's own standard
  function challenge(top) {
    const lean = {yes: "Against", lean_yes: "Against", no: "For", lean_no: "For"}[A.belief];
    const order = {Against: ["evil_evidential", "hiddenness", "natural", "disagreement", "debunking", "burden"], For: ["contingency", "finetuning", "moral", "experience", "miracles", "pascal"]};
    const pick = side => order[side].filter(id => !has("weigh", id)).sort((a, b) => (A.support?.length ? weightFor(b) - weightFor(a) : 0))[0];
    const ids = (lean ? [lean] : ["For", "Against"]).map(pick).filter(Boolean);
    return {objection: POS[top].case_against, ids, lean};
  }

  // ---- report ----
  function report() {
    const {rows, led} = score(), top = rows[0], g = grounds(), t = tensions(), c = challenge(top.k), P = s => `<p>${s}</p>`;
    const tie = rows.filter(d => top.n - d.n <= 1).map(d => d.k);
    const bars = (rs, label, cap) => `<table class="bs-bars"><caption>${cap}</caption><tbody>${rs.map(d => `<tr><th scope="row">${esc(label(d.k))}</th><td><span class="bs-bar"><i style="width:${d.n}%"></i></span></td><td class="bs-n">${d.n}%</td></tr>`).join("")}</tbody><tfoot><tr><th scope="row">Total</th><td></td><td class="bs-n">${rs.reduce((s, d) => s + d.n, 0)}%</td></tr></tfoot></table>`;
    // a long tail of tiny shares is added up into one line; the ledger beside it still names each one
    const small = rows.filter(d => d.n < 3), shown = small.length > 1 ? [...rows.filter(d => d.n >= 3), {k: "other", n: small.reduce((s, d) => s + d.n, 0)}] : rows;
    const w = A.weigh ?? [], nf = w.filter(id => ARG[id].side === "For").length, ids = Object.keys(ARG);
    const full = side => ids.filter(id => ARG[id].side === side && weightFor(id) === 2).length, n = side => ids.filter(id => ARG[id].side === side).length;
    const why = [];
    if (A.standard) why.push(`You think that belief in God ${esc(phrase("standard"))} (${STD[A.standard].name.toLowerCase().replace("reformed", "Reformed")}).`);
    if (A.support?.length) why.push(`You accept ${esc(list(phrases("support")))} as ${A.support.length > 1 ? "good reasons" : "a good reason"}. So ${full("For")} of the ${n("For")} arguments for God here and ${full("Against")} of the ${n("Against")} against count in full.`);
    if (w.length) why.push(`What weighs most with you is ${esc(list(phrases("weigh")))} (${nf} for belief, ${w.length - nf} against).`);
    if (A.shaped?.length) why.push(`Your view was shaped most by ${esc(list(phrases("shaped")))}.`);
    const how = ["speech", "mystical", "ethics"].map(q => phrase(q)).filter(Boolean);
    const when = [];
    const wh = phrases("when");
    if (wh.length) when.push(`Your view matters most ${esc(list(wh))}.`); else if (has("when", "rarely")) when.push("The question rarely comes up for you.");
    const ch = phrases("change");
    if (ch.length) when.push(`You could be led to reconsider by ${esc(list(ch))}.`); else if (has("change", "nothing")) when.push("You can think of nothing that would change your mind.");
    if (A.peers) when.push(`You think that informed disagreement ${esc(phrase("peers"))}.`);
    const topNames = tie.map(k => name(k));
    return `<article class="bs-report" tabindex="-1" aria-label="Your report">
      <header><h3>Where you stand on God, knowledge and reality</h3><p class="bs-date">${new Date().toLocaleDateString("en-US", {year: "numeric", month: "long", day: "numeric"})} · Weighing the Evidence</p></header>
      <p class="bs-lead">Your answers fit <b>${esc(list(topNames))}</b> most closely${tie.length > 1 ? ` (about ${top.n}% each)` : ` (${top.n}%)`}. ${tie.length === 1 ? esc(POS[top.k].claim) : ""}</p>
      <div class="bs-cols">
        <section>${bars(shown, k => k === "other" ? "Others, under 3% each" : POS[k].name, "How your answers divide")}${g.length ? bars(g, k => KIND[k], "What your reasons rest on") : ""}</section>
        <section><h4>How this was worked out</h4><ol>${led.map(x => `<li>${esc(x)}</li>`).join("")}</ol></section>
      </div>
      ${why.length ? `<h4>Why you believe it</h4>${P(why.join(" "))}` : ""}
      ${how.length ? `<h4>How you approach God and ethics</h4>${P(`You ${esc(list(how))}.`)}` : ""}
      ${when.length ? `<h4>When it matters, and what could change it</h4>${P(when.join(" "))}` : ""}
      ${t.length ? `<h4>Where your answers pull against each other</h4><ul>${t.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <h4>${c.lean ? "The other side, at its best" : "Something to weigh from each side"}</h4>
      ${P(`${c.lean ? `Against ${esc(name(top.k))}: ${esc(c.objection)} ` : ""}${c.ids.map(id => `<b>${esc(ARG[id].title)}.</b> ${esc(ARG[id].premises.split(" | ").join(" "))}`).join(" ")}`)}
      ${words.trim() ? `<h4>In your own words</h4>${P(esc(words.trim()))}` : ""}
      <footer>The author's scoring rules measure how closely your answers match each position, not how likely it is to be true.</footer>
    </article>
    <div class="bs-btns"><button type="button" class="bs-btn" data-a="print">Print or save as PDF</button><button type="button" class="bs-btn ghost" data-a="copy">Copy as text</button><button type="button" class="bs-btn ghost" data-a="edit">Change answers</button><button type="button" class="bs-btn ghost" data-a="clear">Clear and start again</button><span role="status" class="bs-status"></span></div>`;
  }

  function show() {
    root.innerHTML = report();
    root.querySelector(".bs-report").focus({preventScroll: true});
    root.scrollIntoView({behavior: "smooth", block: "start"});
    const on = (a, f) => root.querySelector(`[data-a=${a}]`).onclick = f, st = root.querySelector(".bs-status");
    on("print", () => {
      const copy = document.createElement("div");
      copy.id = "bs-print"; copy.append(root.querySelector(".bs-report").cloneNode(true));
      document.body.append(copy); document.body.classList.add("bs-printing");
      addEventListener("afterprint", () => { copy.remove(); document.body.classList.remove("bs-printing"); }, {once: true});
      window.print();
    });
    on("copy", async () => {
      try { await navigator.clipboard.writeText(root.querySelector(".bs-report").innerText); st.textContent = "Copied."; }
      catch { st.textContent = "Your browser blocked copying. Select the report and copy it instead."; }
    });
    on("edit", () => { step = 0; form(true); });
    on("clear", () => { A = {}; words = ""; step = 0; form(true); });
  }

  // ---- questions ----
  function form(focus) {
    const qs = Q.filter(q => q.part === parts[step]), last = step === parts.length - 1;
    root.innerHTML = `<form class="bs-form" novalidate><p class="bs-step">Part ${step + 1} of ${parts.length}</p><h3 tabindex="-1">${esc(parts[step])}</h3>
      ${qs.map(q => `<fieldset data-q="${q.id}"><legend>${esc(q.prompt)}${q.many ? ` <small>${q.max >= q.options.length ? "Choose any that apply." : `Choose up to ${q.max}.`}</small>` : REQUIRED.includes(q.id) ? "" : " <small>Optional</small>"}</legend>
        <p class="bs-err" id="bs-e-${q.id}" aria-live="polite"></p>
        ${q.options.map(o => `<label><input type="${q.many ? "checkbox" : "radio"}" name="bs-${q.id}" value="${o.id}" aria-describedby="bs-e-${q.id}" ${(q.many ? has(q.id, o.id) : A[q.id] === o.id) ? "checked" : ""}> <span>${esc(o.label)}</span></label>`).join("")}</fieldset>`).join("")}
      ${last ? `<div class="bs-words"><label for="bs-words">In a sentence or two, what do you believe and why? <small>Optional; printed on your report</small></label><textarea id="bs-words" rows="3" maxlength="200">${esc(words)}</textarea></div>` : ""}
      <div class="bs-btns">${step ? `<button type="button" class="bs-btn ghost" data-a="back">Back</button>` : ""}<button type="submit" class="bs-btn">${last ? "Write my report" : "Continue"}</button></div></form>`;
    const f = root.querySelector("form");
    f.addEventListener("change", e => {
      const box = e.target.closest("fieldset");
      if (!box) return;
      const q = Q.find(x => x.id === box.dataset.q), err = box.querySelector(".bs-err");
      err.textContent = "";
      if (!q.many) { A[q.id] = e.target.value; return; }
      let v = [...box.querySelectorAll("input:checked")].map(i => i.value);
      const solo = {when: "rarely", change: "nothing"}[q.id];
      if (solo && v.length > 1 && v.includes(solo)) { // "none of these" answers stand alone
        v = e.target.value === solo ? [solo] : v.filter(x => x !== solo);
        box.querySelectorAll("input").forEach(i => { i.checked = v.includes(i.value); });
      }
      if (v.length > q.max) { e.target.checked = false; v = v.filter(x => x !== e.target.value); err.textContent = `Up to ${q.max}. Clear one to choose another.`; }
      A[q.id] = v;
    });
    f.querySelector("#bs-words")?.addEventListener("input", e => { words = e.target.value; });
    f.querySelector("[data-a=back]")?.addEventListener("click", () => { step--; form(true); });
    f.addEventListener("submit", e => {
      e.preventDefault();
      const miss = qs.filter(q => REQUIRED.includes(q.id) && !A[q.id]);
      miss.forEach(q => { root.querySelector(`#bs-e-${q.id}`).textContent = "Please choose an answer; the report needs this one."; });
      if (miss.length) { root.querySelector(`[data-q=${miss[0].id}] input`).focus(); return; }
      if (last) show(); else { step++; form(true); }
    });
    if (focus) { root.querySelector("h3").focus({preventScroll: true}); root.scrollIntoView({behavior: "smooth", block: "start"}); }
  }
  window.beliefSurvey = {set: a => { A = a; }, words: w => { words = w; }, score, show}; // used by the page's tests
  form(false);
})();
