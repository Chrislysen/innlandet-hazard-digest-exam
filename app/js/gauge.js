// Mjøsa at Hamar: saved daily means compared with NVE's statistical flood levels. For comparison only.
import { h, fmtDate, fmtShort, fmtTime, fmtDay } from "./util.js";

const NS = "http://www.w3.org/2000/svg";
const STAT_KEYS = ["mean", "5", "20", "50", "200", "1000"];
const SCALE_FLOOR = 121.0;  // anything below this is drawn at the bottom with an explicit "below scale" note

function s(tag, attrs, txt) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (txt) e.textContent = txt;
  return e;
}

// Label positions: keep each label near its own height, at least `gap` apart, and inside [minY, maxY].
export function placeLabels(ys, gap, minY, maxY) {
  const order = ys.map((y, i) => [y, i]).sort((a, b) => a[0] - b[0]);
  const out = order.map(([y]) => Math.min(Math.max(y, minY), maxY));
  for (let k = 1; k < out.length; k++) out[k] = Math.max(out[k], out[k - 1] + gap);
  if (out.length && out[out.length - 1] > maxY) {
    out[out.length - 1] = maxY;
    for (let k = out.length - 2; k >= 0; k--) out[k] = Math.min(out[k], out[k + 1] - gap);
  }
  const res = new Array(ys.length);
  order.forEach(([, i], k) => { res[i] = out[k]; });
  return res;
}

function peakRange(mj) {
  const p = mj.hans_2023_peak || {};
  const win = typeof p.window === "string" ? p.window.split("/") : p.window;
  if (Array.isArray(win) && win.length === 2) return { range: win, derived: false };
  const keys = Object.keys(mj.daily_mean_nn2000 || {}).filter(k => k.startsWith(String(p.date || "").slice(0, 4))).sort();
  return keys.length ? { range: [keys[0], keys[keys.length - 1]], derived: true } : null;
}

export function windowStats(mj, warning) {
  const means = mj.daily_mean_nn2000 || {};
  const days = (warning.days || []).map(d => d.date);
  const have = days.filter(d => typeof means[d] === "number");
  const missing = days.filter(d => typeof means[d] !== "number");
  const vs = have.map(d => means[d]);
  return { days, have, missing, lo: vs.length ? Math.min(...vs) : null, hi: vs.length ? Math.max(...vs) : null };
}

