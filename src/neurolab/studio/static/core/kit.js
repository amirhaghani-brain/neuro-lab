// The small things every page of the Studio is made of: elements, numbers, colours, canvases and controls.
"use strict";
window.NL = Object.assign(window.NL || {}, { pages: {}, lessons: [], data: {} });

(() => {
  // -- elements -----------------------------------------------------------------------------------
  // Text always goes in as text, never as markup, wherever it came from.
  NL.el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [name, value] of Object.entries(attrs)) {
      if (value == null || value === false) continue;
      if (name.startsWith("on")) e.addEventListener(name.slice(2), value);
      else if (name === "class") e.className = value;
      else if (name === "css") for (const [k, v] of Object.entries(value)) e.style.setProperty(k, v);
      else if (name in e && typeof value === "boolean") e[name] = value;
      else e.setAttribute(name, value === true ? "" : value);
    }
    e.append(...kids.flat(Infinity).filter(k => k != null && k !== false));
    return e;
  };
  const el = NL.el;

  const STROKES = {
    home: "M4 11 12 4l8 7M6 9.5V20h12V9.5M10 20v-6h4v6",
    learn: "M3 9l9-4 9 4-9 4zM7 11v5c3 2.4 7 2.4 10 0v-5M21 9v6",
    neuron: "M2 13h5l2-8 4 15 3-9 1.5 2H22",
    phase: "M4 4v16h16M7 15c1-9 5-9 6-4s4 4 6-5",
    network: "M6 7a2 2 0 1 0 0-.01M18 7a2 2 0 1 0 0-.01M12 18a2 2 0 1 0 0-.01M8 7h8M7 8.7l4 7.6M17 8.7l-4 7.6",
    brain: "M12 5c-2-2-6-1-6 2-3 1-3 5-1 6-1 3 2 5 4 4 1 2 3 2 3 0zM12 5c2-2 6-1 6 2 3 1 3 5 1 6 1 3-2 5-4 4-1 2-3 2-3 0z",
    wiring: "M5 6v.01M12 4v.01M19 7v.01M4 14v.01M20 15v.01M8 20v.01M16 20v.01M11.500 12v.01M5 6l6.500 6M12 4l-.500 8M19 7l-7.500 5M4 14l7.500-2M20 15l-8.500-3M8 20l3.500-8M16 20l-4.500-8",
    nerve: "M2 17h4m2 0h5m2 0h7M7 15v4M14 15v4M12 3v6M9.5 9h5M12 12v.01",
    record: "M3 12h3l1-3 2 6 2-9 2 12 2-8 1 2h5",
    decode: "M4 6h6v6H4zM14 12h6v6h-6zM10 9h2a3 3 0 0 1 3 3M4 18h5",
    tools: "M4 7h10M18 7h2M4 12h2M10 12h10M4 17h8M16 17h4M16 5v4M8 10v4M14 15v4",
    results: "M4 5h16v14H4zM4 9h16M8 13h8M8 16h5",
    models: "M8 4c-3 0-1 7-4 8 3 1 1 8 4 8M16 4c3 0 1 7 4 8-3 1-1 8-4 8M10 10l4 4M14 10l-4 4",
    files: "M6 3h8l4 4v14H6zM14 3v4h4M9 13h6M9 16h4",
    guide: "M12 6c-2-2-5-2-8-1.500v13C7 17 10 17 12 19c2-2 5-2 8-1.500v-13C17 4 14 4 12 6zM12 6v13",
    search: "M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15.500 15.500 20 20",
    right: "M4 5h16v14H4zM13 5v14", down: "M4 5h16v14H4zM4 13h16", below: "M12 5v14M6 13l6 6 6-6", choose: "M7 10l5 5 5-5", go: "M5 12h14M13 6l6 6-6 6", close: "M6 6l12 12M18 6 6 18", send: "M3 12h11M9 7l5 5-5 5M18 5v14", back: "M19 12H5M11 6l-6 6 6 6", you: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4.500 20c.500-4 3.500-6 7.500-6s7 2 7.500 6", plus: "M12 5v14M5 12h14",
    link: "M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1",
    out: "M13 4h7v7M20 4l-9 9M18 14v6H4V6h6", grow: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5", shrink: "M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5",
    play: "M7 4.500v15l12-7.500z", pause: "M8 5v14M16 5v14", stop: "M6 6h12v12H6z", again: "M5 12a7 7 0 1 1 2 5M5 18v-4h4",
    copy: "M8 8h11v12H8zM5 16V4h11", check: "M4 12.500l5 5L20 6.500", warn: "M12 4 2.500 20h19zM12 10v4M12 17v.01", more: "M5 12v.01M12 12v.01M19 12v.01",
    desk: "M4 5h16v14H4zM12 5v14M12 12h8", menu: "M4 7h16M4 12h16M4 17h16", trash: "M5 7h14M10 4h4M7 7l1 13h8l1-13M10 11v5M14 11v5", down2: "M12 4v12M7 11l5 5 5-5M5 20h14",
    wave: "M2 12c2.500-9 5.500-9 8 0s5.500 9 8 0l2-5", rain: "M5 5v5M5 14v5M10 8v4M10 16v3M15 4v6M15 14v3M20 7v3M20 13v6", table: "M4 5h16v14H4zM4 10h16M4 14.500h16M10 5v14", equation: "M5 19c3 0 3-14 7-14M5 11h7M14 12l6 7M20 12l-6 7", script: "M9 7l-5 5 5 5M15 7l5 5-5 5", filter: "M3 17c5 0 3-10 8-10h2c5 0 3 10 8 10",
    rate: "M3 18h18M5 18c4 0 4-11 7-11s3 11 7 11", synapse: "M3 17h3c1 0 1-10 2-10 2 0 3 10 13 10", find: "M3 15h4l2-9 2 9h10M3 9.500h2M13 9.500h2M18 9.500h2", sort: "M4 7h9M4 12h9M4 17h9M17 6v12M14.500 15.500 17 18l2.500-2.500", columns: "M5 4v16M10 4v16M15 4v16M20 4v16", digits: "M4 6h3v12M11 7c4-3 6 2 3 5l-3.500 6H17M20 6v.01", pen: "M4 20l1-5L16 4l4 4L9 19zM14 6l4 4",
    pictures: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.500 9v.01", examples: "M4 5h7v6H4zM4 13h7v6H4zM14 8h6M14 16h4M18 14.500l2 1.500-2 1.500", train: "M5 6v.01M5 12v.01M5 18v.01M12 9v.01M12 15v.01M19 12v.01M6 6.500l5 2M6 12l5-2.500M6 12l5 2.500M6 17.500l5-2M13 9.500l5 2M13 14.500l5-2", decide: "M4 17V9l4 4 4-7 4 7 4-4v8zM4 20h16", chart: "M4 4v16h16M7 15l4-5 3 3 5-7", spectrum: "M4 20V10M8 20V5M12 20v-8M16 20v-4M20 20v-2",
    compare: "M8 6h12M4 12h16M4 18h9M4 6h.01M20 18h-3", note: "M5 4h14v11l-5 5H5zM14 20v-5h5", group: "M4 4h7v7H4zM13 13h7v7h-7zM11 7.500h5.500V13", undo: "M8 5 4 9l4 4M4 9h10a5 5 0 0 1 0 10H9", redo: "M16 5l4 4-4 4M20 9H10a5 5 0 0 0 0 10h5", fit: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5M9 9h6v6H9z", minus: "M5 12h14", tidy: "M4 5h6v5H4zM4 14h6v5H4zM15 9.500h5v5h-5zM10 7.500h2.500v9H10M12.500 12H15", eye: "M2 12c4-8 16-8 20 0-4 8-16 8-20 0zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
    sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.500 1.500M17.500 17.500 19 19M5 19l1.500-1.500M17.500 6.500 19 5",
  };
  NL.icon = name => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "icon"); svg.setAttribute("aria-hidden", "true"); if (["back", "go", "send"].includes(name)) svg.dataset.way = "";   // turns round from right to left
    path.setAttribute("d", STROKES[name] || STROKES.more); svg.append(path);
    return svg;
  };
  NL.button = (label, onclick, { icon, kind = "", title, pressed, id, disabled } = {}) => el("button", {
    type: "button", id, class: `btn ${kind}${icon && !label ? " only" : ""}`, onclick, title, disabled, "aria-label": label ? null : title, "aria-pressed": pressed == null ? null : String(pressed),
  }, icon ? NL.icon(icon) : null, label ? el("span", {}, label) : null);

  // -- numbers ------------------------------------------------------------------------------------
  NL.num = (v, digits = 3) => {
    if (v == null || (typeof v === "number" && !isFinite(v))) return "–";
    if (typeof v !== "number") return String(v);
    if (v === 0) return "0";
    if (Number.isInteger(v) && Math.abs(v) < 1e6 || Math.abs(v) >= 1000) return Math.round(v).toLocaleString("en-GB").replace("-", "−");
    return String(+v.toPrecision(digits)).replace("-", "−");
  };
  NL.plain = (v, digits = 5) => String(+(+v).toPrecision(digits));   // for a command line: no thousands, no typographic minus
  const num = NL.num;
  NL.clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  NL.nice = (lo, hi, n) => {
    const raw = (hi - lo) / n;
    if (!(raw > 0) || !isFinite(raw)) return [];
    const m = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].find(q => q * m >= raw * 0.999) * m, out = [];
    for (let v = Math.ceil(lo / s - 1e-9) * s; v <= hi + s * 1e-6; v += s) out.push(+v.toPrecision(12));
    return out;
  };

  // Random numbers that can be repeated: the same seed gives the same numbers.
  NL.lots = seed => {
    let a = (seed * 2654435761) >>> 0 || 1;
    const next = () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    let spare = null;
    next.normal = () => {
      if (spare !== null) { const s = spare; spare = null; return s; }
      const r = Math.sqrt(-2 * Math.log(1 - next())), t = 2 * Math.PI * next();
      spare = r * Math.sin(t);
      return r * Math.cos(t);
    };
    next.poisson = mean => {
      if (mean > 40) return Math.max(0, Math.round(mean + Math.sqrt(mean) * next.normal()));
      const stop = Math.exp(-mean); let k = 0, p = next();
      while (p > stop) { k++; p *= next(); }
      return k;
    };
    return next;
  };

  // -- colours ------------------------------------------------------------------------------------
  const NAMES = ["bg", "panel", "raise", "press", "rule", "edge", "ink", "soft", "a", "b", "c", "d", "good", "warn", "bad"], themed = new Set();
  NL.C = {};
  NL.colours = () => {
    const probe = el("i"); document.body.append(probe);
    for (const n of NAMES) { probe.style.color = `var(--${n})`; NL.C[n] = getComputedStyle(probe).color; }
    probe.remove();
    themed.forEach(f => f());
  };
  NL.onTheme = f => { themed.add(f); return () => themed.delete(f); };
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => NL.colours());
  new MutationObserver(() => NL.colours()).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  NL.calm = matchMedia("(prefers-reduced-motion: reduce)");
  NL.fade = (colour, alpha) => { const v = colour.match(/[\d.]+/g); return `rgba(${v[0]},${v[1]},${v[2]},${alpha})`; };

  // -- canvases -----------------------------------------------------------------------------------
  NL.FONT = '12.5px "Plex Sans","IBM Plex Sans",system-ui,sans-serif';
  NL.sheet = canvas => {
    const r = Math.min(devicePixelRatio || 1, 2), w = canvas.clientWidth, h = canvas.clientHeight;
    if (canvas.width !== Math.round(w * r) || canvas.height !== Math.round(h * r)) { canvas.width = Math.round(w * r); canvas.height = Math.round(h * r); }
    const g = canvas.getContext("2d");
    g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); g.font = NL.FONT; g.lineJoin = "round"; g.lineCap = "round";
    return [g, w, h];
  };
  // Axes with quiet lines. X and Y are [low, high]; the box is where data goes.
  NL.axes = (g, b, X, Y, { xlabel = "", ylabel = "", xticks, yticks, xtext = num, ytext = num, vertical = false, zero = false } = {}) => {
    const C = NL.C, px = v => b.x + (v - X[0]) / (X[1] - X[0]) * b.w, py = v => b.y + b.h - (v - Y[0]) / (Y[1] - Y[0]) * b.h;
    g.lineWidth = 1; g.textBaseline = "middle";
    const ys = yticks || NL.nice(Y[0], Y[1], NL.clamp(b.h / 52, 2, 7)), xs = xticks || NL.nice(X[0], X[1], Math.max(2, b.w / 86));
    g.strokeStyle = C.rule; g.beginPath();
    for (const v of ys) { const y = Math.round(py(v)) + .5; g.moveTo(b.x, y); g.lineTo(b.x + b.w, y); }
    if (vertical) for (const v of xs) { const x = Math.round(px(v)) + .5; g.moveTo(x, b.y); g.lineTo(x, b.y + b.h); }
    g.stroke();
    if (zero && Y[0] < 0 && Y[1] > 0) { g.strokeStyle = C.edge; g.beginPath(); g.moveTo(b.x, Math.round(py(0)) + .5); g.lineTo(b.x + b.w, Math.round(py(0)) + .5); g.stroke(); }
    g.fillStyle = C.soft; g.textAlign = "right";
    for (const v of ys) g.fillText(ytext(v), b.x - 8, py(v));
    const room = xlabel ? g.measureText(xlabel).width + 14 : 0;
    g.textAlign = "center";
    for (const v of xs) { const x = px(v), t = xtext(v); if (x + g.measureText(t).width / 2 < b.x + b.w - room) g.fillText(t, x, b.y + b.h + 14); }
    g.textAlign = "right"; if (xlabel) g.fillText(xlabel, b.x + b.w, b.y + b.h + 14);
    g.textAlign = "left"; if (ylabel) g.fillText(ylabel, 2, Math.max(8, b.y - 15));
    return [px, py];
  };
  NL.clip = (g, b, draw) => { g.save(); g.beginPath(); g.rect(b.x, b.y, b.w, b.h); g.clip(); draw(); g.restore(); };
  NL.line = (g, points, colour, width = 1.8, dash) => {
    g.strokeStyle = colour; g.lineWidth = width; if (dash) g.setLineDash(dash);
    g.beginPath(); let up = true;
    for (const p of points) { if (!p || !isFinite(p[1])) { up = true; continue; } if (up) g.moveTo(p[0], p[1]); else g.lineTo(p[0], p[1]); up = false; }
    g.stroke(); if (dash) g.setLineDash([]);
  };
  NL.dot = (g, x, y, r, fill, ring, width = 2) => { g.beginPath(); g.arc(x, y, r, 0, 7); if (fill) { g.fillStyle = fill; g.fill(); } if (ring) { g.strokeStyle = ring; g.lineWidth = width; g.stroke(); } };
  NL.tag = (g, text, x, y, { colour = NL.C.ink, align = "left", back = true } = {}) => {
    g.textAlign = align; g.textBaseline = "middle"; const w = g.measureText(text).width, left = align === "left" ? x : align === "right" ? x - w : x - w / 2;
    if (back) { g.fillStyle = NL.fade(NL.C.panel, .86); g.beginPath(); g.roundRect(left - 5, y - 9.5, w + 10, 19, 4); g.fill(); }
    g.fillStyle = colour; g.fillText(text, x, y);
  };

  // A chart: a canvas with a caption, redrawn when it changes size or colour.
  NL.chart = (draw, { title = "", note = null, height = null, label = "", tall = false, tip = null } = {}) => {
    const canvas = el("canvas", { role: "img", "aria-label": label || title }), said = el("div", { class: "tip", role: "status" });
    const head = title || note ? el("figcaption", {}, el("span", {}, title), note ? el("small", {}, note) : null) : null;
    const host = el("figure", { class: `chart${tall ? " tall" : ""}`, css: height ? { "--h": `${height}px` } : {} }, head, el("div", { class: "area" }, canvas, said));
    const chart = {
      host, canvas, box: { x: 0, y: 0, w: 1, h: 1 },
      draw() { const [g, w, h] = NL.sheet(canvas); if (w > 30 && h > 20) draw(g, w, h, chart); },
      title(text) { if (head) head.firstChild.textContent = text; },
      // Where a pointer is, in the units of the last axes: set by a chart that wants it.
      at(e) { const r = canvas.getBoundingClientRect(), b = chart.box; return [(e.clientX - r.left - b.x) / b.w, 1 - (e.clientY - r.top - b.y) / b.h, e.clientX - r.left, e.clientY - r.top]; },
      close() { watch.disconnect(); off(); },
    };
    const watch = new ResizeObserver(() => chart.draw()), off = NL.onTheme(() => chart.draw());
    watch.observe(canvas);
    if (tip) {
      canvas.addEventListener("pointermove", e => {
        const [u, v, x, y] = chart.at(e), lines = u >= -.02 && u <= 1.02 && v >= -.05 && v <= 1.05 ? tip(NL.clamp(u, 0, 1), NL.clamp(v, 0, 1)) : null;
        said.style.opacity = lines ? 1 : 0; if (!lines) return;
        said.replaceChildren(...lines.map(t => el("div", {}, t)));
        said.style.left = NL.clamp(x + 14, 0, canvas.clientWidth - said.offsetWidth) + "px"; said.style.top = Math.max(0, y - said.offsetHeight - 10) + "px";
      });
      canvas.addEventListener("pointerleave", () => said.style.opacity = 0);
    }
    return chart;
  };
  NL.key = items => el("div", { class: "key" }, items.map(([text, colour, dash]) => el("span", {}, el("i", { css: { "--k": `var(--${colour})` }, class: dash ? "dash" : "" }), text)));

  // Holds a pointer on a canvas until it is let go: for everything that can be dragged.
  NL.drag = (target, { start, move, end, cursor }) => {
    let on = false;
    target.style.touchAction = "none"; if (cursor) target.style.cursor = cursor;
    target.addEventListener("pointerdown", e => { if (e.button) return; if (start && start(e) === false) return; on = true; target.setPointerCapture(e.pointerId); if (move) move(e); e.preventDefault(); target.focus({ preventScroll: true }); });
    target.addEventListener("pointermove", e => { if (on && move) move(e); });
    for (const n of ["pointerup", "pointercancel"]) target.addEventListener(n, e => { if (!on) return; on = false; if (end) end(e); });
  };

  // -- controls -----------------------------------------------------------------------------------
  let made = 0;
  // A knob: drag it, use the arrow keys, or type a number. Double click brings its usual value back.
  NL.slider = ({ label, help = "", low, high, value, usual = value, unit = "", step = null, log = false, digits = 3, onInput = () => {}, short = "" }) => {
    const id = `k${++made}`, into = v => log ? Math.log(v) : v, from = v => log ? Math.exp(v) : v;
    let now = value;
    const shown = unit && unit !== "a.u." ? ` ${unit}` : "";
    const range = el("input", { type: "range", id, min: into(low), max: into(high), step: step && !log ? step : "any", value: into(value), title: help });
    const field = el("input", { type: "text", inputmode: "decimal", class: "typed", "aria-label": `${label}, value`, value: num(value, digits) });
    const host = el("div", { class: "knob" }, el("label", { for: id }, short ? el("b", {}, short) : null, short ? ` ${label}` : label), el("span", { class: "value" }, field, shown ? el("i", {}, shown) : null), range);
    const paint = () => {
      const part = (into(now) - into(low)) / (into(high) - into(low)) * 100;
      range.style.setProperty("--p", NL.clamp(part, 0, 100) + "%"); field.value = num(now, digits); field.style.width = `calc(${Math.max(2, field.value.length)}ch + 11px)`;
      host.classList.toggle("changed", usual != null && Math.abs(now - usual) > 1e-9 * (1 + Math.abs(usual)));
    };
    range.addEventListener("input", () => { now = +from(+range.value).toPrecision(4); if (step && !log) now = +(Math.round(now / step) * step).toPrecision(8); paint(); onInput(now); });
    host.addEventListener("dblclick", e => { if (e.target !== field && usual != null) { control.set(usual); onInput(now); } });
    const take = () => { const v = parseFloat(field.value.replace("−", "-").replace(/,/g, "")); if (isFinite(v)) { now = v; if (v < low || v > high) { range.min = Math.min(into(low), into(v)); range.max = Math.max(into(high), into(v)); } range.value = into(now); onInput(now); } paint(); };
    field.addEventListener("change", take); field.addEventListener("focus", () => field.select());
    field.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); take(); field.select(); } });
    const control = { host, range, get value() { return now; }, set(v, base) { now = v; if (base !== undefined) usual = base; range.value = into(v); paint(); }, enable(on) { range.disabled = field.disabled = !on; } };
    paint();
    return control;
  };
  NL.segment = ({ label, options, value, onChange, quiet = false }) => {
    const name = `s${++made}`;
    const host = el("fieldset", { class: "segment" }, el("legend", { class: quiet ? "hidden" : "" }, label), el("div", {}, options.map(([key, text, title]) =>
      el("label", { title }, el("input", { type: "radio", name, value: key, checked: key === value, onchange: () => onChange(key) }), el("span", {}, text)))));
    return { host, set(v) { host.querySelectorAll("input").forEach(i => { i.checked = i.value === String(v); }); }, get value() { return (host.querySelector("input:checked") || {}).value; } };
  };
  NL.select = ({ label, options, value, onChange, quiet = false }) => {
    const id = `c${++made}`, add = o => Array.isArray(o[1]) ? el("optgroup", { label: o[0] }, o[1].map(add)) : el("option", { value: o[0] }, o[1]);
    const pick = el("select", { id, onchange: () => onChange && onChange(pick.value) }, options.map(add));
    if (value != null) pick.value = value;
    return { host: el("div", { class: "field" }, el("label", { for: id, class: quiet ? "hidden" : "" }, label), pick), pick, get value() { return pick.value; }, set(v) { pick.value = v; }, fill(some, v) { pick.replaceChildren(...some.map(add)); if (v != null) pick.value = v; } };
  };
  NL.toggle = ({ label, value = false, onChange, help = "" }) => {
    const box = el("input", { type: "checkbox", role: "switch", checked: value, onchange: () => onChange && onChange(box.checked) });
    return { host: el("label", { class: "toggle", title: help }, box, el("i"), el("span", {}, label)), get value() { return box.checked; }, set(v) { box.checked = v; } };
  };
  NL.stat = (label, value = "–", unit = "") => {
    const strong = el("b", {}, value), small = el("small", {}, unit);
    return { host: el("div", { class: "stat" }, el("span", {}, label), el("p", {}, strong, small)), set(v, u) { const t = typeof v === "number" ? num(v) : v; if (strong.textContent !== t) strong.textContent = t; if (u !== undefined && small.textContent !== u) small.textContent = u; } };
  };
  NL.box = (title, ...kids) => el("section", { class: "box" }, title ? el("h2", {}, title) : null, ...kids);
  NL.command = (get, { run } = {}) => {
    const code = el("code"), copy = NL.button("", () => navigator.clipboard.writeText(code.textContent).then(() => { copy.classList.add("done"); setTimeout(() => copy.classList.remove("done"), 1200); }, () => {}), { icon: "copy", title: "Copy the command", kind: "quiet" });
    const host = el("div", { class: "command" }, code, copy, run ? NL.button("Run", () => run(code.textContent), { icon: "play", kind: "quiet" }) : null);
    const paint = () => { const t = get(); if (code.textContent !== t) code.textContent = t; };
    paint();
    return { host, paint };
  };

  // -- time ---------------------------------------------------------------------------------------
  // Calls TICK(ms since the last call) for as long as the page is on the screen and not paused.
  NL.loop = tick => {
    let asked = 0, last = 0, wanted = false, seen = true;
    const run = now => { asked = requestAnimationFrame(run); const gone = Math.min(60, now - last); last = now; tick(gone, now); };
    const settle = () => { const on = wanted && seen; if (on && !asked) { last = performance.now(); asked = requestAnimationFrame(run); } if (!on && asked) { cancelAnimationFrame(asked); asked = 0; } };
    return { start() { wanted = true; settle(); }, stop() { wanted = false; settle(); }, show(on) { seen = on; settle(); }, get on() { return wanted; } };
  };
  NL.later = (f, wait = 120) => { let t = 0; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), wait); }; };
})();
