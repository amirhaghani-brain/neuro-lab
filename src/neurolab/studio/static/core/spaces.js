// The three spaces, what you told NeuroLab about yourself, how the window looks, and the languages it can speak.
"use strict";
(NL => {
  // -- languages ----------------------------------------------------------------------------------------------
  // The English text is the key. A language is one file that calls NL.language({ id, name, dir, texts }), and a text
  // that is missing there stays English. The welcome asks for the language as soon as there is more than one.
  NL.LANGUAGES = [{ id: "en", name: "English", dir: "ltr", texts: {} }];
  NL.language = L => { NL.LANGUAGES.push({ dir: "ltr", texts: {}, ...L }); };
  const spoken = () => NL.LANGUAGES.find(L => L.id === (NL.desk || {}).language) || NL.LANGUAGES[0];
  NL.t = (text, ...fill) => (spoken().texts[text] || text).replace(/\{(\d)\}/g, (all, i) => fill[i] ?? all);

  // -- spaces ---------------------------------------------------------------------------------------------------
  // A space is a place for one kind of work. PAGES stand at its edge, MORE are opened from them. HOME is its first page,
  // made by its own file in spaces/, which also adds START (that page) and TAKES (what it does with things from elsewhere).
  // RAIL, TABS and FOOT: whether it shows the rail on the left, a row of tabs, and the command line at the foot.
  NL.SPACES = {
    learn: { name: "Learn", home: "Path", about: "Understand it: small projects, models to play with, a brain", pages: ["learn", "network", "models", "brain"] },
    work: { name: "Work", home: "Desk", about: "Ask your data: bring a recording, choose a question, keep the answer", pages: ["tools", "results", "history"], more: ["run"], foot: true },
    build: { name: "Build", home: "Start", about: "Make your own: equations, scripts, networks from blocks, tools", pages: ["station", "canvas", "models", "brain", "connectome", "extend"], more: ["export"], rail: true, tabs: true, foot: true },
  };
  // The project that builds what a tool does, so that each answer can also be understood.
  NL.BEHIND = { neuron: "leaky", sweep: "answers", network: "rhythm", phase: "plane", bifurcation: "plane", trains: "synapse", rhythm: "rhythm", sort: "sorting", decode: "decode", nerve: "nerve", pulse: "nerve", "brain-build": "brain", "brain-sim": "brain" };

  // -- you ----------------------------------------------------------------------------------------------------------
  // LEVEL is new, some or expert, or nothing when the questions were skipped. It never closes anything.
  NL.level = () => (NL.desk.you || {}).level || "";
  // How many times a word is explained where it is met. After that it is explained when you touch it.
  NL.explains = () => ({ new: 3, some: 1, expert: 0 })[NL.level()] ?? 2;
  // The program that the Station and the start of Build begin with.
  NL.firstProgram = () => ({ some: "pair", expert: "hh" })[NL.level()] || "leaky";
  NL.about = changes => { NL.keep({ you: { ...(NL.desk.you || {}), ...changes } }); document.documentElement.dataset.level = NL.level(); NL.tell("you"); };

  // -- how it looks ---------------------------------------------------------------------------------------------------
  NL.SIZES = [[1, "Normal"], [1.15, "Large"], [1.3, "Larger"]];
  const size = () => NL.SIZES.some(([s]) => s === NL.desk.text) ? NL.desk.text : 1;
  // CHANGES: theme (dark, light, or nothing for what the computer uses), text (a size of above), language.
  NL.look = (changes = {}, keep = true) => {
    if (keep) NL.keep(changes); else Object.assign(NL.desk, changes); const r = document.documentElement, d = NL.desk;
    if (d.theme) r.dataset.theme = d.theme; else delete r.dataset.theme;
    r.style.setProperty("--t", size()); if (size() === 1) delete r.dataset.text; else r.dataset.text = size(); NL.FONT = NL.FONT.replace(/^[\d.]+px/, `${+(12.5 * (1 + (size() - 1) * .6)).toFixed(2)}px`);
    const L = spoken(); r.lang = L.id; r.dir = L.dir; r.dataset.level = NL.level(); NL.colours();
  };
  NL.isDark = () => NL.desk.theme ? NL.desk.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
})(globalThis.NL || (globalThis.NL = {}));
