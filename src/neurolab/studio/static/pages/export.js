// Take a neuron or a network elsewhere: the same model as a program in another language, or for another simulator.
"use strict";
(NL => {
  const el = NL.el, button = NL.button;
  const LOOK = { python: "python", brian2: "python", neuron: "python", nest: "python", julia: "julia", matlab: "matlab", xppaut: "ode" };

  NL.pages.export = {
    name: "Export", icon: "out", about: "Your neuron or network in Rust, C#, C, Julia, MATLAB, or for another simulator", same: (a, b) => a.run === b.run && a.text === b.text,
    open(host, params, ctx) {
      let from = { run: params.run, text: params.text, name: params.name, model: params.model, title: params.title, about: params.about }, to = params.to || NL.desk.exportTo || "python", got = null, turn = 0;
      const title = el("h2", { class: "title" }), told = el("p", { class: "about" }), lists = el("div", { class: "targets" }), what = NL.select({ label: "Which model", options: [], onChange: v => choose(v) });
      const file = el("code", { class: "filename" }), copy = button("Copy", () => navigator.clipboard.writeText(got.text).then(() => NL.say(`${got.file} is copied.`), () => NL.say("The browser did not allow it. Select the text and press Ctrl C.", { bad: true })), { icon: "copy" });
      const keep = button("Save", () => NL.ask("/api/export/save", { file: got.file, text: got.text }).then(r => NL.say(`Saved as ${r.path} in your folder.`), NL.trouble), { icon: "down2", kind: "main", title: "Into the folder “exports” of your workspace" });
      const bar = el("div", { class: "toolbar" }, file, el("span", { css: { flex: 1 } }), copy, keep), how = el("div", { class: "how" }), code = new NL.Editor({ readonly: true, label: "The exported program", lang: "code" });
      const side = el("div", { class: "side" }, what.host, title, told, lists), main = el("div", { class: "exported" }, bar, how, code.host); host.append(el("div", { class: "withside" }, side, main));

      const facts = (r, checking) => how.replaceChildren(
        el("div", {}, el("h3", {}, "Run it"), ...r.run.map((line, i) => el("p", {}, el("code", {}, line), r.to === "matlab" && i ? el("small", {}, "or, with Octave") : null))),
        el("div", {}, el("h3", {}, "It needs"), el("p", {}, r.needs)),
        el("div", {}, el("h3", {}, "It checks itself against"), el("p", { class: checking ? "busy" : "" }, checking ? "NeuroLab runs the model now, to put its answer into the program." : r.check)));
      const paint = (r, checking) => {
        title.textContent = r.name; told.textContent = `${r.neurons === 1 ? "One neuron" : `${r.neurons.toLocaleString("en")} neurons`}${r.random ? ", with chance in it: every seed gives other spikes, and rates are compared." : ". Nothing in it is random: every language gives the same spikes."}`; ctx.title(`Export ${r.name}`);
        const group = (kind, name, note) => el("section", {}, el("h3", {}, name), el("p", { class: "note" }, note), ...r.targets.filter(t => t.kind === kind).map(t => el("button", { type: "button", class: "target", "aria-pressed": String(t.key === r.to), disabled: !!t.why, onclick: () => { to = t.key; NL.keep({ exportTo: to }); load(); } }, el("b", {}, t.name), el("small", {}, t.why || t.about))));
        lists.replaceChildren(group("language", "As a program", "One file that needs nothing else. You can read it, change it and build on it."), group("simulator", "For a simulator", "A script that builds the same model there."));
        const has = !!r.file; main.hidden = !has; if (!has) return; got = r; file.textContent = r.file; const top = code.area.scrollTop, same = r.to === code.to; code.set(r.text, LOOK[r.to] || "code"); code.to = r.to; if (same) code.area.scrollTop = top; facts(r, checking);
      };
      // First the program, at once; then again with NeuroLab's own answer in it, which can take a few seconds.
      const load = async () => {
        const mine = ++turn; try {
          if (from.model && !from.text) { const m = await NL.model(from.model); if (mine !== turn) return; from = { ...from, text: m.neuro || m.file, name: `${m.id}.${m.neuro ? "neuro" : "toml"}`, title: m.name, about: m.reference }; }
          const ask = { run: from.run, text: from.text, name: from.name, title: from.title, about: from.about, to }; let r = await NL.ask("/api/export", { ...ask, check: false }); if (mine !== turn) return;
          if (!r.file) { const first = r.targets.find(t => !t.why); if (!first) { paint(r); return; } to = ask.to = first.key; r = await NL.ask("/api/export", { ...ask, check: false }); if (mine !== turn) return; }
          const later = !["brian2", "xppaut"].includes(to); paint(r, later); ctx.keep(); if (!later) return; r = await NL.ask("/api/export", { ...ask, check: true }); if (mine === turn) paint(r, false);
        } catch (e) { if (mine === turn) { NL.trouble(e); if (!got) told.textContent = e.message; } }
      };
      const choose = v => { const [kind, id] = [v.slice(0, 1), v.slice(2)]; from = kind === "r" ? { run: id } : { model: id }; got = null; load(); };
      const given = from.run || from.text; what.host.hidden = !!given; main.hidden = true;
      if (given) load(); else Promise.all([NL.models(), NL.runsKept()]).then(([models, runs]) => {
        const kept = runs.filter(r => ["cell", "circuit"].includes(r.kind)).slice(0, 20); what.fill([...(kept.length ? [["Your results", kept.map(r => [`r:${r.id}`, r.title])]] : []), ["Neurons", models.filter(m => m.sort === "cell").map(m => [`m:${m.id}`, m.name])], ["Networks", models.filter(m => m.sort === "circuit").map(m => [`m:${m.id}`, m.name])]], `m:${from.model || "izhikevich"}`); choose(`m:${from.model || "izhikevich"}`);
      }, NL.trouble);
      return { params: () => ({ ...(from.run ? { run: from.run } : from.model ? { model: from.model } : { text: from.text, name: from.name, title: from.title, about: from.about }), to }), command: () => from.run ? `lab export ${from.run} model${(got && /\.\w+$/.exec(got.file) || [".py"])[0]}${["python", "neuron", "nest"].includes(to) ? ` --to ${to}` : ""}` : "", show() {}, close() { turn = -1; } };
    },
  };
})(globalThis.NL || (globalThis.NL = {}));
