// A flow in the window: its blocks and wires, what fits together, folding, putting in order, and going back.
"use strict";
(NL => {
  const copy = x => JSON.parse(JSON.stringify(x));
  // What travels on a wire: its colour, and what it is called.
  NL.CARRIES = { signal: ["a", "a signal", "One number, or a few, at every moment"], spikes: ["b", "spikes", "The moments at which neurons fire"], table: ["d", "a table", "Rows and columns"], examples: ["c", "examples", "Pictures or rows, each with its right answer"], answers: ["ink", "answers", "How sure a network is, for every example"] };
  // Which block turns one kind into another.
  NL.BRIDGES = { "spikes>signal": ["rate", "current"], "signal>spikes": ["find"], "table>signal": ["series"], "table>examples": ["examples"], "answers>table": ["decide"] };

  // A canvas from a file. What does not belong to one is left out, and other files are refused.
  NL.readFlow = text => {
    let d; try { d = typeof text === "string" ? JSON.parse(text) : text; } catch { throw new Error("This file is not a canvas."); } if (!d || typeof d !== "object" || !Array.isArray(d.blocks) || d.blocks.length > 2000) throw new Error("This file is not a canvas.");
    const plain = v => v && typeof v === "object" && !Array.isArray(v), end = (v, ids) => Array.isArray(v) && v.length === 2 && v.every(q => typeof q === "string") && ids.has(v[0]), clean = (f, deep = 0) => { const ids = new Set(), blocks = (Array.isArray(f.blocks) ? f.blocks : []).filter(b => plain(b) && typeof b.id === "string" && typeof b.kind === "string" && !ids.has(b.id) && ids.add(b.id)).map((b, i) => { const q = { ...b, name: typeof b.name === "string" ? b.name : "", at: Array.isArray(b.at) && b.at.length === 2 && b.at.every(Number.isFinite) ? b.at : [60 + 40 * i, 60 + 40 * i], set: plain(b.set) ? b.set : {} }; if (b.kind === "group") { if (!plain(q.set.inside) || deep > 8) return null; q.set = { ...q.set, inside: { ...q.set.inside, ...clean(q.set.inside, deep + 1) }, in: Array.isArray(q.set.in) ? q.set.in : [], out: Array.isArray(q.set.out) ? q.set.out : [] }; } return q; }).filter(Boolean); return { blocks, wires: (Array.isArray(f.wires) ? f.wires : []).filter(w => plain(w) && end(w.from, ids) && end(w.to, ids)).map(w => ({ ...w, set: plain(w.set) ? w.set : {} })) }; };
    return { ...d, title: typeof d.title === "string" ? d.title : "", about: typeof d.about === "string" ? d.about : "", time: Number.isFinite(d.time) ? d.time : 1000, seed: Number.isFinite(d.seed) ? d.seed : 1, ...clean(d) };
  };
  NL.Flow = class {
    constructor(data) { this.data = { flow: 1, title: "", about: "", time: 1000, seed: 1, blocks: [], wires: [], ...copy(data ? NL.readFlow(data.blocks ? data : { ...data, blocks: [] }) : {}) }; this.past = []; this.next = []; this.kept = JSON.stringify(this.data); this.path = []; this.why = ""; this.when = 0; }
    // The blocks that are on the screen: all, or those inside a folded one.
    get here() { let at = this.data; for (const id of this.path) { const b = at.blocks.find(q => q.id === id); if (!b) { this.path = []; return this.data; } at = b.set.inside; } return at; }
    get before() { return this.path.map(id => id + "__").join(""); }
    get blocks() { return this.here.blocks; }
    get wires() { return this.here.wires; }
    block(id) { return this.blocks.find(b => b.id === id); }
    fresh() { let n = 0; const look = f => f.blocks.forEach(b => { if (/^b\d+$/.test(b.id)) n = Math.max(n, +b.id.slice(1)); }); look(this.here); return `b${n + 1}`; }

    // -- going back. Changes of the same thing within a second count as one. --
    keep(why = "") { const now = JSON.stringify(this.data); if (now === this.kept) return false; if (!(why && why === this.why && performance.now() - this.when < 1200)) { this.past.push(this.kept); if (this.past.length > 120) this.past.shift(); } this.why = why; this.when = performance.now(); this.next = []; this.kept = now; return true; }
    back() { if (!this.past.length) return false; this.next.push(this.kept); this.kept = this.past.pop(); this.data = JSON.parse(this.kept); this.why = ""; return true; }
    again() { if (!this.next.length) return false; this.past.push(this.kept); this.kept = this.next.pop(); this.data = JSON.parse(this.kept); this.why = ""; return true; }
    // Everything that changes the results. Moving a block does not.
    get meaning() { const strip = f => ({ b: f.blocks.map(b => [b.id, b.kind, b.name, b.kind === "group" ? { ...b.set, inside: strip(b.set.inside) } : b.set]), w: f.wires }); return JSON.stringify([strip(this.data), this.data.time, this.data.seed]); }

    add(kind, at, set = {}, name = "") { const b = { id: this.fresh(), kind, name, set: copy(set), at: at.map(Math.round) }; this.blocks.push(b); return b; }
    join(from, to, many, set = {}) { if (this.wires.some(w => w.from[0] === from[0] && w.from[1] === from[1] && w.to[0] === to[0] && w.to[1] === to[1])) return null; if (!many) this.here.wires = this.wires.filter(w => !(w.to[0] === to[0] && w.to[1] === to[1])); const w = { from: [...from], to: [...to], set: { ...set } }; this.wires.push(w); return w; }
    cut(w) { this.here.wires = this.wires.filter(q => q !== w); }
    // Takes blocks away. A block in the middle of a line leaves its neighbours joined, if they fit.
    remove(ids, heal = null) { const gone = new Set(ids), ins = this.wires.filter(w => gone.has(w.to[0]) && !gone.has(w.from[0])), outs = this.wires.filter(w => gone.has(w.from[0]) && !gone.has(w.to[0])); this.here.blocks = this.blocks.filter(b => !gone.has(b.id)); this.here.wires = this.wires.filter(w => !gone.has(w.from[0]) && !gone.has(w.to[0])); if (heal && ids.length === 1 && ins.length === 1) for (const w of outs) if (heal(ins[0].from, w.to)) this.join(ins[0].from, w.to, true, w.set); }
    copyOf(ids, shift = [36, 36]) { const some = new Set(ids), names = {}, made = []; for (const b of this.blocks.filter(q => some.has(q.id))) { const c = this.add(b.kind, [b.at[0] + shift[0], b.at[1] + shift[1]], b.set, b.name); for (const k of ["small", "w", "h"]) if (b[k] !== undefined) c[k] = b[k]; names[b.id] = c.id; made.push(c); } for (const w of [...this.wires]) if (names[w.to[0]]) { const from = names[w.from[0]] || w.from[0]; this.wires.push({ from: [from, w.from[1]], to: [names[w.to[0]], w.to[1]], set: { ...w.set } }); } return made.map(b => b.id); }
    clip(ids) { const some = new Set(ids); return { blocks: copy(this.blocks.filter(b => some.has(b.id))), wires: copy(this.wires.filter(w => some.has(w.from[0]) && some.has(w.to[0]))) }; }
    paste(clip, at) { const names = {}, x = Math.min(...clip.blocks.map(b => b.at[0])), y = Math.min(...clip.blocks.map(b => b.at[1])); const made = clip.blocks.map(b => { const c = this.add(b.kind, [at[0] + b.at[0] - x, at[1] + b.at[1] - y], b.set, b.name); for (const k of ["small", "w", "h"]) if (b[k] !== undefined) c[k] = b[k]; names[b.id] = c.id; return c.id; }); clip.wires.forEach(w => this.wires.push({ from: [names[w.from[0]], w.from[1]], to: [names[w.to[0]], w.to[1]], set: { ...w.set } })); return made; }

    // -- folding: several blocks become one, which works like them --
    // PORT(id, key, out) tells what a port is called.
    fold(ids, name, port) {
      const some = new Set(ids), list = this.blocks.filter(b => some.has(b.id)), inner = this.wires.filter(w => some.has(w.from[0]) && some.has(w.to[0])), into = this.wires.filter(w => !some.has(w.from[0]) && some.has(w.to[0])), out = this.wires.filter(w => some.has(w.from[0]) && !some.has(w.to[0])); if (list.length < 1) return null;
      const x = Math.min(...list.map(b => b.at[0])), y = Math.min(...list.map(b => b.at[1])), taken = new Set(), call = t => { let n = t || "in", k = 2; while (taken.has(n)) n = `${t} ${k++}`; taken.add(n); return n; };
      // One source that leads to several places inside is one input.
      const ins = [], keyOf = new Map(); for (const w of into) { const from = w.from.join("\n"); let p = keyOf.get(from); if (!p) { p = { key: call(port(...w.to, false)), to: [] }; p.label = p.key; keyOf.set(from, p); ins.push(p); } if (!p.to.some(q => q[0] === w.to[0] && q[1] === w.to[1])) p.to.push([...w.to]); }
      taken.clear(); const outs = [], wayOut = new Map(); for (const w of out) { const from = w.from.join("\n"); if (!wayOut.has(from)) { const p = { key: call(port(...w.from, true)), from: [...w.from] }; p.label = p.key; wayOut.set(from, p); outs.push(p); } }
      const last = list.filter(b => !inner.some(w => w.from[0] === b.id)), show = (last[last.length - 1] || list[list.length - 1]).id; if (!outs.length) for (const b of last) for (const k of port(b.id, null, true) || []) outs.push({ key: call(k), label: k, from: [b.id, k] });
      const id = this.fresh(), settings = new Map(); into.forEach(w => settings.set(w, w.set)); this.here.blocks = this.blocks.filter(b => !some.has(b.id)); this.here.wires = this.wires.filter(w => !some.has(w.from[0]) && !some.has(w.to[0]));
      const g = { id, kind: "group", name, at: [Math.round((x + Math.max(...list.map(b => b.at[0]))) / 2), Math.round((y + Math.max(...list.map(b => b.at[1]))) / 2)], set: { inside: { blocks: copy(list).map(b => ({ ...b, at: [b.at[0] - x + 60, b.at[1] - y + 60] })), wires: copy(inner) }, in: ins, out: outs, show } }; this.blocks.push(g);
      for (const [from, p] of keyOf) { const w = into.find(q => q.from.join("\n") === from); this.wires.push({ from: from.split("\n"), to: [id, p.key], set: { ...w.set } }); } for (const w of out) this.wires.push({ from: [id, wayOut.get(w.from.join("\n")).key], to: [...w.to], set: { ...w.set } }); return g;
    }
    unfold(id, folded = null) {
      const g = this.block(id), set = folded || g.set, names = {}, X = Math.min(...set.inside.blocks.map(b => b.at[0])), Y = Math.min(...set.inside.blocks.map(b => b.at[1])), W = Math.max(...set.inside.blocks.map(b => b.at[0])) - X, wires = this.wires.filter(w => w.from[0] === id || w.to[0] === id); this.here.blocks = this.blocks.filter(b => b !== g); this.here.wires = this.wires.filter(w => w.from[0] !== id && w.to[0] !== id); for (const b of this.blocks) if (b.at[0] > g.at[0]) b.at[0] += W;
      const made = set.inside.blocks.map(b => { const c = this.add(b.kind, [g.at[0] + b.at[0] - X, g.at[1] + b.at[1] - Y], b.set, b.name); for (const k of ["small", "w", "h"]) if (b[k] !== undefined) c[k] = b[k]; names[b.id] = c.id; return c.id; }); set.inside.wires.forEach(w => this.wires.push({ from: [names[w.from[0]], w.from[1]], to: [names[w.to[0]], w.to[1]], set: { ...w.set } }));
      for (const w of wires) { if (w.to[0] === id) for (const [b, k] of (set.in.find(p => p.key === w.to[1]) || { to: [] }).to) this.wires.push({ from: w.from, to: [names[b], k], set: { ...w.set } }); else { const p = set.out.find(q => q.key === w.from[1]); if (p) this.wires.push({ from: [names[p.from[0]], p.from[1]], to: w.to, set: { ...w.set } }); } } return made;
    }

    // -- in order: every block to the right of what it listens to, and wires that cross as little as possible --
    tidy(sizeOf) {
      const B = this.blocks.filter(b => b.kind !== "note"), all = this.wires.filter(w => w.from[0] !== w.to[0]), round = new Set(), state = new Map(); const walk = id => { state.set(id, 1); for (const w of all) if (w.from[0] === id) { const s = state.get(w.to[0]); if (s === 1) round.add(w); else if (!s) walk(w.to[0]); } state.set(id, 2); }; for (const b of B) if (!state.get(b.id)) walk(b.id);
      // A wire that closes a circle does not count for the order.
      const W = all.filter(w => !round.has(w)), rank = new Map(B.map(b => [b.id, 0])); for (let n = 0; n < B.length; n++) { let moved = false; for (const w of W) { const a = rank.get(w.from[0]), b = rank.get(w.to[0]); if (a === undefined || b === undefined || w.from[0] === w.to[0] || b > a) continue; if (a + 1 > B.length) continue; rank.set(w.to[0], a + 1); moved = true; } if (!moved) break; }
      // What starts something stands right before it, not at the far left.
      for (const b of B) if (!W.some(w => w.to[0] === b.id)) { const after = W.filter(w => w.from[0] === b.id).map(w => rank.get(w.to[0])).filter(v => v !== undefined); if (after.length) rank.set(b.id, Math.max(0, Math.min(...after) - 1)); }
      const columns = []; for (const b of [...B].sort((p, q) => p.at[1] - q.at[1])) (columns[rank.get(b.id)] = columns[rank.get(b.id)] || []).push(b); const cols = columns.filter(Boolean), mid = new Map(); let x = 60;
      const lay = col => { const gap = 26, high = col.map(b => sizeOf(b.id)[1]); let y = -(high.reduce((s, h) => s + h, 0) + gap * (col.length - 1)) / 2; col.forEach((b, i) => { b.at[1] = y; mid.set(b.id, y + high[i] / 2); y += high[i] + gap; }); }; cols.forEach(lay);
      for (let turn = 0; turn < 6; turn++) for (const col of turn % 2 ? [...cols].reverse() : cols) { const want = b => { const near = W.filter(w => turn % 2 ? w.from[0] === b.id : w.to[0] === b.id).map(w => mid.get(turn % 2 ? w.to[0] : w.from[0])).filter(v => v !== undefined); return near.length ? near.reduce((s, v) => s + v, 0) / near.length : mid.get(b.id); }; const at = new Map(col.map(b => [b, want(b)])); col.sort((p, q) => at.get(p) - at.get(q)); lay(col); }
      const top = Math.min(...cols.map(col => col[0].at[1]), 0); for (const col of cols) { const wide = Math.max(...col.map(b => sizeOf(b.id)[0])); for (const b of col) b.at = [Math.round(x), Math.round(b.at[1] - top + 60)]; x += wide + 92; }
    }
  };

  // Python that came with a file does not run before somebody has read it. What was read once is remembered by its fingerprint.
  const hash = async t => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t)))].map(b => b.toString(16).padStart(2, "0")).join("");
  NL.scriptsIn = f => f.blocks.flatMap(b => b.kind === "script" && b.set.text ? [b.set.text] : b.kind === "group" ? NL.scriptsIn(b.set.inside) : (NL.heldKinds && NL.heldKinds.get(b.kind) || {}).python || []);
  NL.trusted = async f => { const known = new Set([...(NL.desk.trusted || []), ...(NL.trustNow || [])]); for (const t of NL.scriptsIn(f)) if (!known.has(await hash(t))) return false; return true; };
  NL.trust = async (texts, lasting = true) => { const marks = await Promise.all(texts.map(hash)); NL.trustNow = new Set([...(NL.trustNow || []), ...marks]); if (lasting) NL.keep({ trusted: [...new Set([...(NL.desk.trusted || []), ...marks])].slice(-400) }); };
})(globalThis.NL || (globalThis.NL = {}));
