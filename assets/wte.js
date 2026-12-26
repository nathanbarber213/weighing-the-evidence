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
