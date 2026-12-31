// How a result was made: the recording at the left, the steps that came from it, and what came out of them. One still
// drawing. A step is a cell with its axon, the question stands over the axon and the answer under it. The way to the
// chosen step is teal. Only what is written down with a result is drawn. What was not kept is said in words.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, icon = NL.icon, button = NL.button, num = NL.num;
  const svg = (tag, attrs, ...kids) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); e.append(...kids); return e; };
  const day = when => { const d = new Date(when); return isNaN(d) ? "" : d.toLocaleDateString([], { day: "numeric", month: "long", year: "numeric" }); }, clock = when => { const d = new Date(when); return isNaN(d) ? "" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); };
  const short = when => { const d = new Date(when); return isNaN(d) ? "" : d.toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); };
  const weight = n => n >= 1e9 ? `${num(n / 1e9, 3)} GB` : n >= 1e6 ? `${num(n / 1e6, 3)} MB` : `${Math.max(1, Math.round(n / 1e3))} kB`, tidy = text => String(text).replace(/\buV\b/g, "µV"), nameOf = q => q.kind === "practice" || q.kind === "data" ? q.path : q.path.split("/").pop();
  const answer = s => tidy(s.summary[0] || s.title), ask = s => s.question || s.tool || s.title;
  const settingsOf = s => s.settings.map(q => `${q.name} ${q.value.join(", ")}`).join(", ");

  // -- what is known about a file that a result was made from --------------------------------------------------------------
  // Each is a sentence, and whether it needs attention.
  const stateOf = (q, s) => {
    const result = q.kind === "run", it = q.kind === "program";
    if (q.state === "made") return [t("NeuroLab makes this practice recording itself, the same each time.")];
    if (q.state === "changed") return [result ? t("The result it was made from has changed since.") : it ? t("The file has changed since this result.") : t("The recording has changed since this result."), "warn"];
    if (q.state === "gone") return [result ? t("The result it was made from is not here any more.") : it ? t("The file is not there any more.") : t("The recording is not there any more."), "warn"];
    if (q.state === "same") return [result ? t("The result it was made from is unchanged.") : t("The file is still exactly the same.")];
    if (!s.kept_inputs) return [t("The recording's fingerprint was not kept (made before 0.5.1).")];
    if (!q.sha256) return [q.why || t("Its fingerprint was not kept.")];
    return [t("It lies outside of this project, so nobody looked whether it has changed.")];
  };
  const main = s => s.inputs.find(q => q.key === s.up) || s.inputs.find(q => q.kind !== "program"), others = s => s.inputs.filter(q => q !== main(s));

  NL.pages.history = {
    name: "History", icon: "wiring", about: "How each result was made, back to the recording", same: () => true,
    open(host, params, ctx) {
      let data = null, chosen = "", group = null, job = null, turn = 0, shut = false, nodes = [], wide = true;
      const back = button(t("All beginnings"), () => load({}), { icon: "back", kind: "quiet" }), sub = el("p"), keep = button(t("Save the steps"), () => save(), { icon: "down2", title: t("One text with every command, version and fingerprint, as a shell script in the folder “exports”") });
      const lines = svg("svg", { "aria-hidden": "true" }), tree = el("div", { class: "lineage" }), side = el("aside", { class: "about-step", "aria-label": t("The chosen step") }), field = el("div", { class: "field-of" }, tree), list = el("div", { class: "scroll beginnings" });
      const page = el("div", { class: "howmade" }, el("section", { class: "picture" }, el("header", {}, el("div", {}, el("h1", {}, t("How this was made")), sub), el("div", { class: "acts" }, back, keep)), field), side); host.append(page, list);

      // -- the tree -------------------------------------------------------------------------------------------------------
      // Equal steps are those that ask the same of the same thing. The newest stands for them, and the others are counted.
      // In a large picture only the way to the chosen step is open. Every other branch says how many steps are in it.
      const stepOf = key => data.steps.find(s => s.key === key), alike = s => data.steps.filter(q => q.up === s.up && q.tool === s.tool && q.key !== data.start.path);
      const growth = () => {
        const under = new Map(); for (const s of data.steps) if (s.key !== data.start.path) { if (!under.has(s.up)) under.set(s.up, []); under.get(s.up).push(s); }
        const big = data.steps.length > 14, way = new Set(), all = key => (under.get(key) || []).reduce((n, s) => n + 1 + all(s.key), 0); for (let k = chosen; k && !way.has(k); k = (stepOf(k) || {}).up) way.add(k);
        const grow = s => big && !way.has(s.key) && under.has(s.key) ? { kind: "step", key: s.key, s, kids: [{ kind: "more", key: `under ${s.key}`, s, inside: all(s.key), kids: [] }] } : ({ kind: "step", key: s.key, s, kids: [...s.exports.map(e => ({ kind: "file", key: `${s.key} ${e.path}`, e, s, kids: [] })), ...below(s.key)] });
        const below = key => {
          const kids = under.get(key) || [], tools = [...new Set(kids.map(s => s.tool))];
          return tools.flatMap(tool => { const all = kids.filter(s => s.tool === tool), last = all[all.length - 1], show = all.length < (big ? 2 : 3) ? all : all.filter(s => s === last || s.key === chosen || under.has(s.key)), rest = all.length - show.length; return [...show.map(grow), ...(rest ? [{ kind: "more", key: `more ${key} ${tool}`, all, rest, kids: [] }] : [])]; });
        };
        const root = data.start.kind === "run" && stepOf(data.start.path); return root ? grow(root) : { kind: "start", key: data.start.path, kids: below(data.start.path) };
      };
      const startNote = S => S.kind === "practice" ? t("Practice recording") : S.kind === "data" ? t("Open data") : S.here === false ? t("Not in the folder any more") : S.bytes ? weight(S.bytes) : "";
      const stale = s => { const q = main(s); return q && ["changed", "gone"].includes(q.state); };
      const face = n => {
        if (n.kind === "start") return [el("b", {}, data.start.name), el("small", {}, startNote(data.start))];
        if (n.kind === "file") return [el("b", {}, n.e.path.split("/").pop()), null];
        if (n.kind === "more") return [el("b", {}, n.inside ? n.inside === 1 ? t("1 step from here") : t("{0} steps from here", n.inside) : n.rest === 1 ? t("1 more like this") : t("{0} more of these", n.rest)), null];
        const s = n.s, more = others(s).filter(q => q.kind !== "program"), twins = alike(s), apart = twins.length > 1 && [...new Set(twins.map(settingsOf))].length > 1 ? settingsOf(s) || t("usual settings") : twins.length > 1 ? short(s.when) : ""; return [el("b", {}, ask(s)), el("small", {}, stale(s) ? el("em", {}, icon("warn"), main(s).state === "changed" ? t("Made before the recording changed") : t("Its recording is gone")) : null, s.removed ? el("em", {}, t("Removed")) : null, el("span", {}, answer(s)), apart ? el("i", { class: "apart", dir: "auto" }, apart) : null, more.length ? el("i", {}, t("With {0}", more.map(nameOf).join(", "))) : null)];
      };
      const build = () => {
        const had = tree.contains(document.activeElement); nodes = []; const walk = (n, d, up) => { n.d = d; n.up = up; nodes.push(n); n.kids.forEach(k => walk(k, d + 1, n)); }; walk(growth(), 0, null);
        tree.replaceChildren(lines, ...nodes.map(n => { const [over, under] = face(n); n.over = el("span", { class: "asked" }, over); n.under = el("span", { class: "told" }, under); n.host = el("button", { type: "button", class: `node ${n.kind}`, onclick: () => choose(n) }, n.over, n.under); if (n.kind === "file") n.host.title = n.e.path; return n.host; })); mark(); place(); if (had) focus();
      };
      const nodeOf = () => group ? nodes.find(n => n.key === group) : nodes.find(n => n.key === (chosen || data.start.path)), focus = () => { const n = nodeOf(); if (n) n.host.focus({ preventScroll: true }); };
      const mark = () => { const now = nodeOf(); nodes.forEach(n => { n.host.toggleAttribute("aria-current", false); n.host.tabIndex = n === now ? 0 : -1; n.on = false; }); if (now) now.host.setAttribute("aria-current", "true"); else if (nodes[0]) nodes[0].host.tabIndex = 0; for (let n = now; n; n = n.up) n.on = true; };
      const place = () => {
        if (!nodes.length || !data) return; const W = field.clientWidth; if (!W) return; const size = NL.desk.text || 1, deep = Math.max(...nodes.map(n => n.kind === "file" ? n.d - .4 : n.d)) + 1; wide = W >= 560 * (.5 + .5 * size); tree.classList.toggle("upright", !wide);
        const COL = wide ? NL.clamp((W - 56) / deep, 236 * (.4 + .6 * size), 380 * size) : 22, R = { start: 9, step: 6, file: 3.2, more: 4 }; let bottom = 0;
        if (wide) {
          // Every first branch goes on where its cell stands, and the others go down from the end of its axon.
          for (const n of nodes) { n.x = 22 + n.d * COL; n.host.style.width = `${n.kind === "file" ? 200 * size : COL - 44}px`; n.host.style.setProperty("inset-inline-start", `${n.x + R[n.kind] + 9}px`); }
          const rows = []; for (const n of nodes) { n.row = n.up && n.up.kids[0] === n ? n.up.row : rows.push([]) - 1; rows[n.row].push(n); }
          let y = 12; for (const row of rows) { const small = row.every(n => n.kind === "more" || n.kind === "file"); y += Math.max(...row.map(n => n.over.offsetHeight)); for (const n of row) { n.y = y; n.host.style.top = `${y - n.over.offsetHeight}px`; } y += Math.max(...row.map(n => n.under.offsetHeight)) + (small ? 24 : 26); } bottom = y;
        } else { let y = 6; for (const n of nodes) { n.x = 20 + n.d * COL; n.host.style.width = `${W - n.x - 30}px`; n.host.style.setProperty("inset-inline-start", `${n.x + 17}px`); n.host.style.top = `${y}px`; n.y = y + Math.min(14 * size, n.over.offsetHeight / 2 + 3); y += n.host.offsetHeight + 12; } bottom = y; }
        const across = Math.max(...nodes.map(n => n.x)) + (wide ? COL : 0); tree.style.height = `${bottom + 10}px`; tree.style.width = wide ? `${Math.max(across + 12, 0)}px` : ""; draw(R, COL, Math.max(across + 12, W), bottom + 10);
      };
      const draw = (R, COL, W, H) => {
        lines.setAttribute("width", W); lines.setAttribute("height", H); const quiet = [], lit = [], cells = [], r = 13, end = n => n.x + COL - 22;
        for (const n of nodes) {
          if (n.up) { const p = n.up, a = n.x - R[n.kind], d = wide ? p.y === n.y ? `M${p.x} ${p.y}H${a}` : `M${p.x} ${p.y}H${end(p) - r}Q${end(p)} ${p.y} ${end(p)} ${p.y + r}V${n.y - r}Q${end(p)} ${n.y} ${end(p) + r} ${n.y}H${a}` : `M${p.x} ${p.y}V${n.y - 9}Q${p.x} ${n.y} ${p.x + 9} ${n.y}H${a}`; (n.on ? lit : quiet).push(d); }
          // An axon that ends here: a line with a small end, under the words.
          if (wide && !n.kids.length && (n.kind === "step" || n.kind === "start")) { (n.on ? lit : quiet).push(`M${n.x} ${n.y}H${end(n) - 8}`); cells.push(svg("circle", { cx: end(n) - 8, cy: n.y, r: 2.4, class: n.on ? "end on" : "end" })); }
          const now = n.host.hasAttribute("aria-current"), mark = `${n.kind}${n.on ? " on" : ""}${now ? " now" : ""}${n.s && n.s.removed || n.kind === "start" && data.start.here === false ? " gone" : ""}`;
          if (now) cells.push(svg("circle", { cx: n.x, cy: n.y, r: R[n.kind] + 4, class: "halo" })); if (n.kind === "more") for (const k of [8, 4]) cells.push(svg("circle", { cx: n.x, cy: n.y + (wide ? k * .6 : 0), r: R.more, class: mark })); cells.push(svg("circle", { cx: n.x, cy: n.y, r: R[n.kind], class: mark }));
        }
        lines.replaceChildren(svg("path", { d: quiet.join(""), class: "axon" }), svg("path", { d: lit.join(""), class: "axon on" }), ...cells);
      };
      tree.addEventListener("keydown", e => {
        const i = nodes.findIndex(n => n.host === document.activeElement); if (i < 0) return; const turned = document.documentElement.dir === "rtl", way = { ArrowDown: "next", ArrowUp: "last", ArrowRight: turned ? "up" : "in", ArrowLeft: turned ? "in" : "up", Home: "first", End: "end" }[e.key]; if (!way) return;
        e.preventDefault(); const n = { next: nodes[i + 1], last: nodes[i - 1], in: nodes[i].kids[0], up: nodes[i].up, first: nodes[0], end: nodes[nodes.length - 1] }[way]; if (n) { choose(n); focus(); const h = nodeOf(); if (h) h.host.scrollIntoView({ block: "nearest", inline: "nearest" }); }
      });

      // -- what stands beside the picture -------------------------------------------------------------------------------------
      const choose = n => { if (n.inside) n = n.up; if (n.kind === "more") { group = n.key; mark(); place(); tell(); return; } group = null; const key = n.kind === "start" ? "" : n.s.key, was = chosen; chosen = key; if (was !== key && nodes.some(q => q.kind === "more")) { build(); open(); } else { mark(); place(); } tell(); ctx.keep(); NL.foot(); };
      // A branch that opens needs room below its step.
      const open = () => { const n = nodeOf(), high = field.clientHeight; if (n && n.kids.length && n.y - field.scrollTop > high * .5) field.scrollTop = n.y - high * .3; };
      const fact = (name, ...what) => el("div", { class: "fact" }, el("h3", {}, name), ...what), long = sha => el("span", { class: "sha" }, el("code", { dir: "ltr", title: sha }, `${sha.slice(0, 16)}…`), button("", () => navigator.clipboard.writeText(sha).then(() => NL.say(t("The fingerprint is copied.")), NL.trouble), { icon: "copy", title: t("Copy the whole fingerprint (SHA-256)"), kind: "quiet" }));
      const source = (q, s) => { const [said, bad] = stateOf(q, s); return el("div", { class: "origin" }, el("p", {}, el("b", {}, q.kind === "run" ? (stepOf(q.path) || { title: nameOf(q) }).title : q.path), q.bytes ? ` ${weight(q.bytes)}` : ""), el("p", { class: bad ? "warn" : "soft" }, bad ? icon("warn") : null, said), q.sha256 ? long(q.sha256) : null); };
      const versions = v => [["neurolab", "NeuroLab"], ["python", "Python"], ["numpy", "NumPy"], ["system", ""]].filter(([k]) => v[k]).map(([k, name]) => `${name} ${v[k]}`.trim()).join(", ");
      const SIGN = { pass: ["check", "good"], warn: ["warn", "warn"], fail: ["close", "bad"] };
      // The same command once more: did it give the same numbers? Only said where there are numbers to compare.
      const repeated = s => { const old = data.steps.filter(q => q !== s && q.up === s.up && q.command && q.command === s.command && q.when < s.when && q.key_numbers.length).pop(); if (!old || !s.key_numbers.length) return null; const same = JSON.stringify([old.key_numbers, old.summary]) === JSON.stringify([s.key_numbers, s.summary]); return el("p", { class: same ? "soft" : "warn" }, same ? null : icon("warn"), same ? t("The same command gave the same numbers on {0}, {1}.", day(old.when), clock(old.when)) : t("The same command gave other numbers on {0}, {1}.", day(old.when), clock(old.when))); };
      const running = () => { const j = job && NL.jobs.get(job.id); return j && ["running", "waiting"].includes(j.state) ? j : null; };
      const go = async s => { try { job = await NL.run(s.again); tell(); } catch (e) { NL.trouble(e); } };
      const doing = s => {
        const j = running(); if (j && job.command === j.command && chosen === (job.of || (job.of = chosen))) return el("div", { class: "doing" }, el("p", { class: "soft" }, j.step || t("Working on it")), el("div", { class: "bar" }, el("i", { css: { "--p": `${Math.round((j.part || 0) * 100)}%` } })), button(t("Stop"), () => NL.stop(j.id), { icon: "stop" }));
        const q = main(s), lost = s.inputs.some(x => x.state === "gone"), failed = job && job.of === chosen && (NL.jobs.get(job.id) || {}).state === "failed" ? NL.jobs.get(job.id) : null, words = failed ? (failed.text || "").replace(/\x1b\[[\d;]*m/g, "").trim().split("\n").filter(x => x.trim()) : [];
        return el("div", { class: "doing" }, failed ? el("p", { class: "bad" }, (words.find(x => /^Error/.test(x)) || words.pop() || t("It did not work.")).replace(/^Error:\s*/, "")) : null,
          !s.command ? el("p", { class: "soft" }, t("It was made by a script, and no command was kept for it. Run the script again to repeat it.")) : lost ? el("p", { class: "soft" }, t("It cannot run again, because what it reads is not there.")) : q && q.state === "changed" ? el("p", { class: "soft" }, t("If you run it again, it reads the file as it is now.")) : null,
          el("div", { class: "acts" }, s.command && !lost && !s.removed ? button(t("Run it again"), () => go(s), { icon: "again", kind: "main" }) : null, s.command && s.tool_id ? button(t("With other settings"), () => ctx.open("tools", { tool: s.tool_id, command: s.command }), { icon: "tools" }) : null, s.removed ? button(t("Bring it back"), () => NL.ask("/api/restore-run", { id: s.id }).then(() => NL.tell("runs"), NL.trouble), { icon: "undo" }) : button(t("Open the result"), () => ctx.open("run", { id: s.id }), { icon: "results" }), s.holds_data && !s.removed && NL.SPACES.work.lay ? button(t("Put it on the desk"), () => NL.SPACES.work.lay(s.key), { icon: "record", title: t("Ask the next question about what came out") }) : null));
      };
      const tellStep = s => {
        const extra = s.summary.slice(1, 4).map(tidy), numbers = s.key_numbers.filter(k => typeof k[1] === "number").slice(0, 6), rest = others(s);
        return [el("header", {}, el("h2", {}, ask(s)), el("p", { class: "soft" }, [s.question ? s.tool : "", `${day(s.when)}, ${clock(s.when)}`].filter(Boolean).join(" · "))), el("div", { class: "outcome" }, el("p", {}, answer(s)), extra.map(x => el("p", { class: "soft" }, x)), repeated(s)), doing(s),
          s.command ? fact(t("Command"), NL.command(() => s.command).host) : null,
          fact(t("Settings"), s.settings.length ? el("table", {}, el("tbody", {}, s.settings.map(q => el("tr", { title: q.help }, el("th", { scope: "row" }, q.name), el("td", { dir: "auto" }, q.value.join(", ")), el("td", { class: "soft" }, q.usual !== null ? t("usually {0}", q.usual) : ""))))) : s.command ? el("p", { class: "soft" }, t("Every setting had its usual value.")) : el("p", { class: "soft" }, t("They were not kept, because a script made it.")), s.seed !== null && s.seed !== undefined ? el("p", {}, t("Seed for the random numbers: {0}", s.seed)) : null),
          s.inputs.length ? fact(t("Made from"), main(s) ? source(main(s), s) : null, rest.map(q => source(q, s))) : s.command ? null : fact(t("Made from"), el("p", { class: "soft" }, t("What the script read was not kept."))),
          numbers.length ? fact(t("Main numbers"), el("table", {}, el("tbody", {}, numbers.map(([name, v, unit]) => el("tr", {}, el("th", { scope: "row" }, name), el("td", {}, `${num(v, 4)}${unit ? ` ${tidy(unit)}` : ""}`)))))) : null,
          fact(t("Checks"), s.checks.length ? el("ul", { class: "checks" }, s.checks.map(c => { const [sign, tone] = SIGN[c.result] || SIGN.warn; return el("li", {}, el("i", { class: tone }, icon(sign)), el("span", {}, el("b", {}, c.name), el("small", {}, tidy(c.detail || "")))); })) : el("p", { class: "soft" }, t("None were made for this result."))),
          s.exports.length ? fact(t("Files made from it"), s.exports.map(e => el("div", { class: "origin" }, el("p", {}, el("b", {}, e.path), e.bytes ? ` ${weight(e.bytes)}` : ""), e.sha256 ? long(e.sha256) : null))) : null,
          fact(t("Made with"), el("p", {}, versions(s.made_with) || t("It was not kept.")))];
      };
      const tellStart = () => {
        const S = data.start, from = data.steps.filter(s => s.up === S.path), n = k => from.filter(s => (main(s) || {}).state === k).length, now = from.map(main).filter(Boolean), sha = (now.find(q => q.now) || {}).now, lost = from.filter(s => !s.kept_inputs).length;
        return [el("header", {}, el("h2", {}, S.name), el("p", { class: "soft" }, S.kind === "practice" ? t("Practice recording, made by NeuroLab") : S.kind === "data" ? t("Open data") : S.path)),
          el("div", { class: "outcome" }, el("p", {}, from.length === 1 ? t("One result was made from it.") : t("{0} results were made from it.", from.length)), S.here === false ? el("p", { class: "warn" }, icon("warn"), t("The recording is not there any more.")) : null, n("changed") ? el("p", { class: "warn" }, icon("warn"), t("It has changed since {0} of them were made.", n("changed"))) : null, n("same") ? el("p", { class: "soft" }, t("{0} were made from exactly this file.", n("same"))) : null, lost && S.kind !== "practice" ? el("p", { class: "soft" }, t("For {0} no fingerprint was kept (made before 0.5.1).", lost)) : null),
          el("div", { class: "doing" }, el("div", { class: "acts" }, S.here === false ? null : button(t("Put it on the desk"), () => (NL.SPACES.work.lay || (path => NL.open("home", { file: path }, { space: "work" })))(S.path), { icon: "record", kind: "main" }))),
          S.bytes ? fact(t("File"), el("p", {}, `${weight(S.bytes)}, ${t("last changed on {0}, {1}", day(S.time * 1000), clock(S.time * 1000))}`)) : null, sha && !lost ? fact(t("Fingerprint now"), long(sha)) : sha ? fact(t("Fingerprint now"), long(sha)) : null];
      };
      // All the equal steps in one list, with what differs between them.
      const tellGroup = g => { const all = [...g.all].reverse(), same = all.every(s => settingsOf(s) === settingsOf(all[0])); return [el("header", {}, el("h2", {}, ask(all[0])), el("p", { class: "soft" }, t("Asked {0} times of the same recording", all.length))), el("ul", { class: "equals" }, all.map(s => el("li", {}, el("button", { type: "button", onclick: () => { group = null; chosen = s.key; build(); tell(); ctx.keep(); NL.foot(); } }, el("small", {}, `${day(s.when)}, ${clock(s.when)}`), el("b", {}, answer(s)), same ? null : el("small", { dir: "auto" }, settingsOf(s) || t("usual settings"))))))]; };
      const tell = () => { if (!data || !data.start) return; const s = stepOf(chosen), g = group && nodes.find(n => n.key === group), top = side.scrollTop, at = `${group}${chosen}`; side.replaceChildren(...(g ? tellGroup(g) : s ? tellStep(s) : tellStart()).flat().filter(Boolean)); side.scrollTop = side.dataset.at === at ? top : 0; side.dataset.at = at; keep.disabled = !!g; };
      const save = () => NL.ask("/api/history/keep", chosen ? { run: chosen.split("/").pop() } : { file: data.start.path }).then(r => NL.say(t("Saved as {0}", r.path)), NL.trouble);

      // -- the beginnings, when nothing is chosen ----------------------------------------------------------------------------------
      const beginnings = starts => {
        page.hidden = true; list.hidden = false; ctx.title(t("History")); list.replaceChildren(el("div", { class: "wide" }, el("header", { class: "head" }, el("h1", {}, t("What was made from what")), el("p", {}, t("Every result goes back to a recording or a model. Choose one to see its steps."))), starts.length ? el("ul", { class: "rows" }, starts.map(S => el("li", {}, el("button", { type: "button", onclick: () => load(S.kind === "run" ? { run: S.path.split("/").pop() } : { file: S.path }) }, el("span", { class: "words" }, el("b", {}, S.name), el("small", {}, S.kind === "run" ? t("Begins with a simulation or a script") : S.kind === "file" ? S.here === false ? t("Not in the folder any more") : S.path : startNote(S))), el("span", { class: "latest" }, t("Latest: {0}", tidy(S.latest)), el("small", {}, NL.kept.ago(S.when))), el("span", { class: "many" }, S.steps === 0 ? t("no steps yet") : S.steps === 1 ? t("1 step") : t("{0} steps", S.steps)), icon("go"))))) : el("p", { class: "empty" }, t("Nothing was made yet. Ask a question about a recording on the desk, and its history begins here."))));
      };
      const load = async p => {
        const mine = ++turn; let got; try { got = await NL.ask(p.run ? `/api/history?run=${encodeURIComponent(p.run)}` : p.file ? `/api/history?file=${encodeURIComponent(p.file)}` : "/api/history"); } catch (e) { if (e.status === 404 && data && data.start) return load({ file: data.start.path }); if (mine !== turn || shut) return; if (e.status === 404) return load({}); throw e; }
        if (mine !== turn || shut) return; data = got; group = null; if (got.starts) { chosen = ""; nodes = []; beginnings(got.starts); ctx.keep(); NL.foot(); return; }
        chosen = got.chosen || (got.start.kind === "run" ? got.start.path : ""); page.hidden = false; list.hidden = true; const n = got.steps.length, brief = when => { const d = new Date(when); return isNaN(d) ? "" : d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" }); }, ends = n ? [brief(got.steps[0].when), brief(got.steps[n - 1].when)] : []; sub.textContent = [got.start.name, n === 1 ? t("one step") : t("{0} steps", n), ends.length ? ends[0] === ends[1] ? ends[0] : t("{0} to {1}", ...ends) : ""].filter(Boolean).join(" · "); ctx.title(got.start.name); build(); tell(); ctx.keep(); NL.foot(); const now = nodeOf(); if (now) now.host.scrollIntoView({ block: "nearest", inline: "nearest" });
      };
      const here = () => chosen ? { run: chosen.split("/").pop() } : data && data.start ? { file: data.start.path } : {};
      const offs = [NL.on("job", j => { if (!job || j.id !== job.id) return; if (["running", "waiting"].includes(j.state)) { const bar = side.querySelector(".doing .bar i"); if (bar) { bar.style.setProperty("--p", `${Math.round((j.part || 0) * 100)}%`); side.querySelector(".doing p").textContent = j.step || t("Working on it"); return; } } tell(); }), NL.on("job-end", j => { if (job && j.id === job.id && j.saved.length) { const id = j.saved[j.saved.length - 1].split("/").pop(); job = null; load({ run: id }).catch(NL.trouble); } }), NL.on("runs", () => load(here()).catch(NL.trouble))];
      const sized = new ResizeObserver(() => place()); sized.observe(field); if (document.fonts) document.fonts.ready.then(() => { if (!shut) place(); }); load(params).catch(NL.trouble);
      return { params: here, take: p => load(p).catch(NL.trouble), show: on => { if (on) place(); }, command: () => { const s = data && data.steps && stepOf(chosen); return s ? s.command : ""; }, close: () => { shut = true; sized.disconnect(); offs.forEach(f => f()); } };
    },
  };
})(globalThis.NL || (globalThis.NL = {}));
