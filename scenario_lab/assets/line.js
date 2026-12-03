/* ------------------------------------------------------------------------------------------------ line view
   The third page: the invented line as a schematic in three dimensions, one plan under two studies.
   It is drawn on SVG by a small projection of its own: no library, no network, no map, no clock.
   What is drawn is decided in lineview.py (classes, units, what carries no class); this file only draws it.
   The two quantities are shown one at a time and never share a scale. Names and labels are data: they go into
   the page as text, never as markup. */
function lineView() {
  const nS = D.segments.length, nT = D.intervals.length;
  const rowAt = (rows, t) => (rows.length === 1 ? rows[0] : rows[t]);
  const codeAt = (text, k) => (text.length === 1 ? text : text[k]);
  const known = new Map();
  function caseOf(studyId, planId) {
    const key = studyId + "|" + planId;
    if (!known.has(key)) {
      const row = (D.cases.rows[studyId] || {})[planId];
      known.set(key, row ? Object.fromEntries(D.cases.columns.map((name, i) => [name, row[i]])) : null);
    }
    return known.get(key);
  }
  const planOf = (id) => D.plans.find((p) => p.plan_id === id);
  const modeOf = (quantity) => D.modes.find((m) => m.quantity === quantity);
  /* A class is drawn with a colour, a mark and a word. The colour never carries it alone. */
  const CLASS = [{ css: "inside", mark: "✓", color: "--good", ink: "#ffffff" }, { css: "reaches", mark: "!", color: "--warning", ink: "#0b0b0b" },
    { css: "beyond", mark: "✕", color: "--critical", ink: "#ffffff" }, { css: "none", mark: "–", color: "--context", ink: "#ffffff" }];
  const classChip = (code, text) => el("span", { class: "status " + CLASS[code].css },
    el("span", { class: "mark", "aria-hidden": "true", text: CLASS[code].mark }), text || D.classes[code].name);

  const state = { a: D.defaults.study_a, b: D.defaults.study_b, plan: D.defaults.plan_id, quantity: D.defaults.quantity, t: 0,
    yaw: -0.24, pitch: 0.42, zoom: 1, panX: 0, panY: 0 };
  const HOME = { yaw: state.yaw, pitch: state.pitch };

  /* One point: a segment in an interval, for one quantity. The class and the nearer edge come from the payload;
     the headroom is the criterion minus the value shown, so the three numbers of a row add up on the page. */
  function point(c, quantity, t, s) {
    const p = D.profiles[c.profile], value = rowAt(p[quantity], t)[s], k = t * nS + s;
    const out = { value, band: p.band[quantity][s], code: Number(codeAt(p.classes[quantity], k)), margin: null, edge: null };
    if (!has(value)) return out;
    if (quantity === "dp_kpa") out.margin = D.criteria.drop_allowance[s] - value;
    else {
      out.edge = codeAt(p.edge, k) === "l" ? "lower" : "upper";
      out.margin = out.edge === "lower" ? value - D.criteria.temperature_lower[s] : D.criteria.temperature_upper[s] - value;
    }
    return out;
  }
  const headroomText = (pt, quantity, short) => (has(pt.margin) ? signed(pt.margin, DIGITS[quantity]) + (short ? "" : " " + UNIT[quantity]) : "no value");

  /* --------------------------------------------------------------------------------------------- geometry
     Stations are placed by their order along the line: one step for each, and nothing else. No length, no
     height and no bearing is read from anywhere, because none is modeled. */
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const n = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / n, a[1] / n, a[2] / n]; };
  const LIGHT = norm([-0.45, 0.8, 0.4]), HALF_TURN = Math.acos(-1);
  const STEP = 10, PIPE_Y = 1.0, PIPE_R = 0.42, HALF = 1.7, ACROSS = 2.3, PAD = 0.22;
  function face(points, inside, paint, hit, layer) {
    let n = norm(cross(sub(points[1], points[0]), sub(points[2], points[0])));
    const c = points.reduce((sum, q) => [sum[0] + q[0], sum[1] + q[1], sum[2] + q[2]], [0, 0, 0]).map((v) => v / points.length);
    if (dot(n, sub(c, inside)) < 0) { points = points.slice().reverse(); n = n.map((v) => -v); }
    return { p: points, n, c, paint, hit: hit || null, layer, k: Math.min(1, 0.66 + 0.34 * Math.max(0, dot(n, LIGHT)) / LIGHT[1]) };
  }
  function box(out, x0, y0, z0, x1, y1, z1, paint, hit, layer) {
    const mid = [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2];
    for (const q of [[[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]], [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]],
      [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]], [[x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0]],
      [[x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0]]]) out.push(face(q, mid, paint, hit, layer));
  }
  /* A prism from a to b: a pipe when it lies, a motor or a tank when it stands. */
  function prism(out, a, b, r, sides, paint, hit, pieces, capA, capB) {
    const d = norm(sub(b, a)), u = norm(cross(d, Math.abs(d[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0])), w = cross(d, u);
    const ring = (f) => Array.from({ length: sides }, (_, i) => {
      const angle = 2 * HALF_TURN * (i + 0.5) / sides, cs = Math.cos(angle) * r, sn = Math.sin(angle) * r;
      return [a[0] + (b[0] - a[0]) * f + u[0] * cs + w[0] * sn, a[1] + (b[1] - a[1]) * f + u[1] * cs + w[1] * sn, a[2] + (b[2] - a[2]) * f + u[2] * cs + w[2] * sn];
    });
    const rings = Array.from({ length: pieces + 1 }, (_, i) => ring(i / pieces));
    for (let i = 0; i < pieces; i += 1) {
      const mid = [0, 1, 2].map((axis) => a[axis] + (b[axis] - a[axis]) * (i + 0.5) / pieces);
      for (let j = 0; j < sides; j += 1) out.push(face([rings[i][j], rings[i][(j + 1) % sides], rings[i + 1][(j + 1) % sides], rings[i + 1][j]], mid, paint, hit, 2));
    }
    const centre = [0, 1, 2].map((axis) => (a[axis] + b[axis]) / 2);
    if (capA) out.push(face(rings[0], centre, paint, hit, 2));
    if (capB) out.push(face(rings[pieces], centre, paint, hit, 2));
  }
  function build() {
    const faces = [], decals = [], gridLines = [], stations = D.scene.stations;
    const at = (i) => i * STEP;
    const spread = (count, k) => (k - (count - 1) / 2) * ACROSS;
    const node = stations.map((st, i) => {
      const x = at(i), pump = st.station_type === "pump_station", half = pump ? Math.max(st.units.length - 1, 0) / 2 * ACROSS : 0;
      return { x, pump, half, inX: pump ? x - HALF : x - 1.0, outX: pump ? x + HALF : x };
    });
    stations.forEach((st, i) => {
      const { x, pump, half } = node[i];
      if (pump) {
        box(faces, x - 2.6, 0, -half - 1.3, x + 2.6, PAD, half + 1.3, "pad", "st:" + i, 1);
        for (const hx of [x - HALF, x + HALF]) prism(faces, [hx, PIPE_Y, -half - 0.4], [hx, PIPE_Y, half + 0.4], 0.46, 8, "steel", "st:" + i, Math.max(2, st.units.length), true, true);
        st.units.forEach((_, k) => {
          const z = spread(st.units.length, k), key = "unit:" + i + ":" + k;
          prism(faces, [x - HALF, PIPE_Y, z], [x - 0.5, PIPE_Y, z], 0.27, 6, "steel", "st:" + i, 1, false, false);
          prism(faces, [x + 0.5, PIPE_Y, z], [x + HALF, PIPE_Y, z], 0.27, 6, "steel", "st:" + i, 1, false, false);
          box(faces, x - 0.7, PAD, z - 0.72, x + 0.7, PAD + 0.2, z + 0.72, "base", key, 2);
          prism(faces, [x - 0.5, PIPE_Y, z], [x + 0.5, PIPE_Y, z], 0.62, 8, key, key, 1, true, true);
          prism(faces, [x, PIPE_Y + 0.5, z], [x, PIPE_Y + 1.95, z], 0.45, 8, key, key, 1, false, true);
        });
      } else {
        box(faces, x - 1.6, 0, -3.0, x + 4.0, PAD, 3.0, "pad", "st:" + i, 1);
        prism(faces, [x + 1.3, PAD, 0], [x + 1.3, 2.5, 0], 2.3, 20, "tank", "st:" + i, 1, false, true);
      }
    });
    const first = node[0];
    prism(faces, [first.inX - 2.4, PIPE_Y, 0], [first.inX - 0.3, PIPE_Y, 0], PIPE_R, 8, "steel", null, 2, true, false);
    const pipes = D.scene.segments.map((seg, j) => {
      const from = node[stations.findIndex((st) => st.station_id === seg.from_station_id)], to = node[stations.findIndex((st) => st.station_id === seg.to_station_id)];
      const x0 = from.outX + 0.3, x1 = to.inX - (to.pump ? 0.3 : 0);
      prism(faces, [x0, PIPE_Y, 0], [x1, PIPE_Y, 0], PIPE_R, 8, "seg:" + j, "seg:" + j, 6, false, false);
      for (const f of [0.25, 0.5, 0.75]) { const sx = x0 + (x1 - x0) * f; box(faces, sx - 0.16, 0, -0.3, sx + 0.16, PIPE_Y - PIPE_R + 0.03, 0.3, "base", "seg:" + j, 2); }
      decals.push({ p: [[x0, 0.01, -0.5], [x1, 0.01, -0.5], [x1, 0.01, 0.5], [x0, 0.01, 0.5]], paint: "shadow" });
      for (const f of [0.34, 0.66]) {            // which way the liquid goes: upstream to downstream
        const cx = x0 + (x1 - x0) * f, z = 1.75;
        decals.push({ p: [[cx - 0.55, 0.01, z - 0.5], [cx - 0.15, 0.01, z - 0.5], [cx + 0.45, 0.01, z], [cx - 0.15, 0.01, z + 0.5], [cx - 0.55, 0.01, z + 0.5], [cx + 0.05, 0.01, z]], paint: "arrow" });
      }
      return { anchor: [(x0 + x1) / 2, PIPE_Y + PIPE_R, 0] };
    });
    const x0 = first.inX - 2.6, x1 = node[node.length - 1].x + (node[node.length - 1].pump ? 2.8 : 4.2), zMax = Math.max(3.0, ...node.map((nd) => nd.half + 1.3));
    for (let gx = Math.ceil((x0 - 2) / 5) * 5; gx <= x1 + 2; gx += 5) gridLines.push([[gx, 0, -zMax - 2], [gx, 0, zMax + 2]]);
    for (let gz = -Math.floor((zMax + 2) / 2.5) * 2.5; gz <= zMax + 2; gz += 2.5) gridLines.push([[x0 - 2, 0, gz], [x1 + 2, 0, gz]]);
    const ground = [[x0 - 2, 0, -zMax - 2], [x1 + 2, 0, -zMax - 2], [x1 + 2, 0, zMax + 2], [x0 - 2, 0, zMax + 2]];
    const bounds = [];
    for (const bx of [x0, x1]) for (const by of [0, PIPE_Y + 2.0]) for (const bz of [-zMax, zMax]) bounds.push([bx, by, bz]);
    return { faces, decals, gridLines, ground, bounds, pipes, node, target: [(x0 + x1) / 2, PIPE_Y, 0], zMax };
  }
  const mesh = build();

  /* ----------------------------------------------------------------------------------------------- camera
     The eye circles the middle of the line. Its distance is whatever makes the whole line fit the drawing. */
  function camera(W, H) {
    const cp = Math.cos(state.pitch), away = [Math.sin(state.yaw) * cp, Math.sin(state.pitch), Math.cos(state.yaw) * cp];
    const f = away.map((v) => -v), r = norm(cross(f, [0, 1, 0])), u = cross(r, f), F = W / (2 * Math.tan(HALF_TURN / 12));      // a field of view of 30 degrees
    const view = (eye, q) => { const v = sub(q, eye); return [dot(v, r), dot(v, u), dot(v, f)]; };
    const eyeAt = (d) => [mesh.target[0] + away[0] * d, mesh.target[1] + away[1] * d, mesh.target[2] + away[2] * d];
    const left = 30, right = 30, top = 58, bottom = 50, roomW = W - left - right, roomH = H - top - bottom;
    const extent = (d) => {
      const eye = eyeAt(d);
      let xa = Infinity, xb = -Infinity, ya = Infinity, yb = -Infinity;
      for (const q of mesh.bounds) {
        const v = view(eye, q);
        if (v[2] < 1) return null;
        const sx = F * v[0] / v[2], sy = -F * v[1] / v[2];
        xa = Math.min(xa, sx); xb = Math.max(xb, sx); ya = Math.min(ya, sy); yb = Math.max(yb, sy);
      }
      return { xa, xb, ya, yb };
    };
    let near = 5, far = 4000;
    for (let i = 0; i < 40; i += 1) {
      const d = (near + far) / 2, e = extent(d);
      if (!e || e.xb - e.xa > roomW || e.yb - e.ya > roomH) near = d; else far = d;
    }
    const eye = eyeAt(far), e = extent(far);
    const ox = left + (roomW - (e.xb - e.xa)) / 2 - e.xa, oy = top + (roomH - (e.yb - e.ya)) / 2 - e.ya;
    const place = (v) => [W / 2 + (ox + F * v[0] / v[2] - W / 2) * state.zoom + state.panX, H / 2 + (oy - F * v[1] / v[2] - H / 2) * state.zoom + state.panY];
    return { eye, project: (q) => place(view(eye, q)), depth: (q) => dot(sub(q, eye), f),
      /* a flat shape on the ground, cut where it would pass behind the eye */
      flat(points) {
        const v = points.map((q) => view(eye, q)), out = [];
        for (let i = 0; i < v.length; i += 1) {
          const a = v[i], b = v[(i + 1) % v.length], ina = a[2] >= 1, inb = b[2] >= 1;
          if (ina) out.push(a);
          if (ina !== inb) { const s = (1 - a[2]) / (b[2] - a[2]); out.push([a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s, 1]); }
        }
        return out.map(place);
      } };
  }

  /* ----------------------------------------------------------------------------------------------- colour */
  function rgb(text) {
    const hex = /^#([0-9a-f]{3,8})$/i.exec(text.trim());
    if (hex) {
      const h = hex[1].length === 3 ? hex[1].replace(/./g, "$&$&") : hex[1], v = parseInt(h.slice(0, 6), 16);
      return [v >> 16 & 255, v >> 8 & 255, v & 255];
    }
    const parts = /rgba?\(([^)]+)\)/.exec(text);
    return parts ? parts[1].split(",").slice(0, 3).map((v) => parseFloat(v)) : [128, 128, 128];
  }
  const shade = (c, k) => `rgb(${Math.round(c[0] * k)},${Math.round(c[1] * k)},${Math.round(c[2] * k)})`;
  const pointsOf = (pts) => pts.map((q) => q[0].toFixed(1) + "," + q[1].toFixed(1)).join(" ");
  const measure = (() => {
    const ctx = document.createElement("canvas").getContext("2d"), family = getComputedStyle(document.body).fontFamily, seen = new Map();
    return (text, size, weight) => {
      const key = weight + size + text;
      if (!seen.has(key)) { ctx.font = `${weight} ${size}px ${family}`; seen.set(key, ctx.measureText(text).width); }
      return seen.get(key);
    };
  })();

  /* ------------------------------------------------------------------------------------------------ lanes */
  const lanes = ["a", "b"].map((id) => {
    const host = document.getElementById("scene-" + id), root = svg("svg", { role: "img" });
    const ground = svg("polygon", { class: "ground" }), gridPath = svg("path", { class: "ground-grid", fill: "none" });
    const decalLayer = svg("g"), solid = svg("g"), tagLayer = svg("g", { class: "tags" });
    const title = svg("text", { class: "scene-title", x: 12, y: 20 }), note = svg("text", { class: "scene-note", "text-anchor": "end" }, "Synthetic schematic of an invented line. Not to scale, not a route, no map.");
    root.append(ground, gridPath, decalLayer, solid, tagLayer, title, note);
    host.replaceChildren(root);
    return { id, letter: id.toUpperCase(), host, root, ground, gridPath, decalLayer, solid, tagLayer, title, note, slots: [], decals: [], fills: [], size: "" };
  });

  /* What a lane shows now: read from the payload, nothing worked out here beyond the headroom of a row. */
  function derive(lane) {
    lane.studyId = state[lane.id];
    lane.study = study(lane.studyId);
    lane.c = caseOf(lane.studyId, state.plan);
    lane.points = D.segments.map((_, s) => point(lane.c, state.quantity, state.t, s));
    lane.classed = !has(lane.c.no_class);
    const plan = planOf(state.plan), drop = state.quantity === "dp_kpa";
    lane.unitRows = D.units[lane.studyId][plan.pump_mix_id];
    lane.unitAt = D.scene.stations.map((st) => lane.unitRows.find((row) => row.station_id === st.station_id) || null);
    lane.unitStates = lane.unitAt.map((row) => (row ? Array.from({ length: row.installed }, (_, k) => {
      if (k < row.running) return "running";
      if (k < row.installed - row.unavailable) return "idle";
      return k - (row.installed - row.unavailable) < row.short ? "asked" : "gone";
    }) : []));
    lane.least = { segment: D.segments.indexOf(drop ? lane.c.drop_segment_id : lane.c.temperature_segment_id),
      interval: drop ? lane.c.drop_interval : lane.c.temperature_interval, value: drop ? lane.c.drop_headroom_kpa : lane.c.temperature_headroom_c };
    const neutral = rgb(css("--context")), surface = css("--surface-1");
    const flat = { pad: rgb(css("--scene-pad")), steel: rgb(css("--scene-steel")), base: rgb(css("--scene-base")), tank: rgb(css("--scene-tank")) };
    const running = rgb(css("--series-1")), idle = rgb(css("--scene-idle"));
    lane.fills = mesh.faces.map((f) => {
      const [kind, i, k] = f.paint.split(":");
      if (kind === "seg") return { fill: shade(lane.classed ? rgb(css(CLASS[lane.points[Number(i)].code].color)) : neutral, f.k) };
      if (kind === "unit") {
        const st = lane.unitStates[Number(i)][Number(k)];
        if (st === "gone" || st === "asked") return { fill: surface, stroke: css(st === "asked" ? "--critical" : "--text-secondary"), dash: "3 2" };
        return { fill: shade(st === "running" ? running : idle, f.k) };
      }
      return { fill: shade(flat[kind], f.k) };
    });
  }

  function drawScene(lane) {
    const W = Math.max(320, Math.round(lane.host.clientWidth)), H = Math.round(Math.max(240, Math.min(340, W * 0.31)));
    if (lane.size !== W + "x" + H) { lane.root.setAttribute("viewBox", `0 0 ${W} ${H}`); lane.note.setAttribute("x", W - 12); lane.note.setAttribute("y", H - 10); lane.size = W + "x" + H; }
    const cam = camera(W, H);
    lane.ground.setAttribute("points", pointsOf(cam.flat(mesh.ground)));
    lane.gridPath.setAttribute("d", mesh.gridLines.map((line) => cam.flat(line)).filter((pts) => pts.length > 1).map((pts) => `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}L${pts[1][0].toFixed(1)},${pts[1][1].toFixed(1)}`).join(""));
    mesh.decals.forEach((decal, i) => {
      if (!lane.decals[i]) { lane.decals[i] = svg("polygon", { class: "decal " + decal.paint }); lane.decalLayer.append(lane.decals[i]); }
      lane.decals[i].setAttribute("points", pointsOf(cam.flat(decal.p)));
    });
    const seen = [];
    mesh.faces.forEach((f, i) => { if (dot(f.n, sub(cam.eye, f.c)) > 0) seen.push({ f, i, depth: cam.depth(f.c) }); });
    seen.sort((x, y) => x.f.layer - y.f.layer || y.depth - x.depth);
    seen.forEach((item, order) => {
      let slot = lane.slots[order];
      if (!slot) { slot = lane.slots[order] = svg("polygon", { "stroke-linejoin": "round" }); lane.solid.append(slot); }
      const paint = lane.fills[item.i];
      slot.setAttribute("points", pointsOf(item.f.p.map(cam.project)));
      slot.setAttribute("fill", paint.fill);
      slot.setAttribute("stroke", paint.stroke || paint.fill);
      slot.setAttribute("stroke-width", paint.stroke ? 1 : 0.7);
      if (paint.dash) slot.setAttribute("stroke-dasharray", paint.dash); else slot.removeAttribute("stroke-dasharray");
      if (item.f.hit) slot.setAttribute("data-h", item.f.hit); else slot.removeAttribute("data-h");
      slot.removeAttribute("display");
    });
    for (let i = seen.length; i < lane.slots.length; i += 1) lane.slots[i].setAttribute("display", "none");
    lane.tagLayer.replaceChildren(...tags(lane, cam, W, H));
  }

  /* A tag is a small plate with text in the ink of the page; the mark beside it carries the colour. */
  function plate(x, y, lines, opts) {
    const padX = 7, lineH = 15, badge = opts.badge !== undefined ? 20 : 0;
    const widths = lines.map((ln) => measure(ln.text, ln.dim ? 11 : 12, ln.bold ? 600 : 400));
    const w = Math.max(...widths) + padX * 2 + badge, h = lines.length * lineH + 7;
    const left = Math.max(3, Math.min(opts.W - w - 3, x - w / 2)), topY = opts.above ? y - h : y;
    const g = svg("g", { class: "tag" + (opts.least ? " least" : "") });
    if (opts.from) g.append(svg("line", { class: "leader", x1: opts.from[0], y1: opts.from[1], x2: Math.max(left + 6, Math.min(left + w - 6, opts.from[0])), y2: opts.above ? topY + h : topY }));
    g.append(svg("rect", { x: left, y: topY, width: w, height: h, rx: 5 }));
    if (badge) {
      const c = CLASS[opts.badge];
      g.append(svg("circle", { cx: left + padX + 7, cy: topY + 11, r: 7.5, fill: css(c.color) }));
      g.append(svg("text", { class: "badge", x: left + padX + 7, y: topY + 14.5, "text-anchor": "middle", fill: c.ink }, c.mark));
    }
    lines.forEach((ln, i) => g.append(svg("text", { class: (ln.dim ? "dim" : "") + (ln.bold ? " strong" : ""), x: left + padX + badge, y: topY + 15 + i * lineH }, ln.text)));
    return g;
  }
  function tags(lane, cam, W, H) {
    const out = [], narrow = W < 760, quantity = state.quantity;
    D.scene.stations.forEach((st, i) => {
      const nd = mesh.node[i], zEdge = nd.pump ? nd.half + 1.3 : 3.0, x0 = nd.pump ? nd.x - 2.6 : nd.x - 1.6, x1 = nd.pump ? nd.x + 2.6 : nd.x + 4.0;
      const corners = [[x0, 0, -zEdge], [x1, 0, -zEdge], [x1, 0, zEdge], [x0, 0, zEdge]].map(cam.project);
      const low = corners.reduce((best, q) => (q[1] > best[1] ? q : best)), cx = corners.reduce((sum, q) => sum + q[0], 0) / 4;
      if (cx < 0 || cx > W || low[1] < 20 || low[1] > H + 30) return;                 // the station is out of the picture
      const lines = [{ text: st.station_id, bold: true }];
      if (nd.pump) {
        const row = lane.unitAt[i];
        lines.push({ text: narrow ? `${row.running}/${row.installed}` : row.short ? `asks for ${row.asked_for}, ${row.running} can run` : `${row.running} of ${row.installed} running` + (row.unavailable ? `, ${row.unavailable} unavailable` : ""), dim: true });
      } else if (!narrow) lines.push({ text: "delivery point", dim: true });
      out.push(plate(cx, Math.min(low[1] + 8, H - lines.length * 15 - 10), lines, { W }));
    });
    D.scene.segments.forEach((seg, j) => {
      const pt = lane.points[j], from = cam.project(mesh.pipes[j].anchor), least = lane.least.segment === j && lane.classed;
      if (from[0] < 0 || from[0] > W || from[1] < 0 || from[1] > H) return;          // the middle of the segment is out of the picture
      const lines = [{ text: narrow ? headroomText(pt, quantity, true) : seg.segment_id + "  " + headroomText(pt, quantity), bold: true }];
      const same = lane.least.interval === state.t || signed(pt.margin, DIGITS[quantity]) === signed(lane.least.value, DIGITS[quantity]);      // an interval like the one the screen names
      if (least && !narrow) lines.push({ text: same ? "least of the study day" : `least of the day at ${interval(lane.least.interval)}: ${signed(lane.least.value, DIGITS[quantity])} ${UNIT[quantity]}`, dim: true });
      out.push(plate(from[0], Math.max(from[1] - 20, lines.length * 15 + 12), lines, { W, above: true, from, badge: lane.classed ? pt.code : 3, least }));
    });
    return out;
  }

  /* --------------------------------------------------------------------------------- words beside a drawing */
  const reasonsText = (c) => c.reason_codes.map((code) => D.reasons[code] || code).join("; ");
  function unitWord(st) {
    return { running: "running in this plan", idle: "installed, not run by this plan", gone: "unavailable in this study: a planned unavailability, which is a study input",
      asked: "unavailable in this study, and the plan asks for it: the plan cannot be run as it is written" }[st];
  }
  function head(lane) {
    const s = lane.study, c = lane.c;
    fill("head-" + lane.id, el("p", { class: "lane-title" }, el("strong", { text: `${lane.letter} · ${s.study_id}` }), el("span", { class: "muted", text: " — " + s.study_title + " " }), chip(c.status),
      has(c.reason_code) ? el("span", { class: "small", text: " " + reasonsText(c) }) : null));
    fill("facts-" + lane.id, lane.classed ? null : el("p", { class: "small banner", text: D.meta.no_class[c.no_class] }),
      el("div", { class: "facts" }, facts([
        [c.status === "eligible" ? "Modeled cost for the study day" : "Modeled cost by the ledger; not ranked", cu(c.total_variable_cost_cu)],
        ["Least drop headroom of the study day", has(c.drop_headroom_kpa) ? `${dropText(c)}, interval ${interval(c.drop_interval)}` : ""],
        ["Least temperature headroom of the study day", has(c.temperature_headroom_c) ? `${temperatureText(c)}, interval ${interval(c.temperature_interval)}` : ""],
        ["The study assumes", `${num(s.target_volume_m3)} m³ in ${num(D.meta.window_hours)} h · ${s.season_id}, ${s.load_band} load · ground ${num(s.ground_temp_c, 1)} °C · inlet ${num(s.inlet_temp_c, 1)} °C · ${s.tariff_label}`],
        ["Planned unavailability, a study input", has(s.outage_station_id) ? `${s.outage_units} unit at ${s.outage_station_id}` : ""],
        ["Delivered against the promise", c.delivery_met ? "" : `${num(c.delivered_m3)} of ${num(c.target_m3)} m³: promise not met`],
        ["Coverage of the model for this study", c.coverage === "in coverage" ? "" : c.coverage],
        ["The screen said, before any replay", c.screened_status !== c.status ? c.screened_status : ""],
        ["Evidence class", evidenceText(c) + ". Solver-checked: not performed. Engineer-reviewed: not performed."]])));
    const mode = modeOf(state.quantity);
    const words = D.segments.map((id, s) => `${id} ${headroomText(lane.points[s], state.quantity)}, ${lane.classed ? D.classes[lane.points[s].code].name : "no class: " + c.no_class}`).join(" · ");
    const units = lane.unitRows.map((row) => `${row.station_id} ${row.running} of ${row.installed}` + (row.unavailable ? ` (${row.unavailable} unavailable)` : "")).join(", ");
    fill("words-" + lane.id, `${mode.name} in interval ${interval(state.t)}: ${words}. Units running: ${units}.`);
    lane.root.setAttribute("aria-label", `Schematic of the line for study ${s.study_id}, plan ${state.plan}, which is ${c.status}. ${mode.name} in interval ${interval(state.t)}: ${words}. Units running: ${units}.`);
    lane.host.setAttribute("aria-label", `Drawing ${lane.letter}: ${s.study_id}. Arrow keys turn it.`);
    lane.title.textContent = `${lane.letter} · ${s.study_id} · ${state.plan} · ${mode.name.toLowerCase()}, ${pretty(mode.unit)} · interval ${interval(state.t)}`;
  }

  /* ------------------------------------------------------- the study day: every segment in every interval */
  function dayMap(lane) {
    const host = document.getElementById("day-" + lane.id), quantity = state.quantity, W = 580, left = 52, right = 8, top = 8, rowH = 26, H = top + rowH * nS + 30;
    const cell = (W - left - right) / nT, root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
      "aria-label": `${modeOf(quantity).name} of every directed segment in every interval of the study day, study ${lane.studyId}, plan ${state.plan}. The table below the drawing holds the same.` });
    D.segments.forEach((id, s) => {
      root.append(svg("text", { class: "name", x: left - 8, y: top + rowH * s + rowH / 2 + 4, "text-anchor": "end" }, id));
      for (let t = 0; t < nT; t += 1) {
        const pt = point(lane.c, quantity, t, s), code = lane.classed ? pt.code : 3, x = left + cell * t + 1, y = top + rowH * s + 1;
        root.append(svg("rect", { x, y, width: cell - 2, height: rowH - 2, rx: 3, fill: css(CLASS[code].color), opacity: code === 0 ? 0.55 : 1 }));
        if (code === 1 || code === 2) root.append(svg("text", { class: "badge", x: x + (cell - 2) / 2, y: y + rowH / 2 + 3, "text-anchor": "middle", fill: CLASS[code].ink }, CLASS[code].mark));
        if (lane.classed && lane.least.segment === s && lane.least.interval === t) root.append(svg("circle", { cx: x + (cell - 2) / 2, cy: y + (rowH - 2) / 2, r: 4.5, fill: "none", stroke: css("--text-primary"), "stroke-width": 2 }));
        const hit = svg("rect", { class: "hit", x: left + cell * t, y: top + rowH * s, width: cell, height: rowH });
        hit.addEventListener("pointermove", (event) => showTip(event.clientX, event.clientY, pointTip(lane, t, s)));
        hit.addEventListener("pointerleave", hideTip);
        hit.addEventListener("click", () => { state.t = t; update(); });
        root.append(hit);
      }
    });
    root.append(svg("rect", { x: left + cell * state.t, y: top - 3, width: cell, height: rowH * nS + 6, rx: 4, fill: "none", stroke: css("--text-primary"), "stroke-width": 2 }));
    const every = Math.ceil(nT / 8);
    D.intervals.forEach((label, t) => { if (t % every === 0) root.append(svg("text", { x: left + cell * (t + 0.5), y: H - 10, "text-anchor": "middle" }, label)); });
    host.replaceChildren(root);
    fill("day-legend-" + lane.id, lane.classed ? D.classes.slice(0, 3).map((k) => el("span", null, classChip(k.code))) : el("span", { text: "no class: " + lane.c.no_class }),
      lane.classed ? el("span", null, el("i", { class: "ring", style: "border-color:" + css("--text-primary") }), "least headroom of the study day") : null);
  }
  function pointTip(lane, t, s) {
    const quantity = state.quantity, pt = point(lane.c, quantity, t, s), d = DIGITS[quantity], u = UNIT[quantity];
    const criterion = quantity === "dp_kpa" ? `study allowance ${num(D.criteria.drop_allowance[s])} kPa` : `study band ${num(D.criteria.temperature_lower[s], 1)} to ${num(D.criteria.temperature_upper[s], 1)} °C`;
    return [el("div", { class: "muted", text: `${D.segments[s]} · ${D.segment_ends[D.segments[s]].join(" → ")} · interval ${interval(t)}` }),
      el("div", null, el("strong", { text: headroomText(pt, quantity) }), el("span", { class: "muted", text: quantity === "dp_kpa" ? " headroom: allowance minus drop" : ` headroom to the ${pt.edge} edge` })),
      el("div", { class: "muted", text: `${QUANTITY[quantity]} ${num(pt.value, d)} ${u}` + (has(pt.band) ? ` (±${num(pt.band, d)})` : "") + " · " + criterion }),
      el("div", null, lane.classed ? classChip(pt.code, D.classes[pt.code].text) : el("span", { class: "muted", text: "no class: " + lane.c.no_class }))];
  }
  function tables(lane) {
    const quantity = state.quantity, mode = modeOf(quantity), d = DIGITS[quantity], c = lane.c, t = state.t, drop = quantity === "dp_kpa";
    const ledger = D.ledgers[c.ledger], price = lane.study.cu_per_kwh[t];
    fill("h-day-" + lane.id, `${lane.letter} · ${lane.studyId}: the study day`);
    fill("day-sub-" + lane.id, `${mode.name}: ${mode.what}. One row for each directed segment, one column for each interval; the framed column is the one drawn above, and the ring marks the least headroom of the day. Select a cell to draw its interval.`);
    fill("hour-" + lane.id, facts([["Interval drawn", interval(t)], ["Flow in this interval, from the ledger", num(rowAt(ledger.flow_m3h, t)) + " m³/h"],
      ["Tariff in this interval", num(price, 3) + " CU/kWh"], ["Electricity in this interval", `${num(rowAt(ledger.electricity_kwh, t))} kWh · ${num(c.electricity_cu[t])} CU`],
      ["DRA in this interval", `${num(rowAt(ledger.dra_litres, t), 1)} L · ${num(rowAt(ledger.dra_cu, t))} CU`]]));
    const rows = D.segments.map((id, s) => ({ id, s, pt: lane.points[s] }));
    const klass = (r) => (lane.classed ? classChip(r.pt.code) : "none");
    const unclassed = lane.classed ? "" : ` No class is given: ${c.no_class}.`;
    fill("table-" + lane.id, table(drop
      ? `The drawing in numbers: signed drop on each directed segment in interval ${interval(t)}, kPa differential, upstream minus downstream.${unclassed}`
      : `The drawing in numbers: temperature at each segment outlet in interval ${interval(t)}, °C.${unclassed}`,
    drop ? [{ title: "Directed segment", get: (r) => el("span", { class: "keep", raw: `${r.id} · ${D.segment_ends[r.id].join(" → ")}` }) }, { title: "Predicted drop", num: true, get: (r) => num(r.pt.value), blank: "none" },
      { title: "Error band", num: true, get: (r) => (has(r.pt.band) ? "±" + num(r.pt.band) : "") }, { title: "Study allowance", num: true, get: (r) => num(D.criteria.drop_allowance[r.s]) },
      { title: "Headroom, kPa", num: true, get: (r) => headroomText(r.pt, quantity, true) }, { title: "Class", get: klass }]
      : [{ title: "Outlet of", get: (r) => el("span", { class: "keep", raw: `${r.id} · at ${D.segment_ends[r.id][1]}` }) }, { title: "Predicted temperature", num: true, get: (r) => num(r.pt.value, 1), blank: "none" },
        { title: "Error band", num: true, get: (r) => (has(r.pt.band) ? "±" + num(r.pt.band, 2) : "") }, { title: "Study band", num: true, get: (r) => num(D.criteria.temperature_lower[r.s], 1) + " to " + num(D.criteria.temperature_upper[r.s], 1) },
        { title: "Headroom, °C", num: true, get: (r) => headroomText(r.pt, quantity, true) + (has(r.pt.edge) ? `, ${r.pt.edge} edge` : "") }, { title: "Class", get: klass }], rows));
    fill("units-" + lane.id, table("Pump units at each station: what the pump-mix class of the plan asks for, and what the study leaves available.",
      [{ title: "Station", get: (r) => r.station_id }, { title: "Installed", num: true, get: (r) => r.installed }, { title: "Unavailable, a study input", num: true, get: (r) => r.unavailable },
        { title: "The plan asks for", num: true, get: (r) => r.asked_for }, { title: "Running", num: true, get: (r) => r.running }, { title: "Asked for and not there", num: true, get: (r) => r.short }], lane.unitRows));
    const day = D.intervals.map((label, i) => ({ label, i, pts: D.segments.map((_, s) => point(c, quantity, i, s)) }));
    fill("daytable-" + lane.id, table(`${mode.name} of each directed segment in every interval, with the ledger of the interval. A mark after a number is its class: ! the band reaches the edge, ✕ beyond.`,
      [{ title: "Interval", get: (r) => r.label }, { title: "Flow, m³/h", num: true, get: (r) => num(rowAt(ledger.flow_m3h, r.i)) }, { title: "Tariff, CU/kWh", num: true, get: (r) => num(lane.study.cu_per_kwh[r.i], 3) },
        { title: "Electricity, kWh", num: true, get: (r) => num(rowAt(ledger.electricity_kwh, r.i)) }, { title: "Electricity, CU", num: true, get: (r) => num(c.electricity_cu[r.i]) },
        { title: "DRA, L", num: true, get: (r) => num(rowAt(ledger.dra_litres, r.i), 1) }]
        .concat(D.segments.map((id, s) => ({ title: `${id}, ${UNIT[quantity]}`, num: true,
          get: (r) => headroomText(r.pts[s], quantity, true) + (lane.classed && (r.pts[s].code === 1 || r.pts[s].code === 2) ? " " + CLASS[r.pts[s].code].mark : "") }))), day));
  }

  /* --------------------------------------------------------------------------------------------- controls */
  const planSelect = document.getElementById("plan-select"), slider = document.getElementById("interval");
  let optionsFor = "";
  function planOptions() {
    if (optionsFor === state.a + "|" + state.b) { planSelect.value = state.plan; return; }
    optionsFor = state.a + "|" + state.b;
    const groups = new Map();
    for (const p of D.plans) {
      if (!groups.has(p.pump_mix_id)) groups.set(p.pump_mix_id, el("optgroup", { label: `${p.pump_mix_id} · ${p.pump_mix_label} pumps · ${p.units_running_total} units running` }));
      const a = caseOf(state.a, p.plan_id), b = caseOf(state.b, p.plan_id);
      groups.get(p.pump_mix_id).append(el("option", { value: p.plan_id, raw: `${p.plan_id} — A ${a.status}, B ${b.status}` + (has(p.plan_role) ? ` (${p.plan_role.replace(/_/g, " ")} plan)` : "") }));
    }
    planSelect.replaceChildren(...groups.values());
    planSelect.value = state.plan;
  }
  function quick() {
    const a = study(state.a), b = study(state.b), picks = [["Reference plan", a.reference_plan_id], [`Lowest cost in A`, a.lowest_cost_plan_id], [`Lowest cost in B`, b.lowest_cost_plan_id],
      [`Higher margin in B`, b.higher_margin_plan_id]].filter(([, id]) => has(id));
    fill("quick", picks.map(([label, id]) => {
      const button = el("button", { class: "btn", type: "button", "aria-pressed": String(id === state.plan), title: id }, label);
      button.addEventListener("click", () => { state.plan = id; update(); });
      return button;
    }));
  }
  function story() {
    const [a, b] = lanes, p = planOf(state.plan), same = a.c.profile === b.c.profile && a.studyId !== b.studyId;
    const parts = [`${p.plan_id} — ${p.plan_label} — is ${a.c.status} in ${a.studyId} and ${b.c.status} in ${b.studyId}.`];
    for (const lane of lanes) if (lane.c.status !== "eligible" && (lane === a || a.studyId !== b.studyId)) parts.push(`In ${lane.studyId}: ${reasonsText(lane.c)}.`);
    if (same) {
      const differs = [a.study.tariff_id !== b.study.tariff_id ? "the tariff" : null, a.study.outage_station_id !== b.study.outage_station_id ? "a planned unavailability" : null].filter(Boolean);
      parts.push(`For this plan the two studies have the same predicted drops and temperatures: what differs between them is ${differs.join(" and ") || "not the hydraulics"}.`);
    }
    fill("story", parts.join(" "));
  }
  function update() {
    for (const lane of lanes) { derive(lane); head(lane); dayMap(lane); tables(lane); }
    planOptions(); quick(); story();
    slider.value = state.t;
    slider.setAttribute("aria-valuetext", interval(state.t));
    fill("interval-label", interval(state.t));
    for (const input of document.querySelectorAll("#mode-opts input")) input.checked = input.value === state.quantity;
    try { history.replaceState(null, "", `#a=${state.a}&b=${state.b}&plan=${state.plan}&q=${state.quantity}&t=${state.t}`); } catch (error) { /* a page opened from a folder may not rewrite its address */ }
    draw();
  }
  let waiting = false;
  function draw() {
    if (waiting) return;
    waiting = true;
    requestAnimationFrame(() => { waiting = false; for (const lane of lanes) drawScene(lane); });
  }
  function turn(dYaw, dPitch) {
    state.yaw = Math.max(-1.05, Math.min(1.05, state.yaw + dYaw));
    state.pitch = Math.max(0.1, Math.min(1.5, state.pitch + dPitch));
    draw();
  }
  function resize(factor) {
    state.zoom = Math.max(1, Math.min(4, state.zoom * factor));
    if (state.zoom === 1) { state.panX = 0; state.panY = 0; }
    draw();
  }
  function look(yaw, pitch) { Object.assign(state, { yaw, pitch, zoom: 1, panX: 0, panY: 0 }); draw(); }

  for (const part of location.hash.slice(1).split("&")) {
    let key = "", value = "";
    try { [key, value] = part.split("=").map(decodeURIComponent); } catch (error) { continue; }
    if ((key === "a" || key === "b") && D.studies.some((s) => s.study_id === value)) state[key] = value;
    if (key === "plan" && planOf(value)) state.plan = value;
    if (key === "q" && modeOf(value)) state.quantity = value;
    if (key === "t" && /^\d+$/.test(value) && Number(value) < nT) state.t = Number(value);
  }
  for (const id of ["a", "b"]) {
    const select = document.getElementById("study-" + id);
    D.studies.forEach((s) => select.append(el("option", { value: s.study_id, text: s.study_id + " — " + s.study_title })));
    select.value = state[id];
    select.addEventListener("change", () => { state[id] = select.value; update(); });
  }
  planSelect.addEventListener("change", () => { state.plan = planSelect.value; update(); });
  fill("mode-opts", D.modes.map((m) => {
    const input = el("input", { type: "radio", name: "mode", value: m.quantity });
    input.addEventListener("change", () => { state.quantity = m.quantity; update(); });
    return el("label", null, input, ` ${m.name}, ${m.unit}`);
  }));
  slider.max = nT - 1;
  slider.addEventListener("input", () => { state.t = Number(slider.value); update(); });
  document.getElementById("interval-prev").addEventListener("click", () => { state.t = (state.t + nT - 1) % nT; update(); });
  document.getElementById("interval-next").addEventListener("click", () => { state.t = (state.t + 1) % nT; update(); });
  for (const lane of lanes) document.getElementById("least-" + lane.id).addEventListener("click", () => { if (has(lane.least.interval) && lane.least.interval >= 0) { state.t = lane.least.interval; update(); } });
  fill("view-buttons", [["At an angle", () => look(HOME.yaw, HOME.pitch)], ["From the side", () => look(0, 0.12)], ["From above", () => look(0, 1.5)],
    ["Larger", () => resize(1.25)], ["Smaller", () => resize(0.8)]].map(([label, act]) => {
    const button = el("button", { class: "btn", type: "button" }, label);
    button.addEventListener("click", act);
    return button;
  }));
  fill("answer", D.meta.answer);
  fill("schematic-note", el("strong", { text: "Read it as a diagram. " }), D.meta.schematic);
  fill("class-legend", el("span", { class: "muted", text: "On a segment:" }), D.classes.slice(0, 3).map((k) => classChip(k.code, k.text)),
    el("span", null, el("i", { style: "background:" + css("--series-1") }), "unit running"), el("span", null, el("i", { style: "background:" + css("--scene-idle") }), "unit installed, not run by the plan"),
    el("span", null, el("i", { class: "ghost" }), "unit unavailable: a study input"), el("span", null, el("i", { class: "arrowkey" }), "direction of flow, upstream to downstream"));
  fill("engineering-line", el("span", { class: "who", text: "Engineering line" }), "“" + D.meta.engineering_line + "”");
  fill("finance-line", el("span", { class: "who", text: "Finance line" }), "“" + D.meta.finance_line + "”");
  fill("ladder", [["Screened", num(D.ladder.screened), `candidates with a status from the named estimator and version: ${D.meta.estimator} ${D.meta.model_version_id}`],
    ["Reference-checked", num(D.ladder.reference_checked), "candidates compared with a matched replay from: " + (D.ladder.replay_sources.join(", ") || "none") + ". In this lab that is a seeded generator, not a solver"],
    ["Solver-checked", "not performed", "no approved physics solver has run any case in this lab"], ["Engineer-reviewed", "not performed", "no qualified engineer has reviewed any case in this lab"]]
    .map(([name, big, note], i) => el("div", { class: "rung" + (i > 1 ? " not" : "") }, el("p", { class: "muted small", text: name }), el("p", { class: "big", text: big }), el("p", { class: "small", text: note }))));

  /* Turning the drawings: one eye for both, so that a station is in the same place in each. */
  for (const lane of lanes) {
    let held = null;
    lane.host.addEventListener("pointerdown", (event) => {
      held = { x: event.clientX, y: event.clientY, id: event.pointerId };
      lane.host.setPointerCapture(event.pointerId);
      lane.host.classList.add("dragging");
      hideTip();
    });
    lane.host.addEventListener("pointermove", (event) => {
      if (held && held.id === event.pointerId) {
        const dx = event.clientX - held.x, dy = event.clientY - held.y;
        held.x = event.clientX; held.y = event.clientY;
        if (event.shiftKey) { state.panX += dx; state.panY += dy; draw(); } else turn(-dx * 0.004, dy * 0.004);
        return;
      }
      const key = event.target.getAttribute ? event.target.getAttribute("data-h") : null;
      if (key) showTip(event.clientX, event.clientY, sceneTip(lane, key)); else hideTip();
    });
    const release = (event) => { if (held && held.id === event.pointerId) { held = null; lane.host.classList.remove("dragging"); } };
    lane.host.addEventListener("pointerup", release);
    lane.host.addEventListener("pointercancel", release);
    lane.host.addEventListener("pointerleave", hideTip);
    lane.host.addEventListener("keydown", (event) => {
      const step = { ArrowLeft: [0.1, 0], ArrowRight: [-0.1, 0], ArrowUp: [0, 0.08], ArrowDown: [0, -0.08] }[event.key];
      if (step) { if (event.shiftKey) { state.panX -= step[0] * 300; state.panY -= step[1] * 300; draw(); } else turn(step[0], step[1]); }
      else if (event.key === "+" || event.key === "=") resize(1.25);
      else if (event.key === "-" || event.key === "_") resize(0.8);
      else if (event.key === "0" || event.key === "Home") look(HOME.yaw, HOME.pitch);
      else return;
      event.preventDefault();
    });
  }
  function sceneTip(lane, key) {
    const [kind, i, k] = key.split(":");
    if (kind === "seg") return pointTip(lane, state.t, Number(i));
    const st = D.scene.stations[Number(i)];
    if (kind === "unit") {
      const word = lane.unitStates[Number(i)][Number(k)];
      return [el("div", { class: "muted", text: `${st.station_id} · ${st.station_name}` }), el("div", null, el("strong", { text: st.units[Number(k)].unit_name })), el("div", { text: unitWord(word) }),
        word === "gone" || word === "asked" ? el("div", { class: "muted", text: "Which unit of a station is unavailable is not a study input: the drawing marks the last ones." }) : null].filter(Boolean);
    }
    const row = lane.unitAt[Number(i)];
    return [el("div", null, el("strong", { text: st.station_id }), el("span", { class: "muted", text: " · " + st.station_name })),
      row ? el("div", { text: `${row.running} of ${row.installed} units running; the plan asks for ${row.asked_for}` + (row.unavailable ? `; ${row.unavailable} unavailable, a study input` : "") })
        : el("div", { class: "muted", text: "Where the delivery promise is counted. Nothing is modeled beyond it." })];
  }
  if (typeof ResizeObserver === "function") { const watch = new ResizeObserver(draw); for (const lane of lanes) watch.observe(lane.host); } else addEventListener("resize", draw);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", update);
  update();
}
