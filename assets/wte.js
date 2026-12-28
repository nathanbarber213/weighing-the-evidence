// Shared chart wrapper for every dashboard (design standards: accessibility checklist).
//
//   import {figure} from "../../assets/wte.js"
//   figure(Plot.plot({...}), {takeaway: "Prices stay below $4 in 9 of 10 scenarios", data: rows,
//          columns: {year: "Year", price: "Price ($/MMBtu)"}, filename: "prices.csv"})
//
// It (1) states the chart's takeaway as a visible sentence and as the chart's accessible name,
// (2) puts the numbers behind the chart in a keyboard-reachable table, so nothing is hover-only,
// and (3) offers the same rows as a CSV download.

const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const fmt = v => v == null || (typeof v === "number" && !isFinite(v)) ? "" :
  v instanceof Date ? v.toISOString().slice(0, 10) :
  typeof v === "number" ? (Math.abs(v) >= 1000 ? v.toLocaleString("en-US", {maximumFractionDigits: 0}) :
                           String(+v.toPrecision(4))) : String(v);

export function figure(chart, {takeaway = "", data = null, columns = null, filename = "data.csv", maxRows = 400, note = ""} = {}) {
  const fig = document.createElement("figure");
  fig.className = "wte-figure";
  if (takeaway) {
    const t = document.createElement("p");
    t.className = "wte-takeaway";
    t.innerHTML = esc(takeaway);
    fig.append(t);
  }
  if (chart) {
    for (const svg of (chart.tagName?.toLowerCase() === "svg" ? [chart] : chart.querySelectorAll?.("svg") ?? [])) {
      if (svg.closest(".wte-figure-legend")) continue;
      svg.setAttribute("role", "img");
      if (takeaway && !svg.getAttribute("aria-label")) svg.setAttribute("aria-label", takeaway);
    }
    fig.append(chart);
  }
  if (note) {
    const n = document.createElement("p");
    n.className = "wte-fignote";
    n.innerHTML = note;
    fig.append(n);
  }
  if (data && data.length) {
    const cols = columns ? Object.entries(columns) : Object.keys(data[0]).map(k => [k, k]);
    const det = document.createElement("details");
    det.className = "wte-data";
    const rows = data.slice(0, maxRows);
    det.innerHTML = `<summary>Data behind this chart (${data.length} row${data.length === 1 ? "" : "s"})</summary>
      <div class="wte-table-wrap" tabindex="0" role="region" aria-label="Data table"><table>
      <thead><tr>${cols.map(([, l]) => `<th scope="col">${esc(l)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(r => `<tr>${cols.map(([k]) => `<td>${esc(fmt(typeof k === "function" ? k(r) : r[k]))}</td>`).join("")}</tr>`).join("")}</tbody>
      </table></div>${data.length > maxRows ? `<p class="wte-fignote">Showing the first ${maxRows} rows; the download has all ${data.length}.</p>` : ""}`;
    const a = document.createElement("a");
    a.className = "wte-download";
    a.textContent = `Download CSV (${filename})`;
    a.download = filename;
    const csv = [cols.map(([, l]) => `"${String(l).replace(/"/g, '""')}"`).join(","),
      ...data.map(r => cols.map(([k]) => { const v = fmt(r[k]); return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; }).join(","))].join("\n");
    a.href = URL.createObjectURL(new Blob([csv], {type: "text/csv"}));
    det.append(a);
    fig.append(det);
  }
  return fig;
}

