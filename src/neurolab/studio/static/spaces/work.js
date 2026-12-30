// The Work space: its start, and what it does with things that come from elsewhere.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, S = NL.SPACES.work;
  S.start = (host, params, ctx) => { const rows = el("div", { class: "cards" }); host.append(el("div", { class: "scroll" }, el("div", { class: "wide" }, el("header", { class: "head" }, el("h1", {}, t("What do you want to know about your data?"))), rows))); NL.kept.runs().then(r => rows.replaceChildren(...r.slice(0, 6).map(q => NL.kept.runCard(q))), () => {}); return {}; };
  S.takes = {
    recording: { say: "Ask it a question", go: x => NL.open("tools", { tool: "open", file: x.path }) },
    model: { say: "Study it with the tools", go: x => NL.open("tools", { tool: "phase", command: `lab phase ${x.id}` }) },
  };
})(globalThis.NL || (globalThis.NL = {}));
