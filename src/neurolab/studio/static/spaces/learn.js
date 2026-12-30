// The Learn space: its start, and what it does with things that come from elsewhere.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, S = NL.SPACES.learn;
  S.start = (host, params, ctx) => { const next = NL.nextLesson(); host.append(el("div", { class: "scroll" }, el("div", { class: "wide" }, el("header", { class: "head" }, el("h1", {}, t("What do you want to understand?"))), NL.button(`${next.number}. ${next.title}`, () => ctx.open("learn", { lesson: next.id }), { kind: "main big" })))); return {}; };
  S.takes = {
    model: { say: "Play with it", go: x => NL.open("models", { model: x.id }, { space: "learn" }) },
    tool: { say: "Build what is behind it", when: x => !!NL.BEHIND[x.id], go: x => NL.open("learn", { lesson: NL.BEHIND[x.id] }) },
  };
})(globalThis.NL || (globalThis.NL = {}));
