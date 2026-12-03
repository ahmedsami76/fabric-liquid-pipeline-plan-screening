"use strict";
/* The local views draw themselves from the JSON block in the page. No network, no library.
   Names and labels are data: they go into the page with textContent, never as markup. */
const D = JSON.parse(document.getElementById("lab-data").textContent);
const SVG = "http://www.w3.org/2000/svg";
const css = (name) => getComputedStyle(document.body).getPropertyValue(name).trim();

/* Text from the tables is plain ASCII. On the page a unit and a minus sign are shown as such; `raw` keeps a text as it is. */
const pretty = (text) => String(text).replace(/\bdegC\b/g, "°C").replace(/\bm3\b/g, "m³").replace(/(^|[\s(])-(?=\d)/g, "$1−");
function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value; else if (key === "text") node.textContent = pretty(value); else if (key === "raw") node.textContent = value; else node.setAttribute(key, value);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined) node.append(kid.nodeType ? kid : document.createTextNode(pretty(kid)));
  return node;
}
function svg(tag, attrs, ...kids) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs || {})) if (value !== null && value !== undefined) node.setAttribute(key, value);
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined) node.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return node;
}
const has = (value) => value !== null && value !== undefined && value !== "";
function num(value, digits = 0) {
  if (!has(value)) return "";
  return Number(value).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
function signed(value, digits = 0) {
  if (!has(value)) return "";
  const shown = num(Math.abs(value), digits);
  if (Number(shown.replace(/,/g, "")) === 0) return shown;          // a value that rounds to zero carries no sign
  return (value > 0 ? "+" : "−") + shown;
}
const cu = (value) => (has(value) ? num(value) + " CU" : "");
const pct = (value, digits = 1) => (has(value) ? num(value * 100, digits) + "%" : "");
/* The two predicted quantities. They have different units and are never put on one axis or added together. */
const QUANTITY = { dp_kpa: "segment drop", temperature_c: "outlet temperature" };
const UNIT = { dp_kpa: "kPa", temperature_c: "°C" };
const DIGITS = { dp_kpa: 0, temperature_c: 1 };
const FINE = { dp_kpa: 1, temperature_c: 3 };
const MARK = { eligible: "✓", flagged: "!", rejected: "✕" };

function chip(status) {
  const known = MARK[status] ? status : "none";
  return el("span", { class: "status " + known }, el("span", { class: "mark", "aria-hidden": "true", text: MARK[status] || "–" }), status);
}
function table(caption, columns, rows, emptyText) {
  const head = el("tr", null, columns.map((c) => el("th", { class: c.num ? "num" : null, scope: "col", text: c.title })));
  const body = rows.map((row) => el("tr", null, columns.map((c) => {
    const value = c.get(row);
    return el("td", { class: c.num ? "num" : null }, has(value) ? value : (c.blank || ""));
  })));
  if (!rows.length) body.push(el("tr", null, el("td", { colspan: columns.length, class: "muted", text: emptyText || "Nothing to show." })));
  return el("div", { class: "scroll" }, el("table", null, el("caption", { text: caption }), el("thead", null, head), el("tbody", null, body)));
}
function fill(id, ...kids) {
  const node = document.getElementById(id);
  if (node) node.replaceChildren(...kids.flat().filter(Boolean).map((kid) => (typeof kid === "string" ? pretty(kid) : kid)));
  return node;
}
const facts = (pairs) => pairs.filter(([, value]) => has(value)).map(([key, value]) => el("div", null, el("span", { text: key }), value));

/* ---------------------------------------------------------------------------------------------- tooltip */
const tip = el("div", { id: "tip", role: "status" });
document.body.append(tip);
function showTip(x, y, kids) {
  tip.replaceChildren(...kids);
  tip.style.display = "block";
  const box = tip.getBoundingClientRect();
  tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - box.width - 8)) + "px";
  tip.style.top = Math.max(8, Math.min(y + 14, innerHeight - box.height - 8)) + "px";
}
const hideTip = () => { tip.style.display = "none"; };
function hover(node, kids) {
  node.addEventListener("pointermove", (event) => showTip(event.clientX, event.clientY, kids()));
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("focus", () => { const box = node.getBoundingClientRect(); showTip(box.left + box.width / 2, box.top, kids()); });
  node.addEventListener("blur", hideTip);
}
function niceStep(span, target) {
  const raw = span / Math.max(target, 1), power = Math.pow(10, Math.floor(Math.log10(raw))), unit = raw / power;
  return (unit <= 1 ? 1 : unit <= 2 ? 2 : unit <= 5 ? 5 : 10) * power;
}
function ticks(low, high, target) {
  const step = niceStep(high - low || 1, target), start = Math.floor(low / step + 1e-9) * step, out = [];
  for (let value = start; value < high + step * 0.999; value += step) out.push(Math.round(value / step) * step);
  out.step = step;
  return out;
}
const tickText = (value, step) => (Math.abs(value) >= 10000 ? num(value / 1000, Math.abs(value) % 1000 ? 1 : 0) + "K" : num(value, step >= 1 ? 0 : step >= 0.1 ? 1 : 2));
function legend(items) {
  return el("div", { class: "legend" }, items.map((item) => el("span", null, el("i", { class: item.kind || "", style: (item.kind === "ring" ? "border-color:" : "background:") + item.color }), item.name)));
}

/* ------------------------------------------------------- horizontal bars: one, stacked, or a small group */
function hbar(host, spec) {
  // A row has `segments` (stacked end to end) or `bars` (a group of thin bars, one under the other).
  const W = spec.width || 580, digits = spec.digits || 0, grouped = spec.rows.some((r) => r.bars);
  const left = Math.min(W * 0.42, 16 + 6.6 * Math.max(...spec.rows.map((r) => Math.max(r.label.length, (r.sub || "").length)))), right = 78;
  const groupSize = grouped ? Math.max(...spec.rows.map((r) => r.bars.length)) : 1, thick = grouped ? 12 : 18;
  const rowH = grouped ? groupSize * (thick + 2) + 16 : (spec.rows.some((r) => r.sub) ? 46 : 36), top = 8, H = top + rowH * spec.rows.length + 30;
  const ends = spec.rows.flatMap((r) => (r.bars ? r.bars.map((bar) => bar.value || 0) : [r.segments.reduce((sum, seg) => sum + (seg.value || 0), 0)]));
  const low = Math.min(0, ...ends), high = Math.max(0, ...ends);
  const marks = ticks(low, high, W < 450 ? 3 : 5), min = Math.min(low, marks[0]), max = Math.max(high, marks[marks.length - 1]);
  const x = (value) => left + (value - min) / (max - min || 1) * (W - left - right);
  const name = (key) => spec.series.find((entry) => entry.key === key);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": spec.label });
  for (const mark of marks) {
    root.append(svg("line", { class: "grid", x1: x(mark), x2: x(mark), y1: top, y2: H - 26 }));
    root.append(svg("text", { x: x(mark), y: H - 10, "text-anchor": "middle" }, tickText(mark, marks.step)));
  }
  root.append(svg("text", { x: W - 4, y: H - 10, "text-anchor": "end" }, spec.unit));
  const draw = (row, key, from, value, mid, height, rounded, gap) => {
    const a = Math.min(x(from), x(from + value)), b = Math.max(x(from), x(from + value));
    const width = Math.max(b - a - gap, 1), start = value >= 0 ? a + gap : a, r = rounded ? Math.min(4, width / 2) : 0, y0 = mid - height / 2, y1 = mid + height / 2;
    const path = value >= 0
      ? `M${start},${y0}H${start + width - r}a${r},${r} 0 0 1 ${r},${r}V${y1 - r}a${r},${r} 0 0 1 ${-r},${r}H${start}Z`
      : `M${start + width},${y0}H${start + r}a${r},${r} 0 0 0 ${-r},${r}V${y1 - r}a${r},${r} 0 0 0 ${r},${r}H${start + width}Z`;
    const mark = svg("path", { d: path, fill: name(key).color });
    const hit = svg("rect", { class: "hit", x: a - 2, y: mid - height / 2 - 3, width: b - a + 4, height: height + 6, tabindex: 0,
      "aria-label": `${row.label}, ${name(key).name}: ${num(value, digits)} ${spec.unit}` });
    hover(hit, () => [el("div", null, el("strong", { text: num(value, digits) + " " + spec.unit })), el("div", { class: "muted", text: name(key).name + " · " + row.label })]);
    hit.addEventListener("pointerenter", () => mark.classList.add("lifted"));
    hit.addEventListener("pointerleave", () => mark.classList.remove("lifted"));
    root.append(mark, hit);
  };
  const value = (v, at, mid) => root.append(svg("text", { class: "value", x: x(at) + (v >= 0 ? 6 : -6), y: mid + 4, "text-anchor": v >= 0 ? "start" : "end" }, spec.signed ? signed(v, digits) : num(v, digits)));
  spec.rows.forEach((row, index) => {
    const mid = top + rowH * index + rowH / 2;
    root.append(svg("text", { class: "name", x: left - 10, y: mid + (row.sub ? -3 : 4), "text-anchor": "end" }, row.label));
    if (row.sub) root.append(svg("text", { x: left - 10, y: mid + 12, "text-anchor": "end" }, row.sub));
    if (row.bars) {
      row.bars.forEach((bar, order) => {
        const y = mid + (order - (row.bars.length - 1) / 2) * (thick + 2);
        if (has(bar.value)) { draw(row, bar.key, 0, bar.value, y, thick, true, 0); value(bar.value, bar.value, y); }
      });
    } else {
      let at = 0;
      const live = row.segments.filter((seg) => has(seg.value) && seg.value !== 0);
      live.forEach((seg, order) => { draw(row, seg.key, at, seg.value, mid, thick, order === live.length - 1, order > 0 ? 2 : 0); at += seg.value; });
      value(at, at, mid);
    }
  });
  root.append(svg("line", { class: "axis", x1: x(0), x2: x(0), y1: top, y2: H - 26 }));
  host.replaceChildren(...(spec.series.length > 1 ? [legend(spec.series)] : []), root);
}