export function gauge(mj, warning, day, lang, t, open) {
  const means = mj.daily_mean_nn2000 || {};
  const lv = mj.statistical_levels_nn2000 || {};
  const win = windowStats(mj, warning);
  const dayMean = typeof means[day] === "number" ? means[day] : null;
  const peak = mj.hans_2023_peak, pr = peakRange(mj);
  const latest = mj.latest;
  const rangeTxt = pr ? `${pr.derived ? t("gSeries") + " " : ""}${fmtShort(pr.range[0], lang)}–${fmtDate(pr.range[1], lang)}` : null;

  // marks: [value, colour, line 1, line 2, table "what", table "when"]
  const marks = [];
  marks.push({ v: dayMean, colour: "#5b3fa0", l1: `${t("gScopeDay")}: ${dayMean !== null ? dayMean.toFixed(2) : "—"}`,
    l2: `${fmtDay(day, lang)}${dayMean === null ? ` · ${t("gNoDay")}` : ""}`,
    what: t("gScopeDay"), when: fmtDay(day, lang) });
  if (win.days.length > 1) {
    const rng = win.lo === null ? "—" : win.lo === win.hi ? win.hi.toFixed(2) : `${win.lo.toFixed(2)}–${win.hi.toFixed(2)}`;
    marks.push({ v: win.hi, band: win.lo !== null ? [win.lo, win.hi] : null, colour: "#7c62c4",
      l1: `${t("gScopeWindow")}: ${rng}`, l2: t("gCoverage")(win.have.length, win.days.length),
      what: t("gScopeWindow"), when: `${fmtShort(win.days[0], lang)}–${fmtDate(win.days[win.days.length - 1], lang)}`,
      valueText: rng });
  }
  if (peak) marks.push({ v: peak.nn2000, colour: "#8f1c1c", l1: `${t("gPeak")}: ${peak.nn2000.toFixed(2)}`,
    l2: `${fmtDate(peak.date, lang)}${rangeTxt ? ` (${t("gPeakIn")(rangeTxt)})` : ""}`,
    what: `${t("gPeak")} Hans 2023${rangeTxt ? ` ${t("gPeakIn")(rangeTxt)}` : ""}`, when: fmtDate(peak.date, lang) });
  if (latest) marks.push({ v: latest.nn2000, colour: "#08519c", l1: `${t("gLatest")}: ${latest.nn2000.toFixed(2)}`,
    l2: `${fmtTime(mj.latest_time || latest.time, lang)} · ${mj.retrieved ? t("gRetrieved")(fmtTime(mj.retrieved, lang)) : t("gNotLive")}`,
    what: `${t("gLatest")} (${t("gNotLive")})`, when: fmtTime(mj.latest_time || latest.time, lang) });

  const all = [...STAT_KEYS.map(k => lv[k]), ...marks.flatMap(m => [m.v, ...(m.band || [])])].filter(v => typeof v === "number");
  const lo = Math.max(SCALE_FLOOR, Math.floor((Math.min(122.6, ...all) - 0.15) * 10) / 10);
  const hi = Math.ceil((Math.max(129.3, ...all) + 0.1) * 10) / 10;
  const W = 280, H = 280, top = 12, bot = H - 16, X0 = 112, X1 = 136;  // tube between X0 and X1
  const y = v => bot - (Math.min(Math.max(v, lo), hi) - lo) / (hi - lo) * (bot - top);

  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true", focusable: "false" });
  svg.append(s("rect", { x: X0, y: top, width: X1 - X0, height: bot - top, rx: 4, fill: "#e8edf3" }));
  if (latest) svg.append(s("rect", { x: X0, y: y(latest.nn2000), width: X1 - X0, height: bot - y(latest.nn2000), rx: 4, fill: "#4292c6" }));
  const statPos = placeLabels(STAT_KEYS.filter(k => typeof lv[k] === "number").map(k => y(lv[k])), 13, top + 4, bot);
  STAT_KEYS.filter(k => typeof lv[k] === "number").forEach((k, i) => {
    const yy = y(lv[k]);
    svg.append(s("line", { x1: X0 - 6, x2: X1, y1: yy, y2: yy, stroke: "#5b6474", "stroke-width": 1 }),
      s("text", { x: X0 - 9, y: statPos[i] + 4, "text-anchor": "end", "font-size": 11.5, fill: "#1b2230" },
        `${k === "mean" ? t("mean") : t("yr")(k)} ${lv[k].toFixed(1)}`));
  });
  svg.append(s("text", { x: X0 - 9, y: bot + 12, "text-anchor": "end", "font-size": 10.5, fill: "#475467" }, lo.toFixed(1)));

  const shown = marks.map((m, i) => ({ ...m, letter: "ABCD"[i] })).filter(m => typeof m.v === "number");
  const pos = placeLabels(shown.map(m => y(m.v)), 21, top + 10, bot - 6);
  shown.forEach((m, i) => {
    const my = y(m.v), ly = pos[i];
    if (m.band) svg.append(s("rect", { x: X0, y: y(m.band[1]) - 1.5, width: X1 - X0, height: Math.max(3, y(m.band[0]) - y(m.band[1]) + 3),
      rx: 3, fill: m.colour, opacity: 0.6 }));
    svg.append(s("line", { x1: X1, x2: 226, y1: my, y2: my, stroke: m.colour, "stroke-width": 1.8, "stroke-dasharray": "4 2" }),
      s("path", { d: `M226 ${my} L240 ${ly}`, stroke: m.colour, "stroke-width": 1.5, fill: "none" }),
      s("circle", { cx: 251, cy: ly, r: 10, fill: m.colour }),
      s("text", { x: 251, y: ly + 4.5, "text-anchor": "middle", "font-size": 12.5, "font-weight": 700, fill: "#fff" }, m.letter));
  });
  const legend = h("ol", { class: "gkey" }, ...marks.map((m, i) => h("li", null,
    h("span", { class: "gbadge", style: `background:${m.colour}`, "aria-hidden": "true" }, "ABCD"[i]),
    h("span", null, h("b", null, m.l1 + (typeof m.v === "number" && m.v < lo ? ` (${t("gBelow")})` : "")), h("br"), h("span", { class: "small" }, m.l2)))));

  const rows = [
    ...marks.map(m => [m.what, m.valueText || (typeof m.v === "number" ? m.v.toFixed(2) : "—"), m.when]),
    ...STAT_KEYS.filter(k => typeof lv[k] === "number").map(k => [k === "mean" ? t("mean") : t("yr")(k), lv[k].toFixed(2), "NVE 3/2025"]),
  ];
  const coverage = win.days.length ? h("p", { class: "small" }, h("b", null, t("gCoverage")(win.have.length, win.days.length)),
    win.missing.length ? ` · ${t("gMissing")}: ${win.missing.map(d => fmtShort(d, lang)).join(", ")}` : "") : null;
  return h("details", { class: "card gauge", open }, h("summary", null, t("gauge")),
    coverage, h("div", { class: "gwrap" }, svg, legend),
    h("details", { class: "small" }, h("summary", null, t("gTable")),
      h("table", { class: "gtable" }, h("thead", null, h("tr", null, h("th", { scope: "col" }, t("gWhat")),
        h("th", { scope: "col" }, t("gValue")), h("th", { scope: "col" }, t("gWhen")))),
        h("tbody", null, ...rows.map(r => h("tr", null, h("th", { scope: "row" }, r[0]), h("td", null, r[1]), h("td", null, r[2])))))),
    h("p", { class: "small muted" }, t("gaugeNote")),
    h("p", { class: "small muted" }, mj.conversion || ""));
}
