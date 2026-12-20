// "Guess first" quiz shared by every dashboard. Each page supplies <script type="application/json" id="quiz-data">,
// written at render time from the page's own data, so answers follow the data when it refreshes.
(() => {
  const el = document.getElementById("quiz-data");
  if (!el) return;
  const Q = JSON.parse(el.textContent), qs = Q.questions;
  const key = "quiz-seen:" + location.pathname;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const fmt = (q, v) => (q.prefix || "") + Number(v).toLocaleString(undefined, {maximumFractionDigits: q.decimals ?? 0}) + (q.unit || "");
  let i = 0, score = 0, answered = [], back = null, lastFocus = null;

  const fab = document.createElement("button");
  fab.className = "qz-fab"; fab.type = "button"; fab.textContent = "Test yourself";
  fab.onclick = () => open(answered.length && answered.length < qs.length ? "q" : "intro");
  document.body.appendChild(fab);

  function shell(inner) {
    if (!back) {
      back = document.createElement("div"); back.className = "qz-back";
      back.addEventListener("click", e => { if (e.target === back) close(); });
      document.body.appendChild(back);
      requestAnimationFrame(() => back.classList.add("on"));
    }
    back.innerHTML = `<div class="qz-card" role="dialog" aria-modal="true" aria-labelledby="qz-h">${inner}</div>`;
    back.querySelector(".qz-x")?.addEventListener("click", close);
    (back.querySelector(".qz-focus") || back.querySelector("button:not(.qz-x)"))?.focus();
  }
  function close() {
    localStorage.setItem(key, "1");
    if (back) { back.remove(); back = null; }
    fab.textContent = answered.length && answered.length < qs.length ? `Back to quiz (${answered.length}/${qs.length})` : "Test yourself";
    lastFocus?.focus?.();
  }
  addEventListener("keydown", e => { if (e.key === "Escape" && back) close(); });

  function open(what) {
    lastFocus = document.activeElement;
    localStorage.setItem(key, "1");
    if (what === "intro") { i = 0; score = 0; answered = []; intro(); } else ask();
  }
  function intro() {
    shell(`<div class="qz-top"><span>${qs.length} quick guesses</span><button class="qz-x" aria-label="Close">×</button></div>
      <h3 id="qz-h">${esc(Q.title || "Test your instincts first?")}</h3>
      <p>${esc(Q.intro || "Guess before you explore. Each answer comes from this dashboard's data, with a link to the chart that shows it.")}</p>
      <div class="qz-btns"><button class="qz-btn ghost" data-a="later">Maybe later</button><button class="qz-btn qz-focus" data-a="go">Start</button></div>`);
    back.querySelector('[data-a=later]').onclick = close;
    back.querySelector('[data-a=go]').onclick = ask;
  }
  const dots = () => `<span class="qz-dots" aria-label="Question ${i + 1} of ${qs.length}">${qs.map((_, k) => `<i class="${k < i ? "done" : k === i ? "now" : ""}"></i>`).join("")}</span>`;

  function ask() {
    const q = qs[i];
    let body;
    if (q.type === "choice") {
      body = `<div class="qz-opts">${q.options.map((o, k) => `<button class="qz-opt" data-k="${k}">${esc(o)}</button>`).join("")}</div><div class="qz-after"></div>`;
    } else {
      const mid = q.start ?? (q.min + q.max) / 2;
      body = `<div class="qz-num"><output>${fmt(q, mid)}</output>
        <input type="range" min="${q.min}" max="${q.max}" step="${q.step || 1}" value="${mid}" aria-label="Your guess" class="qz-focus">
        <div class="qz-ends"><span>${fmt(q, q.min)}</span><span>${fmt(q, q.max)}</span></div></div>
        <div class="qz-after"><div class="qz-btns"><button class="qz-btn" data-a="lock">Lock in my guess</button></div></div>`;
    }
    shell(`<div class="qz-top">${dots()}<button class="qz-x" aria-label="Close">×</button></div>
      <h3 id="qz-h">${esc(q.q)}</h3>${q.hint ? `<p style="color:#6b6e75;font-size:14px">${esc(q.hint)}</p>` : ""}${body}`);
    if (q.type === "choice") {
      back.querySelectorAll(".qz-opt").forEach(b => b.onclick = () => {
        const k = +b.dataset.k, ok = k === q.answer;
        back.querySelectorAll(".qz-opt").forEach((x, j) => { x.disabled = true; if (j === q.answer) x.classList.add("right"); else if (j === k) x.classList.add("wrong"); });
        reveal(ok, ok ? "Right." : `Not quite: it's ${q.options[q.answer]}.`);
      });
    } else {
      const r = back.querySelector("input"), out = back.querySelector("output");
      r.oninput = () => out.textContent = fmt(q, r.value);
      back.querySelector("[data-a=lock]").onclick = () => {
        const g = +r.value, span = q.max - q.min, ok = Math.abs(g - q.answer) <= (q.tolerance ?? span * 0.1);
        r.disabled = true;
        const pos = v => Math.max(0, Math.min(100, (v - q.min) / span * 100));
        back.querySelector(".qz-num").insertAdjacentHTML("beforeend",
          `<div class="qz-bar"><b class="you" style="left:${pos(g)}%"></b><b class="real" style="left:${pos(q.answer)}%"></b></div>
           <div class="qz-key"><span style="--c:#8a8d94">You: ${fmt(q, g)}</span><span style="--c:#1f9d6b">Actual: ${fmt(q, q.answer)}</span></div>`);
        reveal(ok, ok ? "Close!" : "Not quite.");
      };
    }
  }
  function reveal(ok, head) {
    const q = qs[i];
    if (ok) score++;
    answered.push(ok);
    const last = i === qs.length - 1;
    back.querySelector(".qz-after").innerHTML = `<div class="qz-res"><strong>${esc(head)}</strong>${esc(q.explain)}</div>
      <div class="qz-btns">${q.target ? `<button class="qz-btn ghost" data-a="see">Show me in the dashboard</button>` : ""}
      <button class="qz-btn qz-focus" data-a="next">${last ? "See my score" : "Next question"}</button></div>`;
    back.querySelector(".qz-focus").focus();
    back.querySelector("[data-a=next]").onclick = () => { i++; last ? done() : ask(); };
    const see = back.querySelector("[data-a=see]");
    if (see) see.onclick = () => { i++; close(); if (i >= qs.length) fab.textContent = "See my score", fab.onclick = () => { lastFocus = document.activeElement; done(); }; jump(q.target); };
  }
  function jump(t) {
    const hs = [...document.querySelectorAll("main h2, main h3, main h4")];
    const h = hs.find(x => x.textContent.trim().toLowerCase().startsWith(t.toLowerCase()));
    if (!h) return;
    const sec = h.closest("section") || h;
    h.scrollIntoView({behavior: "smooth", block: "start"});
    sec.classList.remove("qz-flash"); void sec.offsetWidth; sec.classList.add("qz-flash");
  }
  function done() {
    const n = qs.length;
    const line = score === n ? "Every one. You know this ground." : score >= n - 1 ? "Strong instincts." : score >= n / 2 ? "About half. The charts below fill in the rest." : "Plenty of surprises here. Good reason to explore.";
    shell(`<div class="qz-top"><span>Done</span><button class="qz-x" aria-label="Close">×</button></div>
      <h3 id="qz-h">${score} of ${n} guesses ${score === 1 ? "was" : "were"} right or close</h3><p>${line}</p>
      <div class="qz-btns"><button class="qz-btn ghost" data-a="again">Try again</button><button class="qz-btn qz-focus" data-a="explore">Explore the dashboard</button></div>`);
    back.querySelector("[data-a=again]").onclick = () => { i = 0; score = 0; answered = []; ask(); };
    back.querySelector("[data-a=explore]").onclick = () => { answered = []; close(); };
    fab.onclick = () => open(answered.length && answered.length < qs.length ? "q" : "intro");
  }

  // First visit only: offer the quiz once the page has settled.
  if (!localStorage.getItem(key)) setTimeout(() => { if (!back) open("intro"); }, 1500);
})();
