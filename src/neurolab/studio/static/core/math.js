// Formulas: read them, write them as mathematics, and work out their numbers. Lessons, documentation and the Station share this.
"use strict";
(NL => {
  const NS = "http://www.w3.org/1998/Math/MathML", m = (tag, ...kids) => { const e = document.createElementNS(NS, tag); e.append(...kids.flat().filter(k => k != null)); return e; };
  const GREEK = Object.fromEntries("alpha α beta β gamma γ delta δ epsilon ε eta η theta θ kappa κ lambda λ mu μ nu ν pi π rho ρ sigma σ tau τ phi φ chi χ psi ψ omega ω Delta Δ Gamma Γ Omega Ω Sigma Σ inf ∞ infty ∞".split(" ").reduce((o, w, i, a) => i % 2 ? o : [...o, [w, a[i + 1]]], []));

  // -- reading ------------------------------------------------------------------------------------------
  const cache = new Map();
  const read = text => {
    if (cache.has(text)) return cache.get(text);
    const T = []; const re = /\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|(d(2?)([A-Za-zα-ω]\w*)\/d([a-z][A-Za-z]*)(2?)\b)|([A-Za-zα-ωΑ-Ω∞]\w*'?)|(>=|<=|==|!=|\*\*|->|[-+*/^(),<>=~·]))/gy; let k = 0;
    while (k < text.length) { re.lastIndex = k; const q = re.exec(text); if (!q) { if (/^\s*$/.test(text.slice(k))) break; throw new Error(`I cannot read '${text.slice(k)}'`); } T.push(q[1] ? { t: "num", v: +q[1], raw: q[1] } : q[2] ? { t: "rate", n: q[4], by: q[5], twice: !!q[3] } : q[7] ? (q[7].endsWith("'") ? { t: "rate", n: q[7].slice(0, -1), by: "t" } : { t: "name", n: q[7] }) : { t: "op", o: q[8] === "**" ? "^" : q[8] === "·" ? "*" : q[8], dot: q[8] === "·" }); k = re.lastIndex; }
    let i = 0; const is = o => T[i] && T[i].t === "op" && T[i].o === o, eat = o => { if (!is(o)) throw new Error(`I expected '${o}' in '${text}'`); i++; };
    const atom = () => {
      const q = T[i]; if (!q) throw new Error(`'${text}' stops too early`);
      if (q.t === "op") { if (q.o === "(") { i++; const e = level(0); eat(")"); return { t: "group", a: e }; } if (q.o === "-") { i++; return { t: "neg", a: mul1(level(3)) }; } if (q.o === "+") { i++; return level(3); } throw new Error(`I did not expect '${q.o}' in '${text}'`); }
      i++; if (q.t === "name" && is("(")) { i++; const args = []; while (!is(")")) { args.push(level(0)); if (!is(")")) eat(","); } eat(")"); return { t: "call", f: q.n, args }; } return q;
    }, mul1 = e => e;
    const LEVELS = [["=", "~", "->"], ["<", ">", "<=", ">=", "==", "!="], ["+", "-"], ["*", "/"]];
    const power = () => { let a = atom(); if (is("^")) { i++; const b = is("-") ? (i++, { t: "neg", a: power() }) : power(); a = { t: "bin", o: "^", a, b }; } return a; };
    const level = n => { if (n > 3) return power(); let a = n === 2 && is("-") ? (i++, { t: "neg", a: level(3) }) : level(n + 1); while (T[i] && T[i].t === "op" && LEVELS[n].includes(T[i].o)) { const { o, dot } = T[i++]; a = { t: "bin", o, dot, a, b: level(n + 1) }; } return a; };
    const tree = level(0); if (i < T.length) throw new Error(`I cannot read '${text}'`);
    cache.set(text, tree); if (cache.size > 800) cache.delete(cache.keys().next().value); return tree;
  };
  const bare = a => { while (a.t === "group") a = a.a; return a; };

  // -- working out ----------------------------------------------------------------------------------------
  const run = (a, env) => {
    switch (a.t) {
      case "num": return a.v; case "name": if (a.n in env) { const v = env[a.n]; return typeof v === "object" ? run(v, env) : v; } if (a.n === "pi") return Math.PI; return NaN; case "rate": return env[a.n + "'"] ?? NaN; case "group": return run(a.a, env); case "neg": return -run(a.a, env);
      case "call": { const f = NL.F[a.f] || Math[a.f]; return f ? f(...a.args.map(x => run(x, env))) : NaN; }
      default: { const x = run(a.a, env), y = run(a.b, env); switch (a.o) { case "+": return x + y; case "-": return x - y; case "*": return x * y; case "/": return x / y; case "^": return Math.pow(x, y); case ">": return x > y; case "<": return x < y; case ">=": return x >= y; case "<=": return x <= y; default: return y; } }
    }
  };
  const names = (a, out = new Set()) => { if (a.t === "name") out.add(a.n); else if (a.t === "call") a.args.forEach(x => names(x, out)); else { if (a.a) names(a.a, out); if (a.b) names(a.b, out); } return out; };

  // -- writing ----------------------------------------------------------------------------------------------
  const word = (n, cls) => { const e = m("mi", GREEK[n] || n); if (n.length > 1 && !GREEK[n]) e.setAttribute("mathvariant", "normal"); if (cls) e.setAttribute("class", cls); return e; };
  const symbol = (n, kind) => {
    let base = n, low = null; const inf = /^([a-z]|tau|alpha|beta)_?inf$/.exec(n); if (inf) return m("msub", word(inf[1], kind), m("mo", "∞"));
    const cut = n.indexOf("_"); if (cut > 0 && cut < n.length - 1) { base = n.slice(0, cut); low = n.slice(cut + 1); } else { const q = /^([a-zA-Z]|tau|alpha|beta)([A-Z0-9]\w*|(?<=^tau)[a-z]\w*)$/.exec(n); if (q && !GREEK[n]) { base = q[1]; low = q[2]; } }
    return low ? m("msub", word(base, kind), low.length > 1 && !GREEK[low] ? m("mtext", low.replace(/_/g, " ")) : /^\d+$/.test(low) ? m("mn", low) : word(low)) : word(base, kind);
  };
  const number = v => { const t = NL.num(v, 3); return t.startsWith("−") ? m("mrow", m("mo", "("), m("mn", t), m("mo", ")")) : m("mn", t); };
  // OPTS.env writes numbers in the place of names; OPTS.kind(name) gives a class to a name.
  const write = (a, opts = {}, inside = 0) => {
    const w = (x, l = 0) => write(x, opts, l), wrap = (e, need) => need ? m("mrow", m("mo", "("), e, m("mo", ")")) : e;
    switch (a.t) {
      case "num": return m("mn", a.raw.replace(/^\./, "0.")); case "group": return wrap(w(a.a), inside > 0 && !["name", "num", "call"].includes(bare(a).t));
      case "name": { if (opts.env && a.n in opts.env) { const v = opts.env[a.n]; if (typeof v !== "object") return number(v); if (opts.deep) return number(run(v, opts.env)); } const e = symbol(a.n, opts.kind ? opts.kind(a.n) : ""); e.setAttribute("data-name", a.n); return e; }
      case "rate": { const d = () => m("mi", "d"), two = e => a.twice ? m("msup", e, m("mn", "2")) : e; return m("mfrac", m("mrow", two(d()), symbol(a.n, opts.kind ? opts.kind(a.n) : "")), m("mrow", d(), two(symbol(a.by || "t")))); }
      case "neg": return m("mrow", m("mo", "−"), w(a.a, 2));
      case "call": {
        const [x, y] = a.args; if (a.f === "sqrt") return m("msqrt", w(x)); if (a.f === "abs") return m("mrow", m("mo", "|"), w(x), m("mo", "|")); if (a.f === "exp") return m("msup", m("mi", "e"), w(x)); if (a.f === "factorial") return m("mrow", w(x, 2), m("mo", "!"));
        if (a.f === "mean" && x.t !== "bin" && x.t !== "call") return m("mover", w(x), m("mo", "¯")); if (a.f === "sum") return m("mrow", y ? m("munder", m("mo", "∑"), w(y)) : m("mo", "∑"), w(x, 1));
        return m("mrow", word(a.f), m("mo", "("), a.args.map((q, i) => i ? [m("mo", ","), w(q)] : w(q)), m("mo", ")"));
      }
      default: {
        if (a.o === "/") return m("mfrac", w(bare(a.a)), w(bare(a.b)));
        if (a.o === "^") { const base = bare(a.a); return m("msup", wrap(w(base), !["name", "num"].includes(base.t) && !(base.t === "call" && base.f === "abs")), w(bare(a.b))); }
        if (a.o === "*") { const l = bare(a.a), r = bare(a.b), tight = !opts.env && !(r.t === "num") && !(r.t === "bin" && r.o === "*" && false); return m("mrow", w(a.a, 1), a.dot ? m("mo", "·") : tight ? m("mspace") : m("mo", "×"), w(a.b, 1)); }
        const sign = { "-": "−", "~": "≈", ">=": "≥", "<=": "≤", "!=": "≠", "==": "=", "->": "→" }[a.o] || a.o, sum = a.o === "+" || a.o === "-";
        return wrap(m("mrow", w(a.a, 0), m("mo", sign), w(a.b, sum && a.o === "-" && ["+", "-"].includes(bare(a.b).o) ? 1 : 0)), sum && inside > 1);
      }
    }
  };
  const math = (tree, opts = {}) => { const e = document.createElementNS(NS, "math"); if (opts.block) e.setAttribute("display", "block"); e.append(write(typeof tree === "string" ? read(tree) : tree, opts)); return e; };

  // The parts that are added up in a rate: what pushes and what pulls. (a + b - c) / d gives a/d, b/d and -c/d.
  const parts = (tree, own = "v", input = "I") => {
    const out = []; const walk = (a, sign, over) => { a = bare(a); if (a.t === "bin" && (a.o === "+" || a.o === "-")) { walk(a.a, sign, over); walk(a.b, a.o === "-" ? -sign : sign, over); return; } if (a.t === "neg") { walk(a.a, -sign, over); return; } if (a.t === "bin" && a.o === "/" && ["bin", "neg"].includes(bare(a.a).t) && ["+", "-", undefined].includes(bare(a.a).o)) { walk(a.a, sign, over ? { t: "bin", o: "*", a: over, b: a.b } : a.b); return; } out.push({ a, sign, over }); };
    walk(tree, 1, null); const simple = out.filter(p => { const n = names(p.a); return !n.has(input) && [...n].every(q => q === own || /^(E|rest|El|EL|E_L|reset|b|a|c|k|R|tau|tau_m|v_\w+|V_\w+)$/.test(q)) && !(p.a.t === "bin" && p.a.o === "*" && bare(p.a.b).t === "bin"); });
    const join = list => list.reduce((s, p) => { const x = p.a; return !s ? (p.sign < 0 ? { t: "neg", a: x } : x) : { t: "bin", o: p.sign < 0 ? "-" : "+", a: s, b: x }; }, null), over = (a, d) => d ? { t: "bin", o: "/", a, b: d } : a;
    const rows = []; if (simple.length > 1) rows.push({ tree: over(join(simple), simple[0].over), own: true }); for (const p of out) if (!(simple.length > 1 && simple.includes(p))) rows.push({ tree: over(p.sign < 0 ? { t: "neg", a: p.a } : p.a, p.over) }); return rows;
  };
  NL.math = Object.assign(math, { read, run, names, write, parts, symbol: n => { const e = document.createElementNS(NS, "math"); e.append(symbol(n)); return e; } });
  // Text with formulas in it: "the time constant $tau$ is ..." and *important words*. New words are written as [[membrane]].
  NL.rich = (text, { word: onWord } = {}) => text.split(/(\$[^$]+\$|`[^`]+`|\*\*[^*]+\*\*|\[\[[^\]]+\]\])/).filter(Boolean).map(t => t[0] === "$" ? math(t.slice(1, -1).trim()) : t[0] === "`" ? NL.el("code", {}, t.slice(1, -1)) : t.startsWith("**") ? NL.el("strong", {}, t.slice(2, -2)) : t.startsWith("[[") ? (() => { const [shown, key = shown] = t.slice(2, -2).split("|"); return onWord ? onWord(shown, key) : shown; })() : t);
})(globalThis.NL || (globalThis.NL = {}));
