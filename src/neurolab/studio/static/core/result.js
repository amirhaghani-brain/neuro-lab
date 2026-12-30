// A finished result: its moving picture where it has one, and its report.
"use strict";
(NL => {
  const el = NL.el;

  const themeNow = () => getComputedStyle(document.body).colorScheme === "dark" || (NL.desk.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark" ? "dark" : "light";
  // A page of its own inside this one: a report or the guide. It cannot reach the Studio. It follows its light and dark.
  NL.Frame = title => { const f = el("iframe", { class: "framed", title, sandbox: "allow-scripts allow-downloads allow-popups" }); let src = "", at = ""; const paint = () => { if (!src) return; const u = `${src}${src.includes("?") ? "&" : "?"}theme=${themeNow()}${at ? "#" + at : ""}`; if (f.dataset.u !== u) { f.dataset.u = u; f.src = u; } }; const off = NL.onTheme(paint); return { host: f, go(s, a = "") { src = s; at = a; f.dataset.u = ""; paint(); }, get at() { return at; }, close: off }; };

  // A result: its moving picture where it has one, and its report.
  NL.Result = class {
    constructor() { this.bar = el("div", { class: "toolbar" }); this.body = el("div", { class: "shown" }); this.host = el("div", { class: "result" }, this.bar, this.body); this.frame = null; }
    clear() { if (this.stage) { this.stage.close(); this.stage = null; this.volt.close(); } if (this.frame) { this.frame.close(); this.frame = null; } this.body.replaceChildren(); this.kind = ""; }
    // VIEWS: [[name, what]], what being { frame: address } or { track: address } or { text: node }.
    views(list, more = []) { const mark = JSON.stringify(list.map(v => [v[0], v[1].frame || v[1].track || ""])); this.list = list; if (mark !== this.mark) { this.mark = mark; this.bar.replaceChildren(list.length > 1 ? NL.segment({ label: "View", quiet: true, options: list.map(v => [v[0], v[0]]), value: list[0][0], onChange: v => this.show(v) }).host : el("span", { class: "only" }, list[0] ? list[0][0] : ""), el("span", { css: { flex: 1 } }), ...more); this.bar.hidden = list.length < 2 && !more.length; if (list.length) this.show(list[0][0]); } }
    async show(name) {
      const v = (this.list.find(q => q[0] === name) || [])[1]; if (!v) return; const i = this.bar.querySelector(`input[value="${name}"]`); if (i) i.checked = true; this.clear(); this.name = name;
      if (v.text) this.body.append(v.text); if (v.frame) { this.frame = NL.Frame(name); this.body.append(this.frame.host); this.frame.go(v.frame); }
      if (v.track) {
        const k = v.live || new NL.Track(v.track), clock = NL.clock({ onPlay: on => { k.on = on; }, onAgain: () => { k.t = 0; k.on = true; clock.set(true); }, onPace: p => { k.pace = p; }, onSeek: u => { k.on = false; clock.set(false); k.t = u * k.head.duration; } }); const stage = this.stage = new NL.Stage({ onChoose: p => { k.choose(k.head.kind === "cell" ? p.point : p.cell); volt.draw(); } }), volt = this.volt = NL.voltChart(() => k.head ? k : null);
        this.body.append(stage.host, clock.host, el("div", { class: "charts" }, volt.host)); clock.host.classList.add("tracked"); stage.told = p => k.told ? k.told(p) : null;
        let drawn = 0; stage.before = dt => { if (!k.head) return; k.move(k.pace * Math.min(dt, .05)); clock.time(k.t, k.head.duration); if (++drawn % 3 === 0) volt.draw(); };
        try { await k.open(); if (this.stage !== stage) return; k.pace = { cell: 6, network: 100, brain: 600 }[k.head.kind] || 40; clock.pace(k.pace); stage.start(); await stage.play(k); await k.pull({}); volt.draw(); } catch (e) { if (this.stage === stage) NL.trouble(e); }
      }
    }
    seen(on) { if (this.stage) this.stage.show(on); }
    close() { this.clear(); }
  };
})(globalThis.NL || (globalThis.NL = {}));
