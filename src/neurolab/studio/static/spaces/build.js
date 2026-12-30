// The Build space: its start, and what it does with things that come from elsewhere.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, S = NL.SPACES.build;
  S.start = (host, params, ctx) => { host.append(el("div", { class: "scroll" }, el("div", { class: "wide" }, el("header", { class: "head" }, el("h1", {}, t("What do you want to build?"))), NL.button(t("Write a neuron"), () => ctx.open("station", { example: "pair" }), { kind: "main big" })))); return {}; };
  S.takes = {
    model: { say: "Open its equations", go: async x => { const m = await NL.model(x.id); NL.open("station", m.neuro ? { text: m.neuro, name: `${m.id}.neuro` } : { text: m.file, name: `${m.id}.toml` }, { fresh: true }); } },
    program: { say: "Open it in the Station", go: x => NL.open("station", x.path ? { path: x.path } : { text: x.text, name: x.name }, { fresh: !x.path }) },
    canvas: { say: "Open it on the canvas", go: x => NL.open("canvas", { path: x.path }) },
  };
})(globalThis.NL || (globalThis.NL = {}));