// Hover boxes for every chart on the site (runs once when a page imports this file).
//
// Observable Plot draws its tips inside the chart: it cuts each line at a fixed width, and anything past the
// chart's edge is clipped by the page. This script reads the full text of whichever tip Plot is showing
// and displays it in a box of our own, which wraps long lines and always stays inside the window.
// It does the same for hand-drawn charts that label their shapes with an SVG <title>.
// Charts need no changes: keep using Plot.tip(...), tip: true or <title>.
(() => {
  if (window.wteTips) return;
  window.wteTips = true;
  const TIP = 'svg g[aria-label="tip"] > g';
  const box = document.createElement("div");
  box.className = "wte-tip";
  box.setAttribute("aria-hidden", "true"); // the same facts are in each chart's data table
  box.hidden = true;
  document.body.append(box);
  let queued = false, held = null; // held: the SVG <title> currently shown in the box

  // One line of a Plot tip. A line that was cut carries its full value in a <title>.
  function readLine(line) {
    const full = [...line.children].find(c => c.tagName === "title")?.textContent;
    let label = "", swatch = null, value = "";
    for (const n of line.childNodes) {
      if (n.nodeType === 3) value += n.data;
      else if (n.tagName === "tspan") {
        if (n.getAttribute("font-weight") === "bold") label = n.textContent;
        else if (n.hasAttribute("fill")) swatch = n.getAttribute("fill");
      }
    }
    return {label, swatch, value: (full ?? value).replace(/\u200b/g, "").trim()};
  }

  function fill(lines) {
    box.replaceChildren(...lines.map(({label, value, swatch}) => {
      const row = document.createElement("div");
      if (label) { const b = document.createElement("b"); b.textContent = label + " "; row.append(b); }
      row.append(value || (label ? "" : "\u00a0"));
      if (swatch) { const i = document.createElement("i"); i.style.background = swatch; row.append(i); }
      return row;
    }));
  }

  // Above the point if there is room, otherwise below, and never outside the window.
  function place(x, y) {
    box.hidden = false;
    const w = box.offsetWidth, h = box.offsetHeight, W = document.documentElement.clientWidth, H = window.innerHeight, gap = 14, pad = 8;
    const left = Math.max(pad, Math.min(x - w / 2, W - w - pad));
    let top = y - h - gap;
    if (top < pad) top = y + gap;
    if (top + h > H - pad) { // too tall for either side: sit beside the point if possible
      top = Math.max(pad, H - h - pad);
      const side = x + gap + w < W - pad ? x + gap : x - gap - w > pad ? x - gap - w : left;
      box.style.left = `${side}px`; box.style.top = `${top}px`;
      return;
    }
    box.style.left = `${left}px`; box.style.top = `${top}px`;
  }

  function sync() {
    queued = false;
    if (held) return;
    const g = document.querySelector(TIP), m = g?.getScreenCTM();
    if (!m) { box.hidden = true; return; }
    fill([...g.querySelectorAll(":scope > text > tspan")].map(readLine));
    place(m.e, m.f);
  }
  const queue = () => { if (!queued) { queued = true; requestAnimationFrame(sync); } };

  // Hand-drawn charts: lift the <title> out while the pointer is on the shape, so the browser's own box stays away.
  function release() {
    if (!held) return;
    held.el.prepend(held.title);
    held = null;
    box.hidden = true;
  }
  document.addEventListener("pointerover", e => {
    if (held && held.el.contains(e.target)) return;
    release();
    if (!(e.target instanceof SVGElement)) return;
    for (let el = e.target; el instanceof SVGElement && el.tagName !== "svg"; el = el.parentNode) {
      const title = [...el.children].find(c => c.tagName === "title" && c.textContent.trim());
      if (!title || el.closest('g[aria-label="tip"]')) continue;
      if (document.querySelector(TIP)) return; // Plot is already showing a tip here
      title.remove();
      held = {el, title};
      fill(title.textContent.trim().split("\n").map(value => ({value})));
      place(e.clientX, e.clientY);
      return;
    }
  });
  document.addEventListener("pointermove", e => { if (held) place(e.clientX, e.clientY); });
  document.documentElement.addEventListener("pointerleave", release);

  new MutationObserver(queue).observe(document.querySelector("main") ?? document.body, {childList: true, subtree: true});
  addEventListener("scroll", () => { release(); queue(); }, {passive: true, capture: true});
  addEventListener("resize", queue);
})();