/* -------------------------------------------- lines over the delivery window, with an error band and flat criteria */
function lines(host, spec) {
  const W = 580, H = 300, left = 58, right = spec.rightLabels ? 112 : 22, top = 14, bottom = 44;
  const n = spec.x.length, values = [], digits = spec.digits || 0;
  spec.series.forEach((s) => s.values.forEach((v, i) => { if (has(v)) { values.push(v); if (s.band) { values.push(v - (s.band[i] || 0), v + (s.band[i] || 0)); } } }));
  (spec.marks || []).forEach((m) => { if (has(m.value)) values.push(m.value); });
  if (!values.length) { host.replaceChildren(el("p", { class: "muted", text: "No values to draw." })); return; }
  const marksY = ticks(Math.min(...values), Math.max(...values), 5), min = marksY[0], max = marksY[marksY.length - 1];
  const x = (i) => left + (n === 1 ? 0.5 : i / (n - 1)) * (W - left - right), y = (v) => top + (max - v) / (max - min || 1) * (H - top - bottom);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": spec.label });
  for (const mark of marksY) {
    root.append(svg("line", { class: "grid", x1: left, x2: W - right, y1: y(mark), y2: y(mark) }));
    root.append(svg("text", { x: left - 8, y: y(mark) + 4, "text-anchor": "end" }, tickText(mark, marksY.step)));
  }
  root.append(svg("text", { x: 12, y: top + 2, transform: `rotate(-90 12 ${top + 2})`, "text-anchor": "end" }, spec.unit));
  const every = Math.ceil(n / (spec.maxLabels || 12));
  spec.x.forEach((label, i) => { if (i % every === 0) root.append(svg("text", { x: x(i), y: H - bottom + 18, "text-anchor": "middle" }, label)); });
  if (spec.xTitle) root.append(svg("text", { x: (left + W - right) / 2, y: H - 6, "text-anchor": "middle" }, spec.xTitle));
  const labels = [];
  for (const mark of spec.marks || []) {
    if (!has(mark.value)) continue;
    root.append(svg("line", { class: "criterion", x1: left, x2: W - right, y1: y(mark.value), y2: y(mark.value) }));
    labels.push({ y: y(mark.value), text: mark.short || mark.name });
  }
  for (const s of spec.series) {
    const points = s.values.map((v, i) => (has(v) ? [x(i), y(v), i] : null)).filter(Boolean);
    if (s.band) {
      const upper = points.map(([px, , i]) => `${px},${y(s.values[i] + (s.band[i] || 0))}`), lower = points.map(([px, , i]) => `${px},${y(s.values[i] - (s.band[i] || 0))}`).reverse();
      root.append(svg("polygon", { points: upper.concat(lower).join(" "), fill: s.color, opacity: 0.16 }));
    }
    if (!s.points) root.append(svg("polyline", { points: points.map(([px, py]) => `${px},${py}`).join(" "), fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    if (s.points) for (const [px, py] of points) root.append(svg("circle", { cx: px, cy: py, r: 6.5, fill: "none", stroke: s.color, "stroke-width": 2 }));
    else if (n <= 12) for (const [px, py] of points) root.append(svg("circle", { cx: px, cy: py, r: 4, fill: s.color, stroke: css("--surface-1"), "stroke-width": 2 }));
    const last = points[points.length - 1];
    if (last && !s.points) labels.push({ y: last[1], text: s.short || s.name, strong: true });
  }
  if (spec.rightLabels) {
    labels.sort((a, b) => a.y - b.y);
    for (let i = 1; i < labels.length; i += 1) if (labels[i].y - labels[i - 1].y < 14) labels[i].y = labels[i - 1].y + 14;
    const over = labels.length ? labels[labels.length - 1].y - (H - bottom) : 0;
    const gap = spec.series.some((s) => s.points) ? 13 : 8;          // ring markers are wider than a line's end
    for (const label of labels) root.append(svg("text", { class: label.strong ? "name" : null, x: W - right + gap, y: label.y - Math.max(over, 0) + 4 }, label.text));
  }
  const cross = svg("line", { class: "axis", y1: top, y2: H - bottom, visibility: "hidden" });
  root.append(cross);
  const readout = (i) => [el("div", { class: "muted", text: spec.x[i] })].concat(spec.series.filter((s) => has(s.values[i])).map((s) => el("div", { class: "row" },
    el("span", { class: "key", style: "background:" + s.color }), el("strong", { text: num(s.values[i], digits) + " " + spec.unit }),
    el("span", { class: "muted", text: s.name + (s.band && has(s.band[i]) ? " (±" + num(s.band[i], digits) + ")" : "") }))),
  (spec.marks || []).filter((m) => has(m.value)).map((m) => el("div", { class: "row" }, el("strong", { text: num(m.value, digits) + " " + spec.unit }), el("span", { class: "muted", text: m.name }))));
  const step = n > 1 ? (W - left - right) / (n - 1) : W - left - right;
  spec.x.forEach((label, i) => {
    const hit = svg("rect", { class: "hit", x: x(i) - step / 2, y: top, width: step, height: H - top - bottom, tabindex: n <= 12 ? 0 : null, "aria-label": n <= 12 ? label : null });
    const on = () => { cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible"); };
    hit.addEventListener("pointermove", (event) => { on(); showTip(event.clientX, event.clientY, readout(i)); });
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    hit.addEventListener("focus", () => { on(); const box = hit.getBoundingClientRect(); showTip(box.left, box.top, readout(i)); });
    hit.addEventListener("blur", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    root.append(hit);
  });
  const keys = spec.series.map((s) => ({ name: s.name, color: s.color, kind: s.points ? "ring" : "line" }));
  if (spec.series.some((s) => s.band)) keys.push({ name: spec.bandName, color: spec.series.find((s) => s.band).color, kind: "band" });
  if ((spec.marks || []).some((m) => has(m.value))) keys.push({ name: spec.markName || spec.marks[0].name, color: css("--text-secondary"), kind: "line" });
  host.replaceChildren(legend(keys), root);
}

/* ------------------------ ordered positions along the line: a prediction with its band, a replay, the criteria */
function ranges(host, spec) {
  const W = 580, H = spec.sub ? 316 : 300, left = 58, right = 22, top = 14, bottom = spec.sub ? 60 : 44;
  const n = spec.x.length, values = [], digits = spec.digits || 0;
  spec.predicted.forEach((v, i) => { if (has(v)) values.push(v - (spec.band[i] || 0), v + (spec.band[i] || 0)); });
  (spec.replay || []).forEach((v) => { if (has(v)) values.push(v); });
  spec.marks.forEach((m) => m.values.forEach((v) => { if (has(v)) values.push(v); }));
  if (!values.length) { host.replaceChildren(el("p", { class: "muted", text: "No values to draw." })); return; }
  const marksY = ticks(Math.min(...values), Math.max(...values), 5), min = marksY[0], max = marksY[marksY.length - 1];
  const slot = (W - left - right) / n, x = (i) => left + slot * (i + 0.5), y = (v) => top + (max - v) / (max - min || 1) * (H - top - bottom);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": spec.label });
  for (const mark of marksY) {
    root.append(svg("line", { class: "grid", x1: left, x2: W - right, y1: y(mark), y2: y(mark) }));
    root.append(svg("text", { x: left - 8, y: y(mark) + 4, "text-anchor": "end" }, tickText(mark, marksY.step)));
  }
  root.append(svg("text", { x: 12, y: top + 2, transform: `rotate(-90 12 ${top + 2})`, "text-anchor": "end" }, spec.unit));
  const first = spec.series1 || css("--series-1"), second = css("--series-2"), ring = css("--surface-1"), off = spec.replay ? 12 : 0;
  spec.x.forEach((label, i) => {
    root.append(svg("text", { class: "name", x: x(i), y: H - bottom + 18, "text-anchor": "middle" }, label));
    if (spec.sub) root.append(svg("text", { x: x(i), y: H - bottom + 34, "text-anchor": "middle" }, spec.sub[i]));
    for (const mark of spec.marks) if (has(mark.values[i])) root.append(svg("line", { class: "criterion", x1: x(i) - slot * 0.36, x2: x(i) + slot * 0.36, y1: y(mark.values[i]), y2: y(mark.values[i]) }));
    const v = spec.predicted[i], b = spec.band[i] || 0;
    if (has(v)) {
      if (b) root.append(svg("rect", { x: x(i) - off - 7, y: y(v + b), width: 14, height: Math.max(y(v - b) - y(v + b), 1), rx: 4, fill: first, opacity: 0.2 }));
      root.append(svg("circle", { cx: x(i) - off, cy: y(v), r: 5, fill: first, stroke: ring, "stroke-width": 2 }));
    }
    const r = spec.replay ? spec.replay[i] : null;
    if (has(r)) { const cx = x(i) + off, cy = y(r); root.append(svg("path", { d: `M${cx},${cy - 6.5}L${cx + 6.5},${cy}L${cx},${cy + 6.5}L${cx - 6.5},${cy}Z`, fill: second, stroke: ring, "stroke-width": 2 })); }
    const readout = () => [el("div", { class: "muted", text: label + (spec.sub ? " · " + spec.sub[i] : "") }),
      has(v) ? el("div", { class: "row" }, el("span", { class: "key", style: "background:" + first }), el("strong", { text: num(v, digits) + " " + spec.unit }),
        el("span", { class: "muted", text: "predicted" + (b ? " (±" + num(b, digits) + ")" : "") })) : el("div", { class: "muted", text: "no prediction" }),
      has(r) ? el("div", { class: "row" }, el("span", { class: "key", style: "background:" + second }), el("strong", { text: num(r, digits) + " " + spec.unit }), el("span", { class: "muted", text: "replay" })) : null,
      spec.marks.filter((m) => has(m.values[i])).map((m) => el("div", { class: "row" }, el("strong", { text: num(m.values[i], digits) + " " + spec.unit }), el("span", { class: "muted", text: m.name }))),
      (spec.extra ? spec.extra(i) : []).map(([k, t]) => el("div", { class: "row" }, el("strong", { text: t }), el("span", { class: "muted", text: k })))].flat().filter(Boolean);
    const hit = svg("rect", { class: "hit", x: left + slot * i, y: top, width: slot, height: H - top - bottom, tabindex: 0, "aria-label": label });
    hover(hit, readout);
    root.append(hit);
  });
  const keys = [{ name: spec.predictedName, color: first, kind: "dot" }];
  if (spec.band.some((b) => b)) keys.push({ name: spec.bandName, color: first, kind: "band" });
  if (spec.replay) keys.push({ name: spec.replayName, color: second, kind: "diamond" });
  keys.push({ name: spec.markName, color: css("--text-secondary"), kind: "line" });
  host.replaceChildren(legend(keys), root);
}

/* ------------------------------------------------------------------------------------------ shared pieces */
const study = (id) => D.studies.find((s) => s.study_id === id);
const candidatesOf = (id) => D.candidates[id] || [];
const planName = (row) => row.plan_label + " (" + row.plan_id + ")";
const interval = (index) => (has(index) && has(D.intervals[index]) ? D.intervals[index] : "");
const dropText = (row) => (has(row.drop_headroom_kpa) ? `${signed(row.drop_headroom_kpa)} kPa on ${row.drop_segment_id}` : "");
const temperatureText = (row) => (has(row.temperature_headroom_c)
  ? `${signed(row.temperature_headroom_c, 1)} °C to the ${row.temperature_edge} edge on ${row.temperature_segment_id}` : "");
function evidenceText(row) {
  if (row.replay_status === "matched") return `${row.evidence_level}: replay ${row.replay_standing} the criteria` + (row.replay_agrees.startsWith("resolves") ? "" : ", " + row.replay_agrees) + ` (${row.replay_source_type})`;
  if (row.replay_status === "not requested") return row.evidence_level;
  return `${row.evidence_level}: replay ${row.replay_status}`;
}
function studyPicker(id, onChange, filter) {
  const select = document.getElementById(id);
  if (!select) return;
  D.studies.filter(filter || (() => true)).forEach((s) => select.append(el("option", { value: s.study_id, text: s.study_id + " — " + s.study_title })));
  select.addEventListener("change", () => onChange(select.value));
  onChange(select.value);
}
function meta() {
  fill("notice", el("strong", { text: "Synthetic and illustrative. " }), D.meta.notice + " No status on this page authorizes an operation. ", el("strong", { text: D.meta.internal }));
  fill("foot", `Lab ${D.meta.lab_version} · casebook ${D.meta.casebook_version} · estimator ${D.meta.estimator} ${D.meta.model_version_id} · assumptions ${D.meta.assumptions_version} · run ${D.meta.run_id} · seed ${D.meta.seed} · ${D.meta.code_version} · produced by a ${D.meta.environment} run. `
    + `A segment drop is ${D.meta.pressure_drop_orientation}, in ${D.meta.pressure_drop_unit}; no absolute or gauge pressure is modeled. Temperatures are at segment outlets, in °C. Currency is ${D.meta.currency}.`);
}

/* ------------------------------------------------------------------------------------------- planner view */
function planner() {
  const base = study(D.meta.base_study), winter = study(D.meta.winter_study);
  fill("answer", D.meta.answer);
  const effect = D.effects.find((e) => e.basis.startsWith("lowest cost"));
  const asked = D.studies.reduce((sum, s) => sum + s.queued_for_check, 0), screened = D.studies.reduce((sum, s) => sum + s.candidates, 0);
  const listed = D.studies.filter((s) => s.outcome === "shortlist").length;
  const tile = (label, value, note) => el("div", { class: "tile" }, el("p", { class: "label", text: label }), el("p", { class: "value", text: value }), el("p", { class: "note", text: note }));
  fill("tiles",
    tile("Summer study, lowest eligible cost", has(base.lowest_cost_cu) ? cu(base.lowest_cost_cu) : "none", (base.lowest_cost_plan_id || "no feasible shortlist") + " · one study day"),
    tile("Winter study, lowest eligible cost", has(winter.lowest_cost_cu) ? cu(winter.lowest_cost_cu) : "none", (winter.lowest_cost_plan_id || "no feasible shortlist") + " · one study day"),
    tile("Modeled difference, winter against summer", has(effect.total_change_cu) ? signed(effect.total_change_cu) + " CU" : "not shown",
      has(effect.total_change_cu) ? pct(effect.total_change_cu / effect.base_cu) + " of the summer study cost; a different plan in each season" : effect.suppressed_reason),
    tile("Candidates screened → replays asked for", num(screened) + " → " + num(asked), D.studies.length + " studies; scarce study time would go to the cases asked for, not to all of them"),
    tile("Studies with a shortlist", listed + " of " + D.studies.length, "the others end with no feasible shortlist, and say whether that is a definite failure or too little evidence"));
  const parts = [["Tariff alone", effect.price_effect_cu, "summer conditions, winter tariff"], ["Conditions alone", effect.consumption_effect_cu, "winter conditions, summer tariff"],
    ["Both together, beyond the two", effect.interaction_cu, "what belongs to neither alone"]];
  if (effect.shown) hbar(document.getElementById("effect-chart"), { label: "Change in lowest eligible cost from the summer study to the winter study, split into tariff, conditions and interaction", unit: "CU", signed: true,
    series: [{ key: "a", name: "Change in cost", color: css("--series-1") }], rows: parts.map(([label, value, sub]) => ({ label, sub, segments: [{ key: "a", value }] })) });
  else fill("effect-chart", el("p", { class: "muted", text: "Not shown: " + effect.suppressed_reason + "." }));
  fill("effect-table", table("The same numbers. Each row is the lowest-cost eligible plan of its study; the plan differs between seasons.",
    [{ title: "Step", get: (r) => r[0] }, { title: "Study", get: (r) => r[1] }, { title: "CU for the study day", num: true, get: (r) => r[2] }],
    [["Summer conditions, summer tariff", effect.base_study_id, num(effect.base_cu)], ["Tariff alone", effect.price_study_id, signed(effect.price_effect_cu)],
      ["Conditions alone", effect.consumption_study_id, signed(effect.consumption_effect_cu)], ["Both together, beyond the two", "", signed(effect.interaction_cu)],
      ["Winter conditions, winter tariff", effect.both_study_id, has(effect.total_change_cu) ? num(effect.base_cu + effect.total_change_cu) : ""]]));
  const same = D.effects.find((e) => e.basis === "same plan" && e.plan_id === base.reference_plan_id);
  fill("tariff-only", same && has(same.price_effect_cu)
    ? `The tariff-only counterfactual, on one plan: the reference plan ${same.plan_id} under the winter tariff and summer conditions costs ${signed(same.price_effect_cu)} CU more for the study day. Its kWh, its litres, its segment drops and its temperatures are the same numbers: only the price moved.`
    : "");
  const mix = [];
  for (const s of [base, winter]) for (const row of candidatesOf(s.study_id)) if (has(row.shortlist_role) && row.status === "eligible")
    mix.push({ label: (s === base ? "Summer: " : "Winter: ") + row.shortlist_role, sub: row.plan_id, row, segments: [{ key: "e", value: row.electricity_cu }, { key: "d", value: row.dra_cu }] });
  hbar(document.getElementById("mix-chart"), { label: "Electricity and DRA cost of the shortlisted plans in the summer and winter studies", unit: "CU",
    series: [{ key: "e", name: "Electricity", color: css("--series-1") }, { key: "d", name: "DRA", color: css("--series-2") }], rows: mix });
  fill("mix-table", table("The same numbers, with consumption. Every row comes from the interval ledger, counted once for each case and interval.",
    [{ title: "Study, role and plan", get: (r) => [r.label, el("br"), el("span", { class: "muted small", raw: r.row.plan_id })] },
      { title: "Electricity, kWh", num: true, get: (r) => num(r.row.electricity_kwh) }, { title: "Electricity, CU", num: true, get: (r) => num(r.row.electricity_cu) },
      { title: "DRA, L", num: true, get: (r) => num(r.row.dra_litres) }, { title: "DRA, CU", num: true, get: (r) => num(r.row.dra_cu) },
      { title: "Total, CU", num: true, get: (r) => num(r.row.total_variable_cost_cu) }], mix));
  studyPicker("study-select", showStudy);
  fill("ladder", [["Screened", num(D.ladder.screened), `candidates with a status from the named estimator and version: ${D.meta.estimator} ${D.meta.model_version_id}`],
    ["Reference-checked", num(D.ladder.reference_checked), "candidates compared with a matched replay from: " + (D.ladder.replay_sources.join(", ") || "none") + ". In this lab that is a seeded generator, not a solver"],
    ["Solver-checked", "not performed", "no approved physics solver has run any case in this lab"],
    ["Engineer-reviewed", "not performed", "no qualified engineer has reviewed any case in this lab"]]
    .map(([name, big, note], i) => el("div", { class: "rung" + (i > 1 ? " not" : "") }, el("p", { class: "muted small", text: name }), el("p", { class: "big", text: big }), el("p", { class: "small", text: note }))));
  const seconds = (value) => (has(value) ? (value >= 1 ? num(value, 1) + " s" : num(value * 1000, value < 0.01 ? 2 : 0) + " ms") : "");
  const plural = (unit, count) => (count === 1 ? unit : unit.endsWith("y") ? unit.slice(0, -1) + "ies" : unit + "s");
  fill("timing-panel", D.timing_stages.map((r) => el("div", { class: "rung" + (has(r.seconds) ? "" : " not") },
    el("p", { class: "muted small", text: r.stage }), el("p", { class: "big", text: has(r.seconds) ? seconds(r.seconds) : "not measured" }),
    el("p", { class: "small", text: `From: ${r.start_event}. To: ${r.stop_event}.` }),
    has(r.batch_size) ? el("p", { class: "small", text: `Batch: ${num(r.batch_size)} ${plural(r.batch_unit, r.batch_size)}; ${seconds(r.seconds_per_unit)} for each.` }) : null,
    el("p", { class: "small", text: `Timing basis: ${r.basis}.` }), el("p", { class: "small", text: `Human work observed: ${r.human_work_observed}. Status: ${r.status}.` }),
    el("p", { class: "small muted", text: r.note }))));
  fill("scope-table", table("The four jobs, and what this lab does with each.", [{ title: "Job", get: (r) => r.job }, { title: "Place", get: (r) => r.place }, { title: "In this lab", get: (r) => r.in_this_lab }], D.scope));
  fill("omitted", D.omitted.map((item) => el("li", { text: item })));
  fill("finance-line", el("span", { class: "who", text: "Finance line" }), "“" + D.meta.finance_line + "”");
  const months = {};
  for (const row of D.cost_plan) { const m = months[row.month_id] = months[row.month_id] || { id: row.month_id, season: row.season_id }; if (has(row.modeled_cost_cu)) m[row.plan_basis] = (m[row.plan_basis] || 0) + row.modeled_cost_cu; }
  fill("plan-table", table("Modeled variable cost by planning period: one study day carried into thirty. Not a forecast, not a budget, not savings.",
    [{ title: "Period", get: (r) => r.id }, { title: "Season assumed", get: (r) => r.season },
      { title: "Lowest cost eligible, CU", num: true, get: (r) => num(r["lowest cost eligible"]), blank: "none eligible" },
      { title: "Higher margin alternative, CU", num: true, get: (r) => num(r["higher margin alternative"]), blank: "none" },
      { title: "Reference plan, CU", num: true, get: (r) => num(r["reference plan"]), blank: "not eligible" }], Object.values(months)));
}
function showStudy(id) {
  const s = study(id), rows = candidatesOf(id);
  const words = [`${s.eligible} of ${s.candidates} candidates are eligible, ${s.flagged} are flagged for review and ${s.rejected} are rejected.`];
  if (s.outcome !== "shortlist") words.push(`Outcome: no feasible shortlist. ${s.outcome_detail.charAt(0).toUpperCase() + s.outcome_detail.slice(1)}. Nothing is ranked and no lowest-cost choice is named.`);
  else if (s.tied_for_lowest) words.push(`Lowest cost is a tie: ${s.lowest_cost_plan_id} and ${s.tied_plan_ids.split(";").join(", ")} are within ${pct(D.meta.tie_tolerance, 0)} of each other. They are listed in a fixed order, as a tie-break, not as a result.`);
  else words.push(`Lowest-cost eligible plan: ${s.lowest_cost_plan_id} at ${cu(s.lowest_cost_cu)}.`);
  if (s.outcome === "shortlist") words.push(has(s.higher_margin_plan_id)
    ? `Higher-margin alternative: ${s.higher_margin_plan_id} at ${cu(s.higher_margin_cost_cu)}. Against the lowest-cost choice it gains ${s.margin_gained}` + (has(s.margin_traded) ? ` and gives up ${s.margin_traded}.` : " and gives up no margin.")
    : "No eligible candidate offers clearly more margin.");
  if (has(s.delta_suppressed_reason)) words.push("No cost difference against the reference plan is shown: " + s.delta_suppressed_reason + ".");
  if (s.coverage !== "in coverage") words.push(`Coverage: ${s.coverage}. ${s.coverage_note}.`);
  fill("study-facts", facts([["Delivery promise held fixed", `${num(s.target_volume_m3)} m³ in ${num(D.meta.window_hours)} h (${num(s.target_volume_m3 / D.meta.window_hours)} m³/h), within ${pct(D.meta.delivery_tolerance)} of the volume`],
    ["Conditions", `${s.season_id}, ${s.load_band} load · ground ${num(s.ground_temp_c, 1)} °C · inlet ${num(s.inlet_temp_c, 1)} °C`], ["Tariff", s.tariff_label],
    ["Same-season commercial reference plan", s.reference_plan_id + " · " + s.reference_status],
    ["Estimator", `${s.estimator} ${s.model_version_id}`], ["Planned unavailability, a study input", has(s.outage_station_id) ? `${s.outage_units} unit at ${s.outage_station_id}` : ""]]));
  fill("study-words", words.map((w) => el("p", { text: w })));
  const pick = (role) => rows.find((r) => has(r.shortlist_role) && r.shortlist_role.includes(role));
  const cards = [["Reference plan", rows.find((r) => r.plan_id === s.reference_plan_id)], [s.tied_for_lowest ? "Lowest cost eligible (tied)" : "Lowest cost eligible", pick("lowest cost") || pick("tied for lowest")],
    ["Higher margin alternative", pick("higher margin")]];
  fill("scorecards", cards.map(([title, r]) => {
    if (!r) return el("div", { class: "tile" }, el("p", { class: "label", text: title }), el("p", { class: "value", text: "none" }),
      el("p", { class: "note", text: title.startsWith("Higher") ? "No eligible candidate offers clearly more margin in this study." : "Nothing is eligible in this study: no feasible shortlist." }));
    const ranked = r.status === "eligible";
    return el("div", { class: "tile" }, el("p", { class: "label", text: title }), el("p", { class: "value", text: ranked ? cu(r.total_variable_cost_cu) : "not ranked" }),
      el("p", { class: "note" }, chip(r.status), " · " + r.plan_id + (has(r.reason_text) ? " · " + r.reason_text : "")),
      el("div", { class: "facts pair" }, facts([
        ["Delivered against target", `${num(r.delivered_m3)} / ${num(r.target_m3)} m³` + (r.delivery_met ? "" : " · promise not met")],
        ["Time and throughput", (has(r.hours_to_target) ? num(r.hours_to_target, 1) + " h" : "target not reached") + ` of a ${num(r.window_hours)} h window · ${num(r.throughput_m3h)} m³/h`],
        ["Electricity", num(r.electricity_kwh) + " kWh · " + num(r.electricity_cu) + " CU"], ["DRA", num(r.dra_litres) + " L · " + num(r.dra_cu) + " CU"],
        [ranked ? "Total variable cost" : "Modeled cost by the ledger; not a baseline", cu(r.total_variable_cost_cu)], ["Unit cost", has(r.cu_per_m3) ? num(r.cu_per_m3, 4) + " CU/m³" : "not shown: delivery not met"],
        ["Against the reference plan", has(r.delta_vs_reference_cu) ? signed(r.delta_vs_reference_cu) + " CU" : "not shown"],
        ["Drop headroom: allowance minus drop", has(r.drop_headroom_kpa) ? dropText(r) + ", interval " + interval(r.drop_interval) : ""],
        ["Temperature headroom", has(r.temperature_headroom_c) ? temperatureText(r) + ", interval " + interval(r.temperature_interval) : ""],
        ["Margin gained, against the lowest-cost choice", r.margin_gained], ["Margin given up", r.margin_traded],
        ["Screened by", r.screened_by], ["Evidence class", evidenceText(r)], ["Solver check / engineer review", "not performed / not performed"]])));
  }));
  const columns = [{ title: "Role", get: (r) => r.shortlist_role }, { title: "Plan", get: planName }, { title: "Status", get: (r) => chip(r.status) },
    { title: "Rank", num: true, get: (r) => (r.rank ? r.rank + (r.tie_group ? " (tie)" : "") : "") }, { title: "Total variable cost", num: true, get: (r) => cu(r.total_variable_cost_cu) },
    { title: "Against reference", num: true, get: (r) => (has(r.delta_vs_reference_cu) ? signed(r.delta_vs_reference_cu) + " CU" : ""), blank: "not shown" },
    { title: "Drop headroom", get: dropText }, { title: "Temperature headroom", get: temperatureText }, { title: "Evidence", get: evidenceText }];
  fill("shortlist", table("Shortlist: eligible candidates in listing order, and the reference plan. The two headrooms are in different units and are never combined.", columns,
    rows.filter((r) => r.in_shortlist), "No candidate is eligible: no feasible shortlist."));
  fill("queue", table("Replays asked for, in order. This is where an approved solver run and an engineer's time would go; here the replay is the seeded stand-in generator.",
    [{ title: "#", num: true, get: (r) => r.check_order }, { title: "Plan", get: planName }, { title: "Status now", get: (r) => chip(r.status) }, { title: "The screen said", get: (r) => r.screened_status },
      { title: "Why it was asked for", get: (r) => r.check_reason }, { title: "Replay", get: (r) => (r.replay_status === "matched" ? "matched, " + r.replay_standing + " the criteria" : r.replay_status) },
      { title: "Result", get: (r) => r.replay_agrees }, { title: "Note", get: (r) => r.note }],
    rows.filter((r) => r.check_order).sort((a, b) => a.check_order - b.check_order), "Nothing was asked for."));
  fill("review", table("Needs review: flagged candidates, cheapest first. Nothing in this lab clears a flag: not a point prediction, and not a replay from the stand-in.",
    [{ title: "Plan", get: planName }, { title: "Status", get: (r) => chip(r.status) }, { title: "Why", get: (r) => r.reason_text }, { title: "Kind", get: (r) => r.status_kind },
      { title: "Ledger cost", num: true, get: (r) => cu(r.total_variable_cost_cu) }, { title: "Drop headroom", get: dropText }, { title: "Temperature headroom", get: temperatureText },
      { title: "Evidence", get: evidenceText }],
    rows.filter((r) => r.status === "flagged").sort((a, b) => a.total_variable_cost_cu - b.total_variable_cost_cu).slice(0, 12), "No candidate is flagged."));
  const gone = (D.excluded[id] || []).filter((r) => r.status === "rejected"), byReason = {};
  for (const r of gone) { const entry = byReason[r.reason_text] = byReason[r.reason_text] || { reason: r.reason_text, kind: r.status_kind, count: 0 }; entry.count += 1; }
  fill("rejected", table("Rejected candidates by deciding reason. The review packet lists each one.",
    [{ title: "Reason", get: (r) => r.reason }, { title: "Kind", get: (r) => r.kind }, { title: "Candidates", num: true, get: (r) => num(r.count) }],
    Object.values(byReason).sort((a, b) => b.count - a.count), "No candidate is rejected."));
  const packet = D.packets[id];
  const link = el("a", { class: "button", download: `review-packet-${id}.md`, href: URL.createObjectURL(new Blob([packet], { type: "text/markdown" })) }, "Save the review packet of this study");
  fill("packet", link, el("span", { class: "muted small", text: " A local file: shortlist, exclusions, assumptions, evidence and open questions. The run also wrote it under out/exports." }),
    el("details", null, el("summary", { text: "Read the packet here" }), el("pre", { class: "packet", tabindex: 0, raw: packet })));
}

/* --------------------------------------------------------------------------------------- engineering view */
function engineering() {
  const surrogate = D.models.find((m) => m.estimator === "surrogate"), baseline = D.models.find((m) => m.estimator === "baseline");
  fill("model-facts", facts([["Surrogate", surrogate.model_version_id + ": " + surrogate.description], ["Baseline", baseline.model_version_id + ": " + baseline.description],
    ["Casebook", surrogate.casebook_version], ["Feature schema", surrogate.feature_schema], ["Split", surrogate.split_hash], ["Seed", String(surrogate.seed)], ["Code", surrogate.code_version],
    ["Ridge penalty, chosen on tuning families", String(surrogate.penalty)], ["Training families / cases / slices", `${surrogate.training_families} / ${num(surrogate.training_cases)} / ${num(surrogate.training_slices)}`],
    ["Outputs for each slice", surrogate.outputs + ": the signed drop and the outlet temperature of each directed segment"], ["Residual", "prediction minus reference"]]));
  const splits = {};
  for (const row of D.splits) {
    const s = splits[row.split] = splits[row.split] || { split: row.split, families: 0, cases: 0, slices: 0, profile_rows: 0, cells: [] };
    s.families += row.families; s.cases += row.cases; s.slices += row.slices; s.profile_rows += row.profile_rows; s.cells.push(`${row.season_id}/${row.load_band} ${row.families}`);
  }
  fill("split-table", table("Whole families are assigned to partitions before anything is fitted. A family, with all its plans, intervals and replicates, is in one partition.",
    [{ title: "Partition", get: (r) => r.split }, { title: "Families", num: true, get: (r) => r.families }, { title: "Cases", num: true, get: (r) => num(r.cases) }, { title: "Slices", num: true, get: (r) => num(r.slices) },
      { title: "Profile rows", num: true, get: (r) => num(r.profile_rows) }, { title: "Families by season / load", get: (r) => r.cells.join(", ") }],
    ["train", "tune", "calibrate", "test", "challenge", "study"].map((name) => splits[name]).filter(Boolean)));
  const slices = [["test", "overall", "all", "Test: unseen families"], ["test", "season", "summer", "Test: summer"], ["test", "season", "winter", "Test: winter"], ["challenge", "overall", "all", "Challenge: unseen season and load"]];
  const metric = (estimator, split, type, slice, quantity) => D.metrics.find((m) => m.estimator === estimator && m.split === split && m.slice_type === type && m.slice === slice && m.quantity === quantity);
  const overall = [];
  for (const quantity of Object.keys(QUANTITY)) {
    const rows = [];
    for (const [split, type, slice, label] of slices) {
      const pair = ["surrogate", "baseline"].map((estimator) => metric(estimator, split, type, slice, quantity));
      if (pair[0] && pair[1]) { rows.push({ label, bars: pair.map((m) => ({ key: m.estimator, value: m.mae })) }); overall.push({ label, quantity, pair }); }
    }
    hbar(document.getElementById("error-" + quantity), { label: `Mean absolute error of ${QUANTITY[quantity]} on held-out simulation data, surrogate against baseline`, unit: UNIT[quantity], width: 560, digits: quantity === "temperature_c" ? 2 : 0,
      series: [{ key: "surrogate", name: "Surrogate", color: css("--series-1") }, { key: "baseline", name: "Baseline (training means)", color: css("--context") }], rows });
  }
  const worse = overall.filter((r) => r.pair[0].mae >= r.pair[1].mae);
  fill("error-verdict", worse.length
    ? "The surrogate does NOT beat the baseline on: " + worse.map((r) => `${r.label.toLowerCase()}, ${QUANTITY[r.quantity]}`).join("; ") + ". Treat its statuses there as no better than a lookup."
    : "The surrogate beats the baseline on every held-out slice shown, for both quantities. That is a statement about the stand-in's data, not about a solver or a pipeline.");
  const value = (m, key, quantity, sign) => (has(m[key]) ? (sign ? signed(m[key], FINE[quantity]) : num(m[key], FINE[quantity])) + " " + UNIT[quantity] : "");
  fill("error-table", table("The numbers of the two charts. RMSE, P95, max, bias, R² and coverage are the surrogate's; bias is the mean of prediction minus reference. Coverage is the share of held-out values inside the empirical error band, calibrated for " + pct(D.meta.band_quantile, 0) + ".",
    [{ title: "Held-out data", get: (r) => r.label }, { title: "Quantity", get: (r) => QUANTITY[r.quantity] }, { title: "Surrogate MAE", num: true, get: (r) => value(r.pair[0], "mae", r.quantity) },
      { title: "Baseline MAE", num: true, get: (r) => value(r.pair[1], "mae", r.quantity) }, { title: "RMSE", num: true, get: (r) => value(r.pair[0], "rmse", r.quantity) },
      { title: "P95", num: true, get: (r) => value(r.pair[0], "p95_abs_error", r.quantity) }, { title: "Max", num: true, get: (r) => value(r.pair[0], "max_abs_error", r.quantity) },
      { title: "Bias", num: true, get: (r) => value(r.pair[0], "bias", r.quantity, true) }, { title: "R²", num: true, get: (r) => num(r.pair[0].r2, 4), blank: "not defined" },
      { title: "Coverage", num: true, get: (r) => pct(r.pair[0].band_coverage_observed) }, { title: "Families", num: true, get: (r) => r.pair[0].families },
      { title: "Cases", num: true, get: (r) => num(r.pair[0].cases) }, { title: "Rows", num: true, get: (r) => num(r.pair[0].profile_rows) }], overall));
  const cells = D.metrics.filter((m) => m.estimator === "surrogate" && m.slice_type === "season_and_load");
  const weakest = Object.keys(QUANTITY).flatMap((quantity) => cells.filter((m) => m.quantity === quantity).sort((x, y) => y.mae - x.mae).slice(0, 3));
  fill("weakest-table", table("Where agreement is weakest: for each quantity, the three season and load cells with the largest surrogate error. A cell with few families says little; a cell below its nominal coverage is one where the screen is less cautious than the band suggests.",
    [{ title: "Quantity", get: (r) => QUANTITY[r.quantity] }, { title: "Season / load", get: (r) => r.slice }, { title: "Partition", get: (r) => r.split }, { title: "Families", num: true, get: (r) => r.families },
      { title: "Cases", num: true, get: (r) => num(r.cases) }, { title: "MAE", num: true, get: (r) => value(r, "mae", r.quantity) }, { title: "P95", num: true, get: (r) => value(r, "p95_abs_error", r.quantity) },
      { title: "Bias", num: true, get: (r) => value(r, "bias", r.quantity, true) }, { title: "Coverage", num: true, get: (r) => pct(r.band_coverage_observed) }, { title: "nominal", num: true, get: (r) => pct(r.band_coverage_nominal, 0) }], weakest));
  fill("metric-table", table("Held-out error by partition and slice, both estimators. Weighting: " + (D.metrics[0] ? D.metrics[0].weighting : "") + ". Cases of one family are not independent; the family count is the independent one.",
    [{ title: "Estimator", get: (r) => r.estimator }, { title: "Partition", get: (r) => r.split }, { title: "Slice", get: (r) => (r.slice_type === "overall" ? "overall" : r.slice) }, { title: "Quantity", get: (r) => QUANTITY[r.quantity] },
      { title: "Families", num: true, get: (r) => r.families }, { title: "Cases", num: true, get: (r) => num(r.cases) }, { title: "Profile rows", num: true, get: (r) => num(r.profile_rows) },
      { title: "MAE", num: true, get: (r) => value(r, "mae", r.quantity) }, { title: "RMSE", num: true, get: (r) => value(r, "rmse", r.quantity) },
      { title: "P95 abs.", num: true, get: (r) => value(r, "p95_abs_error", r.quantity) }, { title: "Max abs.", num: true, get: (r) => value(r, "max_abs_error", r.quantity) },
      { title: "Bias", num: true, get: (r) => value(r, "bias", r.quantity, true) }, { title: "R²", num: true, get: (r) => num(r.r2, 4), blank: "not defined" },
      { title: "Band coverage, observed", num: true, get: (r) => pct(r.band_coverage_observed) }, { title: "nominal", num: true, get: (r) => pct(r.band_coverage_nominal, 0) }], D.metrics));
  fill("band-table", table("Half-width of the surrogate's empirical error band: the quantile of absolute residuals on the calibration families.",
    [{ title: "Season", get: (r) => r.season_id }, { title: "Segment", get: (r) => r.segment_id }, { title: "Quantity", get: (r) => QUANTITY[r.quantity] },
      { title: "Half-width", num: true, get: (r) => "±" + num(r.halfwidth, r.quantity === "temperature_c" ? 2 : 0) + " " + UNIT[r.quantity] }, { title: "Slices behind it", num: true, get: (r) => num(r.calibration_slices) }],
    D.bands.filter((b) => b.estimator === "surrogate")));
  fill("criteria-table", table("The illustrative study criteria, set independently of the ranges the model was trained on. They are not operating limits.",
    [{ title: "Segment", get: (r) => r.id }, { title: "Direction", get: (r) => r.name }, { title: "Temperature study band, °C", num: true, get: (r) => num(r.low, 1) + " to " + num(r.high, 1) },
      { title: "Segment-drop study allowance, kPa", num: true, get: (r) => num(r.allowance) }],
    D.segments.map((id, s) => ({ id, name: D.segment_names[id], low: D.criteria.temperature_lower[s], high: D.criteria.temperature_upper[s], allowance: D.criteria.drop_allowance[s] }))));
  fill("engineering-line", el("span", { class: "who", text: "Engineering line" }), "“" + D.meta.engineering_line + "”");
  studyPicker("case-study", (id) => {
    const select = document.getElementById("case-plan");
    select.replaceChildren(...candidatesOf(id).filter((r) => r.check_order).sort((a, b) => a.check_order - b.check_order)
      .map((r) => el("option", { value: r.plan_id, text: `#${r.check_order} ${r.plan_id} — ${r.status}` })));
    select.onchange = () => showCase(id, select.value);
    showCase(id, select.value);
  });
  const agreementTable = (scope, caption) => table(caption, [{ title: "Measure", get: (r) => r.metric }, { title: "Value", num: true, get: (r) => (has(r.value) ? (r.value % 1 ? num(r.value, 3) : num(r.value)) : ""), blank: "none" },
    { title: "How to read it", get: (r) => r.detail }], D.agreement.filter((a) => a.scope === scope));
  const supplied = "model predictions (supplied file)";
  fill("agreement", agreementTable("test", "Test partition: families the model has never seen."), agreementTable("challenge", "Challenge partition: a season and load that no training family has. Nothing here can be cleared."),
    agreementTable("study replays", "Replays of the cases the shortlists asked for."),
    D.agreement.some((a) => a.scope === supplied) ? agreementTable(supplied, "Predictions from a supplied single-line model: compared only where cases and quantities match.") : null);
  fill("coverage-table", table("What the training families cover. A study outside a range, or in a season and load never trained on, is flagged whatever the prediction says.",
    [{ title: "Kind", get: (r) => r.kind }, { title: "Input, or season / load", get: (r) => r.name }, { title: "Low", num: true, get: (r) => num(r.low, 2) }, { title: "High", num: true, get: (r) => num(r.high, 2) },
      { title: "Unit", get: (r) => r.unit }, { title: "Training families", num: true, get: (r) => r.training_families }], D.coverage));
  fill("adapter-table", table("Two separate read-only file contracts. Neither is connected to anything; the lab ships invented fixtures only.",
    [{ title: "File contract", get: (r) => r.contract }, { title: "What it would hold", get: (r) => r.what_it_would_hold }, { title: "Status", get: (r) => r.status }, { title: "Rows read", num: true, get: (r) => num(r.rows_read) },
      { title: "Rows rejected", num: true, get: (r) => num(r.rows_rejected) }, { title: "Detail", get: (r) => r.detail }], D.adapters));
  fill("unknown-table", table("For each possible import, five separate unknowns. A file contract grants none of them.",
    [{ title: "Import", get: (r) => r.adapter }, { title: "Unknown", get: (r) => r.question }, { title: "Status", get: (r) => r.status }, { title: "Note", get: (r) => r.note }], D.unknowns));
  fill("quality-table", table("Checks the run makes on its own outputs.", [{ title: "Check", get: (r) => r.check_id }, { title: "Area", get: (r) => r.area }, { title: "Result", get: (r) => (r.passed ? "passed" : "FAILED") },
    { title: "Observed", get: (r) => r.observed }, { title: "Required", get: (r) => r.expected }], D.quality));
  fill("timing-table", table(`Wall time of each step, measured in the ${D.meta.environment} run that produced this page: computation only, different on every run and every machine.`,
    [{ title: "Step", get: (r) => r.step }, { title: "Stage", get: (r) => r.stage }, { title: "Seconds", num: true, get: (r) => num(r.seconds, 3) }, { title: "Rows", num: true, get: (r) => num(r.rows) }], D.timing));
  thermal();
}
function showCase(studyId, planId) {
  const row = candidatesOf(studyId).find((r) => r.plan_id === planId), profile = D.profiles[studyId + "|" + planId];
  if (!row || !profile) {
    fill("case-facts", el("p", { class: "muted", text: "No replay was asked for in this study." }));
    for (const id of ["case-drop-line", "case-temperature-line", "case-drop-time", "case-temperature-time", "case-drop-table", "case-temperature-table"]) fill(id, null);
    return;
  }
  const at = { dp_kpa: has(row.drop_interval) ? row.drop_interval : 0, temperature_c: has(row.temperature_interval) ? row.temperature_interval : 0 };
  const seg = { dp_kpa: Math.max(0, D.segments.indexOf(row.drop_segment_id)), temperature_c: Math.max(0, D.segments.indexOf(row.temperature_segment_id)) };
  const edge = row.temperature_edge === "upper" ? "upper" : "lower";
  fill("case-facts", facts([["Plan", planName(row)], ["Status", row.status + (has(row.reason_text) ? ": " + row.reason_text : "")], ["The screen said, before any replay", row.screened_status],
    ["Coverage", row.coverage], ["Screened by", row.screened_by],
    ["Drop headroom: smallest allowance minus signed drop", has(row.drop_headroom_kpa) ? `${dropText(row)}, interval ${interval(row.drop_interval)} · prediction with its band is ${row.drop_standing}` : ""],
    ["Least temperature headroom", has(row.temperature_headroom_c) ? `${temperatureText(row)}, interval ${interval(row.temperature_interval)} · prediction with its band is ${row.temperature_standing}` : ""],
    ["Evidence class", evidenceText(row)], ["Replay result", row.replay_status === "matched" ? row.replay_agrees : ""],
    ["Replay drop headroom", has(row.replay_drop_headroom_kpa) ? signed(row.replay_drop_headroom_kpa) + " kPa" : ""],
    ["Replay temperature headroom", has(row.replay_temperature_headroom_c) ? signed(row.replay_temperature_headroom_c, 1) + " °C" : ""],
    ["Largest drop difference, prediction to replay", has(row.max_abs_dp_diff_kpa) ? num(row.max_abs_dp_diff_kpa) + " kPa" : ""],
    ["Largest temperature difference, prediction to replay", has(row.max_abs_temperature_diff_c) ? num(row.max_abs_temperature_diff_c, 2) + " °C" : ""],
    ["Replayed values inside the prediction's error band", pct(row.replay_share_within_band)], ["Solver check / engineer review", "not performed / not performed"], ["Note", row.note]]));
  const replayName = profile.replay ? "Replay (" + profile.replay_source + ")" : null, bandName = "Error band (" + pct(D.meta.band_quantile, 0) + " of calibration residuals)";
  const names = D.segments.map((id) => D.segment_names[id]), ends = D.segments.map((id) => D.segment_ends[id].join(" → "));
  const slice = (quantity, t) => ({ predicted: profile.predicted[quantity][t], replay: profile.replay ? profile.replay[quantity][t] : null });
  const drop = slice("dp_kpa", at.dp_kpa), temp = slice("temperature_c", at.temperature_c);
  ranges(document.getElementById("case-drop-line"), { label: `Signed drop on each directed segment in interval ${interval(at.dp_kpa)}: prediction with its error band${profile.replay ? ", the replay" : ""} and the segment-drop study allowance`,
    x: D.segments, sub: ends, unit: "kPa", digits: 0, predicted: drop.predicted, band: profile.band.dp_kpa, replay: drop.replay, predictedName: "Predicted (surrogate)", bandName, replayName,
    markName: "Segment-drop study allowance (illustrative)", marks: [{ name: "study allowance", values: D.criteria.drop_allowance }],
    extra: (i) => (has(drop.predicted[i]) ? [["allowance minus predicted drop", signed(D.criteria.drop_allowance[i] - drop.predicted[i]) + " kPa"]] : []) });
  ranges(document.getElementById("case-temperature-line"), { label: `Temperature at each segment outlet in interval ${interval(at.temperature_c)}: prediction with its error band${profile.replay ? ", the replay" : ""} and the two edges of the temperature study band`,
    x: D.segments, sub: ends, unit: "°C", digits: 1, predicted: temp.predicted, band: profile.band.temperature_c, replay: temp.replay, predictedName: "Predicted (surrogate)", bandName, replayName,
    markName: "Edges of the temperature study band (illustrative)", marks: [{ name: "lower edge", values: D.criteria.temperature_lower }, { name: "upper edge", values: D.criteria.temperature_upper }],
    extra: (i) => (has(temp.predicted[i]) ? [["headroom to the nearer edge", signed(Math.min(temp.predicted[i] - D.criteria.temperature_lower[i], D.criteria.temperature_upper[i] - temp.predicted[i]), 1) + " °C"]] : []) });
  const overTime = (quantity, s) => {
    const series = [{ name: "Predicted (surrogate)", short: "Predicted", color: css("--series-1"), values: profile.predicted[quantity].map((r) => r[s]), band: D.intervals.map(() => profile.band[quantity][s]) }];
    if (profile.replay) series.push({ name: replayName, short: "Replay", color: css("--series-2"), values: profile.replay[quantity].map((r) => r[s]) });
    return series;
  };
  lines(document.getElementById("case-drop-time"), { label: `Signed drop on ${D.segments[seg.dp_kpa]} over the delivery window, with the study allowance`, x: D.intervals, unit: "kPa", digits: 0, series: overTime("dp_kpa", seg.dp_kpa),
    maxLabels: 8, rightLabels: true, xTitle: "Start of interval, hh:mm into the window", bandName: "Error band", markName: "Study allowance (illustrative)",
    marks: [{ name: "segment-drop study allowance", short: "Allowance", value: D.criteria.drop_allowance[seg.dp_kpa] }] });
  lines(document.getElementById("case-temperature-time"), { label: `Temperature at the outlet of ${D.segments[seg.temperature_c]} over the delivery window, with the ${edge} edge of the study band`, x: D.intervals, unit: "°C", digits: 1,
    series: overTime("temperature_c", seg.temperature_c), maxLabels: 8, rightLabels: true, xTitle: "Start of interval, hh:mm into the window", bandName: "Error band", markName: `The ${edge} edge of the study band (illustrative)`,
    marks: [{ name: `${edge} edge of the temperature study band`, short: edge === "lower" ? "Lower edge" : "Upper edge", value: D.criteria["temperature_" + edge][seg.temperature_c] }] });
  fill("case-drop-title", `Signed drop over the window, on ${D.segments[seg.dp_kpa]}`);
  fill("case-temperature-title", `Outlet temperature over the window, on ${D.segments[seg.temperature_c]}`);
  fill("case-drop-line-title", `Signed drop along the line, interval ${interval(at.dp_kpa)}`);
  fill("case-temperature-line-title", `Outlet temperature along the line, interval ${interval(at.temperature_c)}`);
  const band = (b, digits) => (has(b) ? "±" + num(b, digits) : "");
  fill("case-drop-table", table(`Signed drop on each directed segment in interval ${interval(at.dp_kpa)}, the interval of the smallest drop headroom. kPa differential, upstream minus downstream.`,
    [{ title: "Segment", get: (r) => r.id }, { title: "Direction", get: (r) => r.name }, { title: "Predicted", num: true, get: (r) => num(r.predicted), blank: "none" }, { title: "Error band", num: true, get: (r) => band(r.band, 0) },
      { title: "Replay", num: true, get: (r) => num(r.replay), blank: "none" }, { title: "Study allowance", num: true, get: (r) => num(r.allowance) },
      { title: "Allowance minus predicted", num: true, get: (r) => (has(r.predicted) ? signed(r.allowance - r.predicted) : "") }, { title: "Allowance minus replay", num: true, get: (r) => (has(r.replay) ? signed(r.allowance - r.replay) : "") }],
    D.segments.map((id, s) => ({ id, name: names[s], predicted: drop.predicted[s], band: profile.band.dp_kpa[s], replay: drop.replay ? drop.replay[s] : null, allowance: D.criteria.drop_allowance[s] }))));
  const room = (v, s) => (has(v) ? signed(Math.min(v - D.criteria.temperature_lower[s], D.criteria.temperature_upper[s] - v), 1) : "");
  fill("case-temperature-table", table(`Temperature at each segment outlet in interval ${interval(at.temperature_c)}, the interval of the least temperature headroom. °C.`,
    [{ title: "Segment", get: (r) => r.id }, { title: "Outlet of", get: (r) => r.name }, { title: "Predicted", num: true, get: (r) => num(r.predicted, 1), blank: "none" }, { title: "Error band", num: true, get: (r) => band(r.band, 2) },
      { title: "Replay", num: true, get: (r) => num(r.replay, 1), blank: "none" }, { title: "Study band", num: true, get: (r) => num(r.low, 1) + " to " + num(r.high, 1) },
      { title: "Predicted headroom, nearer edge", num: true, get: (r) => room(r.predicted, r.s) }, { title: "Replay headroom, nearer edge", num: true, get: (r) => room(r.replay, r.s) }],
    D.segments.map((id, s) => ({ id, s, name: names[s], predicted: temp.predicted[s], band: profile.band.temperature_c[s], replay: temp.replay ? temp.replay[s] : null, low: D.criteria.temperature_lower[s], high: D.criteria.temperature_upper[s] }))));
}

/* --------------------------------------------------------- the optional thermal illustration, when it was run */
function thermal() {
  const host = document.getElementById("thermal");
  if (!host) return;
  if (!D.thermal) { host.hidden = true; return; }
  host.hidden = false;
  const T = D.thermal, a = T.adjustment, replay = T.comparison.filter((r) => r.role === "replay");
  const pooled = (key) => (replay.length ? Math.sqrt(replay.reduce((sum, r) => sum + r[key] * r[key], 0) / replay.length) : null);
  fill("thermal-label", el("strong", { text: T.label }), ". " + T.note);
  fill("thermal-facts", facts([["Label on every row", T.label], ["Adjusted parameter", a.parameter], ["Fitted value", num(a.fitted_value, 2) + ` (searched ${num(a.search_low, 1)} to ${num(a.search_high, 1)} in ${a.steps} steps)`],
    ["Calibration-only families / rows", `${a.calibration_families} / ${num(a.calibration_rows)}`], ["RMSE on the calibration families, before → after", `${num(a.rmse_before_c, 2)} → ${num(a.rmse_after_c, 2)} °C`],
    ["RMSE on the other, replay families, before → after", has(pooled("rmse_before_c")) ? `${num(pooled("rmse_before_c"), 2)} → ${num(pooled("rmse_after_c"), 2)} °C` : ""],
    ["What it changes elsewhere in the lab", "nothing: kept out of training, evaluation, ranking and evidence"]]));
  const family = document.getElementById("thermal-family");
  family.replaceChildren(...T.families.slice().sort((x, y) => (x.role === y.role ? 0 : x.role === "replay" ? -1 : 1))
    .map((f) => el("option", { value: f.observation_family_id, text: `${f.observation_family_id} — ${f.role}, ${f.season_id}` })));
  const draw = () => {
    const series = T.series[family.value], column = (grid, s) => grid.map((r) => r[s]).filter(has);
    const mean = (values) => (values.length ? values.reduce((sum, v) => sum + v, 0) / values.length : null);
    const rows = D.segments.map((id, s) => ({ id, ends: D.segment_ends[id].join(" → "), observed: column(series.observed, s), before: mean(column(series.before, s)), after: mean(column(series.after, s)) }));
    lines(document.getElementById("thermal-chart"), { label: `Outlet temperature along the line for ${family.value}, mean over the window: invented observations, and the stand-in before and after the adjustment. ${T.label}`,
      x: D.segments, unit: "°C", digits: 2, rightLabels: true, xTitle: "Segment outlet, in the direction of flow",
      series: [{ name: "Stand-in before the adjustment", short: "Before", color: css("--series-2"), values: rows.map((r) => r.before) },
        { name: "Stand-in after the adjustment", short: "After", color: css("--series-1"), values: rows.map((r) => r.after) },
        { name: "Invented offline observation — not field data (mean over the window)", color: css("--text-primary"), points: true, values: rows.map((r) => mean(r.observed)) }] });
    fill("thermal-chart-table", table(`The numbers of the chart for ${family.value}, in °C: means over the ${D.intervals.length} intervals of the window, and the lowest and highest invented observation. ${T.label}.`,
      [{ title: "Outlet", get: (r) => r.id }, { title: "Observed", num: true, get: (r) => num(mean(r.observed), 2) },
        { title: "Range", num: true, get: (r) => (r.observed.length ? num(Math.min(...r.observed), 1) + " to " + num(Math.max(...r.observed), 1) : "") },
        { title: "Before", num: true, get: (r) => num(r.before, 2) }, { title: "After", num: true, get: (r) => num(r.after, 2) }], rows));
  };
  family.onchange = draw; draw();
  fill("thermal-table", table(`Modeled minus invented observation, for each invented family, before and after the adjustment. ${T.label}.`,
    [{ title: "Family", get: (r) => r.observation_family_id }, { title: "Role", get: (r) => r.role }, { title: "Season", get: (r) => r.season_id }, { title: "Observations", num: true, get: (r) => num(r.observations) },
      { title: "Bias before, °C", num: true, get: (r) => signed(r.bias_before_c, 2) }, { title: "RMSE before, °C", num: true, get: (r) => num(r.rmse_before_c, 2) },
      { title: "Bias after, °C", num: true, get: (r) => signed(r.bias_after_c, 2) }, { title: "RMSE after, °C", num: true, get: (r) => num(r.rmse_after_c, 2) }, { title: "Label", get: (r) => r.label }], T.comparison));
}

/* Each page says which of the views it is. The line view's own drawing code follows this file on its page. */
function start() {
  meta();
  const page = document.body.dataset.page;
  if (page === "planner") planner(); else if (page === "engineering") engineering(); else lineView();
}
