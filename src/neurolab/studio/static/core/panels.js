// Results as charts. An analysis describes what it shows as a panel (engine/analysis/panels.py), and this draws it: large, or small on a block.
"use strict";
(NL => {
  const el = NL.el, num = NL.num, clamp = NL.clamp;
  const rgb = c => c.match(/[\d.]+/g).slice(0, 3).map(Number), mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t), hex = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
  const hue = (s, k) => s.color === "soft" ? "soft" : NL.hueOf(typeof s.color === "number" ? s.color : k), short = (g, t, w) => { t = String(t); if (g.measureText(t).width <= w) return t; while (t.length > 1 && g.measureText(t + "…").width > w) t = t.slice(0, -1); return t + "…"; };

  // -- lines, dots, areas -------------------------------------------------------------------------------------------
  const spans = P => {
    const lx = P.log_x ? Math.log10 : x => x, ly = P.log_y ? Math.log10 : x => x;
    const span = ax => { const given = P[ax + "_range"], f = ax === "x" ? lx : ly; if (given) return given.map(f); let lo = Infinity, hi = -Infinity; for (const s of P.series) for (const list of ax === "y" ? [s.y, s.low, s.high] : [s.x]) for (const v of list || []) if (v !== null && isFinite(f(v))) { lo = Math.min(lo, f(v)); hi = Math.max(hi, f(v)); } if (lo > hi) return [0, 1]; const pad = (hi - lo || 1) * (ax === "y" ? .06 : hi > lo ? 0 : .5); return [lo - pad, hi + pad]; };
    return [span("x"), span("y"), lx, ly];
  };
  const lines = (g, P, b, px, py, lx, ly, small) => {
    const C = NL.C; for (const m of P.marks || []) { if (m.x !== undefined) NL.line(g, [[px(lx(m.x)), b.y], [px(lx(m.x)), b.y + b.h]], C.edge, 1, [4, 4]); if (m.y !== undefined) NL.line(g, [[b.x, py(ly(m.y))], [b.x + b.w, py(ly(m.y))]], C.edge, 1, [4, 4]); }
    if (P.field && !small) { const F = P.field, size = Math.min(16, b.w / 26); g.strokeStyle = NL.fade(C.soft, .55); g.lineWidth = 1; g.beginPath(); F.x.forEach((x, i) => { const X = px(x), Y = py(F.y[i]), dx = F.dx[i] * size, dy = -F.dy[i] * size, a = Math.atan2(dy, dx); if (Math.hypot(dx, dy) < 1.5) return; g.moveTo(X - dx / 2, Y - dy / 2); g.lineTo(X + dx / 2, Y + dy / 2); g.lineTo(X + dx / 2 - Math.cos(a - .5) * 4, Y + dy / 2 - Math.sin(a - .5) * 4); }); g.stroke(); }
    P.series.forEach((s, k) => {
      const colour = C[hue(s, k)], pts = s.x.map((x, i) => s.y[i] === null || x === null ? null : [px(lx(x)), py(ly(s.y[i]))]), style = s.style || "line", wide = small ? 1.5 : 1.8;
      if (s.low) { g.fillStyle = NL.fade(colour, .16); g.beginPath(); s.x.forEach((x, i) => g[i ? "lineTo" : "moveTo"](px(lx(x)), py(ly(s.high[i])))); for (let i = s.x.length - 1; i >= 0; i--) g.lineTo(px(lx(s.x[i])), py(ly(s.low[i]))); g.fill(); }
      if (style === "area" && pts.length) { g.fillStyle = NL.fade(colour, .22); g.beginPath(); g.moveTo(pts[0][0], b.y + b.h); pts.forEach(p => p && g.lineTo(...p)); g.lineTo(pts[pts.length - 1][0], b.y + b.h); g.fill(); }
      if (style === "steps") NL.line(g, pts.flatMap((p, i) => i && p && pts[i - 1] ? [[p[0], pts[i - 1][1]], p] : [p]), colour, wide); else if (!["dots", "rings"].includes(style)) NL.line(g, pts, colour, wide, style === "dash" ? [6, 5] : undefined);
      if (["dots", "rings", "both"].includes(style)) for (const p of pts) if (p) NL.dot(g, p[0], p[1], (pts.length > 400 ? 1.8 : 4) * (small ? .55 : 1), style === "rings" ? null : colour, style === "rings" ? colour : null, 1.6);
    });
  };
  const xy = P => {
    const names = P.series.filter(s => s.name), [X, Y, lx, ly] = spans(P), back = log => log ? v => num(10 ** v) : num;
    const c = NL.chart((g, w, h, chart) => { const b = chart.box = { x: 56, y: 18, w: w - 74, h: h - 44 }, [px, py] = NL.axes(g, b, X, Y, { xlabel: P.x || "", ylabel: P.y || "", xtext: back(P.log_x), ytext: back(P.log_y) }); NL.clip(g, b, () => lines(g, P, b, px, py, lx, ly)); for (const m of P.marks || []) if (m.label && m.x !== undefined) NL.tag(g, m.label, Math.min(px(lx(m.x)) + 6, b.x + b.w - g.measureText(m.label).width - 6), b.y + 10); },
      { title: P.title || "", height: P.square ? 320 : 230, label: P.title, tip: u => { const x = X[0] + u * (X[1] - X[0]), v = P.log_x ? 10 ** x : x; return [`${P.x || "x"}: ${num(v)}`, ...P.series.slice(0, 5).map(s => { let best = 0, d = Infinity; for (let i = 0; i < s.x.length; i++) { const e = Math.abs(s.x[i] - v); if (e < d) { d = e; best = i; } } return `${s.name || P.y || "y"}: ${num(s.y[best])}`; })]; } });
    return [c.host, names.length > 1 ? NL.key(P.series.map((s, k) => [s.name, hue(s, k), s.style === "dash"])) : null];
  };

  // -- bars ----------------------------------------------------------------------------------------------------------
  const barSpan = P => { const all = P.values.flat().filter(v => v !== null), e = P.errors ? Math.max(0, ...P.errors.flat().filter(v => v !== null)) : 0; let hi = Math.max(0, P.line_at ?? 0, ...all) + e, lo = Math.min(0, ...all) - (Math.min(0, ...all) < 0 ? e : 0); if (hi === lo) hi = 1; return [lo ? lo * 1.06 : 0, hi ? hi * 1.06 : 0]; };
  const drawBars = (g, P, b, py, small) => {
    const n = P.labels.length, m = P.values.length, cell = b.w / Math.max(1, n), room = Math.min(cell * .78, 46 * m), each = room / m, zero = py(0);
    P.values.forEach((row, k) => row.forEach((v, i) => { if (v === null) return; const x = b.x + cell * (i + .5) - room / 2 + each * k, y = py(v), w = Math.max(1, each - (m > 1 ? 2 : 0)), r = Math.min(small ? 2 : 4, w / 2, Math.abs(zero - y)); g.fillStyle = NL.C[NL.hueOf(k)]; g.beginPath(); g.roundRect(x, Math.min(y, zero), w, Math.max(1, Math.abs(zero - y)), v >= 0 ? [r, r, 0, 0] : [0, 0, r, r]); g.fill(); if (P.errors && P.errors[k] && P.errors[k][i] && !small) { const e = Math.abs(py(P.errors[k][i]) - zero); NL.line(g, [[x + w / 2, y - e], [x + w / 2, y + e]], NL.C.ink, 1.2); } }));
    if (P.line_at !== undefined) NL.line(g, [[b.x, py(P.line_at)], [b.x + b.w, py(P.line_at)]], NL.C.soft, 1, [4, 4]);
  };
  const bars = P => {
    const Y = barSpan(P), n = P.labels.length, c = NL.chart((g, w, h, chart) => { const b = chart.box = { x: 56, y: 18, w: w - 70, h: h - 48 }, [, py] = NL.axes(g, b, [0, 1], Y, { ylabel: P.y || "", xlabel: "", xticks: [], zero: true }); drawBars(g, P, b, py); g.fillStyle = NL.C.soft; g.textAlign = "center"; const cell = b.w / n, widest = Math.max(...P.labels.map(t => g.measureText(t).width)) + 8, skip = Math.max(1, Math.ceil(Math.min(widest, 90) / cell)); P.labels.forEach((t, i) => { if (i % skip === 0) g.fillText(short(g, t, cell * skip - 4), b.x + cell * (i + .5), b.y + b.h + 14); }); if (P.x) { g.textAlign = "right"; g.fillText(P.x, b.x + b.w, h - 5); } if (P.line_label) NL.tag(g, P.line_label, b.x + b.w - 6, py(P.line_at) - 11, { align: "right" }); },
      { title: P.title || "", height: 230, label: P.title, tip: u => { const i = Math.min(n - 1, Math.floor(u * n)); return [P.labels[i], ...P.values.map((r, k) => `${P.names[k] ? P.names[k] + ": " : ""}${num(r[i])}${P.errors && P.errors[k] ? ` ± ${num(P.errors[k][i])}` : ""}`)]; } });
    return [c.host, P.names.length > 1 ? NL.key(P.names.map((t, k) => [t, NL.hueOf(k)])) : null];
  };

  // -- a grid of colours -------------------------------------------------------------------------------------------------
  const shades = P => { const C = NL.C, [lo, hi] = P.limits, paper = rgb(C.panel), dark = paper[0] < 128, S = dark ? [[22, 30, 44], [14, 120, 130], [200, 250, 240]] : [[236, 244, 246], [45, 165, 160], [6, 52, 66]]; return v => { if (P.classes) return hex((P.classes[Math.round(v)] || P.classes[0])[1]); const t = clamp((v - lo) / (hi - lo || 1), 0, 1); if (P.diverging) return t < .5 ? mix(paper, rgb(C.b), 1 - t * 2) : mix(paper, rgb(C.a), t * 2 - 1); return t < .5 ? mix(S[0], S[1], t * 2) : mix(S[1], S[2], t * 2 - 1); }; };
  const picture = (P, shade) => { const K = P.cols, R = P.rows, o = el("canvas"), im = new ImageData(K, R); o.width = K; o.height = R; for (let r = 0; r < R; r++) for (let c = 0; c < K; c++) { const v = P.grid[(R - 1 - r) * K + c], at = (r * K + c) * 4; if (v === null) continue; const q = shade(v); im.data[at] = q[0]; im.data[at + 1] = q[1]; im.data[at + 2] = q[2]; im.data[at + 3] = 255; } o.getContext("2d").putImageData(im, 0, 0); return o; };
  const heat = P => {
    const R = P.rows, K = P.cols, names = P.y_names, c = NL.chart((g, w, h, chart) => {
      const left = names ? Math.min(w * .32, 14 + Math.max(...names.map(t => g.measureText(t).width))) : 56, bar = P.classes ? 0 : 58, b = chart.box = { x: left, y: 20, w: w - left - bar - 14, h: h - 58 }, half = (a, n) => (a[a.length - 1] - a[0]) / Math.max(1, n - 1) / 2 || .5, hx = half(P.xs, K), hy = half(P.ys, R), shade = shades(P);
      NL.axes(g, b, [P.xs[0] - hx, P.xs[K - 1] + hx], [P.ys[0] - hy, P.ys[R - 1] + hy], { xticks: P.x_names ? [] : undefined, yticks: names ? [] : undefined, ylabel: P.y || "" }); g.imageSmoothingEnabled = false; g.drawImage(picture(P, shade), b.x, b.y, b.w, b.h); g.fillStyle = NL.C.soft; g.textBaseline = "middle";
      if (names) { g.textAlign = "right"; const skip = Math.ceil(14 / (b.h / R)); names.forEach((t, i) => { if (i % skip === 0) g.fillText(short(g, t, left - 12), b.x - 8, b.y + b.h - (i + .5) * b.h / R); }); }
      if (P.x_names) { g.textAlign = "center"; const cell = b.w / K, skip = Math.ceil(Math.min(90, Math.max(...P.x_names.map(t => g.measureText(t).width)) + 8) / cell); P.x_names.forEach((t, i) => { if (i % skip === 0) g.fillText(short(g, t, cell * skip - 4), b.x + (i + .5) * cell, b.y + b.h + 14); }); }
      if (P.x) { g.textAlign = "center"; g.fillText(P.x, b.x + b.w / 2, h - 7); }
      if (bar) { const x = b.x + b.w + 14, [lo, hi] = P.limits; for (let i = 0; i < 60; i++) { g.fillStyle = `rgb(${shade(lo + (hi - lo) * i / 59).map(Math.round)})`; g.fillRect(x, b.y + b.h - (i + 1) * b.h / 60, 9, b.h / 60 + 1); } g.fillStyle = NL.C.soft; g.textAlign = "left"; g.fillText(num(hi), x + 14, b.y + 6); g.fillText(num(lo), x + 14, b.y + b.h - 5); }
    }, { title: P.title || "", note: P.z || null, height: names ? clamp(R * 18 + 70, 200, 620) : 270, label: P.title, tip: (u, v) => { const i = Math.min(K - 1, Math.floor(u * K)), r = Math.min(R - 1, Math.floor(v * R)), z = P.grid[r * K + i]; return [names ? names[r] : `${P.y || "y"}: ${num(P.ys[r])}`, P.x_names ? P.x_names[i] : `${P.x || "x"}: ${num(P.xs[i])}`, z === null ? "no value" : P.classes ? P.classes[Math.round(z)][0] : `${num(z)} ${P.z || ""}`]; } });
    return [c.host, P.classes ? el("div", { class: "key" }, P.classes.map(([t, colour]) => el("span", {}, el("i", { css: { "--k": colour, height: "12px" } }), t))) : null];
  };

  // -- rows of spikes ------------------------------------------------------------------------------------------------------
  const ticks = (g, P, b, small) => { const n = Math.max(1, P.trains.length), [lo, hi] = P.span, each = b.h / n; P.trains.forEach((t, k) => { g.fillStyle = NL.C[P.colors && P.colors[k] > 3 ? "soft" : NL.hueOf(P.colors ? P.colors[k] : 0)]; const high = Math.max(1, Math.min(each * .8, small ? 22 : 30)); for (const v of t) g.fillRect(b.x + (v - lo) / (hi - lo || 1) * b.w - .7, b.y + (k + .5) * each - high / 2, small ? 1.2 : 1.6, high); }); };
  const raster = P => { const n = P.trains.length, named = P.names.length && n <= 24, [lo, hi] = P.span, c = NL.chart((g, w, h, chart) => { const left = named ? Math.min(w * .3, 14 + Math.max(...P.names.map(t => g.measureText(t).width))) : 20, b = chart.box = { x: left, y: 8, w: w - left - 14, h: h - 34 }; NL.axes(g, b, P.span, [0, 1], { xlabel: (P.x || "").replace(/^Time \((.*)\)$/, "$1"), yticks: [] }); ticks(g, P, b); if (named) { g.fillStyle = NL.C.soft; g.textAlign = "right"; g.textBaseline = "middle"; P.names.forEach((t, k) => g.fillText(short(g, t, left - 12), b.x - 8, b.y + (k + .5) * b.h / n)); } }, { title: P.title || "", height: clamp(n * (n < 40 ? 16 : 4) + 40, 90, 400), label: P.title, tip: (u, v) => { const k = clamp(Math.floor((1 - v) * n), 0, n - 1), x = lo + u * (hi - lo); let q = null; for (const t of P.trains[k] || []) if (q === null || Math.abs(t - x) < Math.abs(q - x)) q = t; return [P.names[k] || `row ${k + 1}`, q === null ? "no spikes" : `spike at ${num(q, 5)}`]; } }); return [c.host]; };

  // -- small pictures ---------------------------------------------------------------------------------------------------------
  const bytes = P => P.raw || Object.defineProperty(P, "raw", { value: Uint8Array.from(atob(P.data), c => c.charCodeAt(0)), enumerable: false }).raw;
  // One of them, as a canvas of its own size. Ink on paper, or two colours for above and below zero.
  NL.pictureOf = (P, k) => { const n = P.rows * P.cols, raw = bytes(P), o = el("canvas"), im = new ImageData(P.cols, P.rows), C = NL.C, up = rgb(C.b), down = rgb(C.c), ink = rgb(C.ink); o.width = P.cols; o.height = P.rows; for (let i = 0; i < n; i++) { const v = raw[k * n + i], t = P.signed ? (v - 128) / 127 : v / 255, q = P.signed ? t > 0 ? up : down : ink; im.data[i * 4] = q[0]; im.data[i * 4 + 1] = q[1]; im.data[i * 4 + 2] = q[2]; im.data[i * 4 + 3] = Math.round(Math.min(1, Math.abs(t)) * 255); } o.getContext("2d").putImageData(im, 0, 0); return o; };
  const tiles = (g, P, b, across, size, gap, list, label) => { g.imageSmoothingEnabled = false; list.forEach((k, i) => { const x = b.x + (i % across) * (size + gap), y = b.y + Math.floor(i / across) * (size + gap + label); g.fillStyle = NL.C.raise; g.fillRect(x, y, size, size); g.drawImage(NL.pictureOf(P, k), x, y, size, size); }); };
  const pictures = P => {
    const all = Array.from({ length: P.count }, (_, i) => i), label = P.labels.length ? 18 : 0, gap = 8, want = P.count === 1 ? 170 : P.count < 7 ? 92 : 62; let across = 1, size = want;
    const c = NL.chart((g, w, h, chart) => { chart.box = { x: 0, y: 0, w, h }; across = Math.max(1, Math.min(P.count, Math.floor((w + gap) / (want + gap)))); size = P.count === 1 ? Math.min(w, want) : Math.min(want * 1.5, (w - gap * (across - 1)) / across); const high = Math.ceil(P.count / across) * (size + gap + label), area = c.canvas.parentElement; if (Math.abs(parseFloat(area.style.getPropertyValue("--h") || 0) - high) > 1) area.style.setProperty("--h", `${Math.round(high)}px`); tiles(g, P, { x: 0, y: 0 }, across, size, gap, all, label); if (label) { g.fillStyle = NL.C.soft; g.textAlign = "left"; g.textBaseline = "middle"; g.font = `400 13px ${NL.FONT.split("px ")[1]}`; all.forEach(k => g.fillText(short(g, P.labels[k] ?? "", size), (k % across) * (size + gap), Math.floor(k / across) * (size + gap + label) + size + 10)); } },
      { title: P.title || "", height: want + label, label: P.title, tip: P.labels.length ? (u, v) => { const k = Math.floor(u * c.box.w / (size + gap)) + across * Math.floor((1 - v) * c.box.h / (size + gap + label)); return P.labels[k] ? [P.labels[k]] : null; } : null });
    return [c.host];
  };

  const table = P => [P.title ? el("h4", { class: "named" }, P.title) : null, el("div", { class: "table" }, el("table", {}, el("tr", {}, P.columns.map(c => el("th", {}, c))), P.rows.map(r => el("tr", {}, r.map(v => el("td", { class: typeof v === "number" ? "n" : "" }, v === null ? "–" : num(v)))))))];

  const KINDS = { xy, bars, heat, raster, pictures, table };
  // A panel at full size, with its axes, its key and its note.
  NL.panel = P => { const make = KINDS[P.type || (P.series ? "xy" : "")]; if (!make) return el("p", { class: "empty" }, `${P.title || "This chart"} is a kind that only reports can draw. Use nl.show(result) to see it.`); return el("div", { class: "panel" }, make(P), P.note ? el("p", { class: "note" }, P.note) : null); };

  // -- small, on a block: the shape of the data, without axes ---------------------------------------------------------------------
  NL.mini = (g, P, w, h) => {
    const b = { x: 2, y: 3, w: w - 4, h: h - 6 }, type = P.type || "xy"; g.textBaseline = "middle";
    if (type === "xy" && P.series.length) { const [X, Y, lx, ly] = spans(P), px = v => b.x + (v - X[0]) / (X[1] - X[0] || 1) * b.w, py = v => b.y + b.h - (v - Y[0]) / (Y[1] - Y[0] || 1) * b.h; if (Y[0] < 0 && Y[1] > 0 && !P.log_y) NL.line(g, [[b.x, py(0)], [b.x + b.w, py(0)]], NL.C.rule, 1); NL.clip(g, { x: 0, y: 0, w, h }, () => lines(g, P, b, px, py, lx, ly, true)); }
    else if (type === "bars") { const Y = barSpan(P), py = v => b.y + b.h - (v - Y[0]) / (Y[1] - Y[0] || 1) * b.h; if (h > 60 && P.labels.length <= 12) { b.h -= 15; drawBars(g, P, b, py, true); g.fillStyle = NL.C.soft; g.textAlign = "center"; P.labels.forEach((t, i) => g.fillText(short(g, t, b.w / P.labels.length - 2), b.x + b.w * (i + .5) / P.labels.length, h - 7)); } else drawBars(g, P, b, py, true); }
    else if (type === "heat") { g.imageSmoothingEnabled = false; g.drawImage(picture(P, shades(P)), 0, 0, w, h); }
    else if (type === "raster") ticks(g, P, b, true);
    else if (type === "pictures") { const n = P.count, gap = 3; let across = n, size = Math.min(h, w); if (n > 1) { for (let rows = 1; rows < 8; rows++) { size = (h - gap * (rows - 1)) / rows; across = Math.max(1, Math.floor((w + gap) / (size + gap))); if (across * rows >= n || size < 26) break; } } const rows = Math.max(1, Math.floor((h + gap) / (size + gap))), show = Math.min(n, across * rows), wide = Math.min(show, across) * (size + gap) - gap; tiles(g, P, { x: (w - wide) / 2, y: (h - Math.ceil(show / across) * (size + gap) + gap) / 2 }, across, size, gap, Array.from({ length: show }, (_, i) => i), 0); }
    else if (type === "table") { const cols = P.columns.slice(0, Math.max(1, Math.floor(w / 66))), each = w / cols.length, rows = Math.floor(h / 18); g.textAlign = "left"; cols.forEach((c, i) => { g.fillStyle = NL.C.soft; g.fillText(short(g, c, each - 8), i * each + 2, 9); g.fillStyle = NL.C.ink; P.rows.slice(0, rows - 1).forEach((r, k) => g.fillText(short(g, num(r[i]), each - 8), i * each + 2, 27 + k * 18)); }); }
  };
})(globalThis.NL || (globalThis.NL = {}));
