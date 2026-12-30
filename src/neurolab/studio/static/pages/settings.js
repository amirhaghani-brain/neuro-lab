// You and NeuroLab: the answers of the welcome, to change at any time.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, button = NL.button;
  NL.pages.settings = {
    name: "You", icon: "you", about: "Your answers, the look, and the size of the text", one: true,
    open(host) {
      const you = () => NL.desk.you || {}, row = (title, note, control) => el("section", { class: "setting" }, el("div", {}, el("h2", {}, t(title)), el("p", {}, t(note))), control);
      const box = el("div", { class: "settings" }), paint = () => box.replaceChildren(...[
        NL.LANGUAGES.length > 1 ? row("Language", "The language of the window. What is not translated yet stays in English.", NL.select({ label: t("Language"), options: NL.LANGUAGES.map(L => [L.id, L.name]), value: NL.desk.language || "en", onChange: v => { NL.look({ language: v }); NL.frames(); paint(); } }).host) : null,
        row("How well do you know neuroscience?", "It decides how much is explained and which settings are open. Nothing is ever locked.", NL.segment({ label: t("How well do you know neuroscience?"), quiet: true, options: [["new", t("New to it")], ["some", t("I know some")], ["expert", t("Expert")]], value: you().level || "", onChange: v => NL.about({ level: v }) }).host),
        row("Light and dark", "Or what your computer uses.", NL.segment({ label: t("Light and dark"), quiet: true, options: [["dark", t("Dark")], ["light", t("Light")], ["", t("Like my computer")]], value: NL.desk.theme || "", onChange: v => NL.look({ theme: v }) }).host),
        row("Size of the text", "For the whole window.", NL.segment({ label: t("Size of the text"), quiet: true, options: NL.SIZES.map(([s, n]) => [String(s), t(n)]), value: String(NL.desk.text || 1), onChange: v => { NL.look({ text: +v }); NL.frames(); } }).host),
        NL.welcome ? row("The welcome", "The three questions again, with the neurons.", button(t("Show it again"), async () => { const said = await NL.welcome({ first: false, now: { level: you().level || "", goal: you().goal || "", theme: NL.desk.theme || "", text: NL.desk.text || 1, language: NL.desk.language || "" }, languages: NL.LANGUAGES, look: c => NL.look(c) }); if (said) NL.answer(said); paint(); }, {})) : null,
        // The AppImage is one file. This puts it in the menu of the desktop.
        NL.state.packed && !NL.state.in_menu ? row("Your applications", "Find NeuroLab in the menu of your computer, like any other program.", button(t("Add it"), () => NL.ask("/api/menu", {}).then(() => { NL.state.in_menu = true; paint(); NL.say(t("NeuroLab is in your application menu now.")); }, NL.trouble), {})) : null,
      ].filter(Boolean)); paint(); const offs = [NL.onTheme(() => { const i = box.querySelector(`input[value="${NL.desk.theme || ""}"]`); if (i) i.checked = true; })];
      host.append(el("div", { class: "scroll" }, el("div", { class: "narrowpage" }, el("header", { class: "head" }, el("h1", {}, t("You and NeuroLab")), el("p", {}, t("Everything here stays on this computer."))), box)));
      return { close: () => offs.forEach(f => f()), command: () => "" };
    },
  };
})(globalThis.NL || (globalThis.NL = {}));
