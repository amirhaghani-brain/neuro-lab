// A small editor for the Station: colours, line numbers, mistakes under the line, and numbers that can be dragged.
"use strict";
(NL => {
  const el = NL.el;
  const KEYS = {
    neuro: /(#.*$)|("[^"\n]*")|\b(neuron|cell|like|source|push|rain|run|seed|step|watch|title|fire|when|then|pause|start|noise|scatter|shape|with|from|to|at|for|every|part|on|as|strength|delay|chance|each|near|fade|rise|toward|saturates|learns|tires|slow|again|one|wired|exciting|deaf|if|elif|else|and|or|not|in|look)\b|(<->|->|-\||(?<=\s)--(?=\s)|'|\?)|(±|\b\d+\.?\d*(?:[eE][+-]?\d+)?\b)|\b(ms|mV|nA|pA|uA|nS|uS|mS|Hz|kHz|MOhm|um|pF|uF)\b/gm,
    python: /(#.*$)|("""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|f?r?"(?:\\.|[^"\\\n])*"?|f?r?'(?:\\.|[^'\\\n])*'?)|\b(and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield|None|True|False)\b|(@\w[\w.]*)|(\b\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?\b)|\b(print|range|len|enumerate|zip|sum|min|max|abs|round|list|dict|set|tuple|float|int|str|sorted|np|nl|neurolab)\b/gm,
  };
  KEYS.toml = /(#.*$)|("""[\s\S]*?(?:"""|$)|"(?:\\.|[^"\\\n])*"?)|^(\s*\[+[^\]\n]*\]+)|(=)|(\b\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?\b)|\b(true|false)\b/gm;
  KEYS.learn = KEYS.neuro;
  // Exported programs, which are only read here.
  const NUMBER = String.raw`(\b\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?\b)`, kin = (note, text, words) => new RegExp(`(${note})|(${text})|\\b(${words})\\b|([=+*/<>!&|-]+)|${NUMBER}`, "gm");
  KEYS.code = kin(String.raw`\/\/.*$|\/\*[\s\S]*?\*\/|^#\w+.*$`, String.raw`"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'`, "as|bool|break|const|continue|class|double|else|false|float64|fn|for|func|function|if|import|in|int|let|long|loop|mut|new|package|pub|public|private|return|static|struct|true|use|using|var|void|while");
  KEYS.julia = kin("#.*$", String.raw`"(?:\\.|[^"\\\n])*"`, "function|end|for|while|if|elseif|else|return|const|global|local|true|false|in|break|begin|let");
  KEYS.matlab = kin("%.*$", String.raw`"[^"\n]*"|'[^'\n]*'`, "function|end|for|while|if|elseif|else|return|global|true|false|break");
  KEYS.ode = kin("#.*$", String.raw`"[^"\n]*"`, "par|init|global|if|then|else|done|aux|heav|exp|min|max|mod");
  const CLASS = ["", "note", "text", "word", "mark", "number", "unit"];

  NL.Editor = class {
    constructor({ text = "", lang = "neuro", label = "Code", onChange = () => {}, onLine = () => {}, onRun = () => {}, onSave = null, onDrag = null, readonly = false } = {}) {
      this.lang = lang; this.change = onChange; this.line = 0; this.numbers = []; this.bad = 0; this.onDrag = onDrag; this.marked = new Set();
      this.area = el("textarea", { class: "code-in", spellcheck: "false", autocapitalize: "off", autocomplete: "off", autocorrect: "off", wrap: "off", "aria-label": label, readonly });
      this.back = el("pre", { class: "code-back", "aria-hidden": "true" }); this.gutter = el("div", { class: "code-lines", "aria-hidden": "true" }); this.said = el("div", { class: "code-said", role: "alert" });
      this.box = el("div", { class: "code-box" }, this.gutter, el("div", { class: "code-main" }, this.back, this.area)); this.host = el("div", { class: "editor" }, this.box, this.said);
      const a = this.area; a.value = text; a.addEventListener("input", () => { this.paint(); onChange(a.value); });
      a.addEventListener("scroll", () => { this.back.style.transform = `translate(${-a.scrollLeft}px,${-a.scrollTop}px)`; this.gutter.style.transform = `translateY(${-a.scrollTop}px)`; });
      const where = () => { const n = this.at(a.selectionStart)[0]; if (n !== this.line) { this.line = n; this.paintLines(); onLine(n); } };
      for (const e of ["keyup", "click", "focus"]) a.addEventListener(e, where);
      a.addEventListener("keydown", e => {
        const put = t => document.execCommand("insertText", false, t), s = a.selectionStart, z = a.selectionEnd, v = a.value;
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); onRun(); return; } if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (onSave) onSave(); return; }
        if (e.key === "Escape") { this.free = true; return; } if (e.key !== "Tab") this.free = false; const from = v.lastIndexOf("\n", s - 1) + 1, step = lang === "python" ? "    " : "  ";
        if (e.key === "Tab" && !this.free) { e.preventDefault(); if (s !== z || e.shiftKey) { const to = v.indexOf("\n", z - 1) < 0 ? v.length : v.indexOf("\n", z - 1), t = v.slice(from, to).split("\n").map(l => e.shiftKey ? l.replace(new RegExp(`^ {1,${step.length}}`), "") : l ? step + l : l).join("\n"); a.setSelectionRange(from, to); put(t); a.setSelectionRange(from, from + t.length); } else put(step); }
        else if (e.key === "Enter") { const l = v.slice(from, s), ind = /^\s*/.exec(l)[0], more = lang === "python" ? /:\s*(#.*)?$/.test(l) : ["neuro", "learn"].includes(lang) && (/^neuron\b/.test(l) || /^\s*(if|elif|else|for)\b/.test(l)); e.preventDefault(); put("\n" + ind + (more ? step : "")); }
        else if ((e.ctrlKey || e.metaKey) && e.key === "/") { e.preventDefault(); const to = v.indexOf("\n", z) < 0 ? v.length : v.indexOf("\n", z), rows = v.slice(from, to).split("\n"), all = rows.every(l => /^\s*#|^\s*$/.test(l)), t = rows.map(l => !l.trim() ? l : all ? l.replace(/# ?/, "") : l.replace(/^(\s*)/, "$1# ")).join("\n"); a.setSelectionRange(from, to); put(t); }
      });
      // Numbers: press one and pull it to the right or to the left.
      a.addEventListener("pointermove", e => { if (this.pulling) return; const n = this.number(e); a.style.cursor = n ? "ew-resize" : ""; this.over(n); }); a.addEventListener("pointerleave", () => { if (!this.pulling) this.over(null); });
      a.addEventListener("pointerdown", e => {
        const n = e.button === 0 && !readonly && this.number(e); if (!n) return; const x0 = e.clientX, was = n.shown, digits = Math.max(0, (/\.(\d+)/.exec(n.text) || ["", ""])[1].length), size = Math.max(Math.abs(was), .1), fine = 10 ** Math.floor(Math.log10(size)) / 100; let moved = false, last = was;
        const move = q => { const d = q.clientX - x0; if (!moved && Math.abs(d) < 4) return; if (!moved) { moved = true; this.pulling = n; a.style.userSelect = "none"; document.body.classList.add("pulling"); } q.preventDefault(); const step = fine * (q.shiftKey ? .1 : 1) * 2, places = Math.max(digits, -Math.floor(Math.log10(step) + 1e-9)); last = +(Math.round((was + d * step * .5) / step) * step).toFixed(Math.min(6, places)); if (n.shown > 0 && was > 0 && last <= 0 && n.positive !== false) last = +step.toFixed(6); const t = String(+last.toFixed(6)); this.show(n, t); if (this.onDrag) this.onDrag(n, last); };
        const up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); document.body.classList.remove("pulling"); a.style.userSelect = ""; if (!moved) return; const [s, z] = n.range; this.pulling = null; this.back.classList.remove("live"); a.focus({ preventScroll: true }); a.setSelectionRange(s, z); document.execCommand("insertText", false, String(+last.toFixed(6))); a.setSelectionRange(s, s); this.over(null); };
        addEventListener("pointermove", move); addEventListener("pointerup", up);
      });
      this.paint();
    }
    get text() { return this.area.value; }
    set(text, lang) { if (lang) this.lang = lang; this.area.value = text; this.area.scrollTop = 0; this.line = 0; this.fail(0); this.paint(); }
    at(k) { const before = this.text.slice(0, k), line = before.split("\n").length; return [line, k - before.lastIndexOf("\n") - 1]; }
    spot(line, col = 0) { let k = 0; const rows = this.text.split("\n"); for (let i = 0; i < line - 1 && i < rows.length; i++) k += rows[i].length + 1; return k + col; }
    metrics() { if (!this.wide) { const probe = el("span", { css: { visibility: "hidden", position: "absolute" } }, "0".repeat(100)); this.back.append(probe); this.wide = probe.getBoundingClientRect().width / 100; this.high = parseFloat(getComputedStyle(this.area).lineHeight); this.pad = [parseFloat(getComputedStyle(this.area).paddingLeft), parseFloat(getComputedStyle(this.area).paddingTop)]; probe.remove(); } return [this.wide, this.high, ...this.pad]; }
    number(e) {
      if (!this.numbers.length) return null; const [w, h, px, py] = this.metrics(), r = this.area.getBoundingClientRect(), col = (e.clientX - r.left + this.area.scrollLeft - px) / w, line = Math.floor((e.clientY - r.top + this.area.scrollTop - py) / h) + 1;
      const n = this.numbers.find(q => q.line === line && col >= q.from - .3 && col <= q.to + .3); if (!n) return null; const s = this.spot(n.line, n.from), text = this.text.slice(s, s + n.to - n.from); return /^[+-]?[\d.eE+-]+$/.test(text) ? { ...n, range: [s, s + text.length], text, shown: parseFloat(text) } : null;
    }
    over(n) { const key = n ? n.range[0] : -1; if (key === this.hot) return; this.hot = key; this.hotTo = n ? n.range[1] : -1; this.paint(); }
    show(n, t) { this.back.classList.add("live"); this.draw(this.text.slice(0, n.range[0]) + t + this.text.slice(n.range[1]), [n.range[0], n.range[0] + t.length]); }
    paint() { this.draw(this.text, this.hot >= 0 ? [this.hot, this.hotTo] : null); this.paintLines(); }
    draw(text, hot) {
      const re = KEYS[this.lang] || KEYS.python, out = []; let k = 0; re.lastIndex = 0;
      const put = (t, c, from) => { if (hot && from < hot[1] && from + t.length > hot[0]) { const a = Math.max(0, hot[0] - from), b = Math.min(t.length, hot[1] - from); if (a) out.push(el("span", { class: c }, t.slice(0, a))); out.push(el("span", { class: `${c} pull` }, t.slice(a, b))); if (b < t.length) out.push(el("span", { class: c }, t.slice(b))); } else out.push(c ? el("span", { class: c }, t) : t); };
      for (const q of text.matchAll(re)) { if (!q[0]) continue; if (q.index > k) put(text.slice(k, q.index), "", k); const n = q.slice(1).findIndex(x => x !== undefined) + 1, own = n === 3 && ["neuro", "learn"].includes(this.lang) && new RegExp(`\\b${q[0]}\\s*=`).test(text); put(q[0], own ? "" : CLASS[n], q.index); k = q.index + q[0].length; }
      if (k < text.length) put(text.slice(k), "", k); this.back.replaceChildren(...out, "\n\n");
    }
    paintLines() { const n = this.text.split("\n").length; if (this.gutter.childElementCount !== n) this.gutter.replaceChildren(...Array.from({ length: n }, (_, i) => el("i", {}, String(i + 1)))); [...this.gutter.children].forEach((e, i) => e.className = i + 1 === this.bad ? "bad" : this.marked.has(i + 1) ? "marked" : i + 1 === this.line ? "here" : ""); }
    mark(lines) { this.marked = new Set(lines); this.paintLines(); }
    fail(line, message = "") { this.bad = line; this.said.replaceChildren(...(message ? [NL.icon("warn"), el("p", {}, line ? el("b", {}, `Line ${line}: `) : null, message)] : [])); this.said.classList.toggle("on", !!message); this.paintLines(); }
    go(line) { this.area.focus({ preventScroll: true }); const k = this.spot(line); this.area.setSelectionRange(k, k); const [, h] = this.metrics(); const y = (line - 1) * h; if (y < this.area.scrollTop || y > this.area.scrollTop + this.area.clientHeight - 2 * h) this.area.scrollTop = Math.max(0, y - this.area.clientHeight / 3); this.line = line; this.paintLines(); }
  };
})(globalThis.NL || (globalThis.NL = {}));
