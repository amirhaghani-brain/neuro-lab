// What every page needs from the window: the server, messages, menus, memory, finding, and what is running.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, icon = NL.icon, button = NL.button, $ = id => document.getElementById(id);

  // -- talking to the server --------------------------------------------------------------------------
  NL.ask = async (path, body, { raw = false } = {}) => {
    let r; try { r = await fetch(path, body === undefined ? { cache: raw === "keep" ? "default" : "no-store" } : { method: "POST", headers: { "X-NeuroLab": "1", ...(body instanceof Blob ? {} : { "Content-Type": "application/json" }) }, body: body instanceof Blob ? body : JSON.stringify(body) }); }
    catch { throw new Error("NeuroLab does not answer. It was stopped. Start it again to go on."); }
    if (!r.ok) { let t = r.statusText; try { t = (await r.json()).error || t; } catch { /* the status says enough */ } const e = new Error(t); e.status = r.status; throw e; }
    return raw ? r.arrayBuffer() : r.json();
  };
  NL.say = (text, { bad = false, act = null, stay = 5200 } = {}) => { const t = el("div", { class: `toast${bad ? " bad" : ""}` }, el("span", {}, text), act ? button(act[0], () => { act[1](); t.remove(); }) : null, button("", () => t.remove(), { icon: "close", title: "Close", kind: "quiet" })); $("toasts").append(t); if (stay) setTimeout(() => t.remove(), bad ? stay * 2 : stay); return t; };
  NL.trouble = e => { console.error(e); NL.say(e.message || String(e), { bad: true }); };
  NL.menu = (at, rows) => {
    document.querySelectorAll(".menu").forEach(m => m.remove()); const box = el("div", { class: "menu", role: "menu" }); const shut = () => { box.remove(); removeEventListener("pointerdown", out, true); removeEventListener("keydown", key, true); }, out = e => { if (!box.contains(e.target)) shut(); };
    const key = e => { const b = [...box.querySelectorAll("button")], i = b.indexOf(document.activeElement); if (e.key === "Escape") { e.stopPropagation(); shut(); if (at.focus) at.focus(); } else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); b[(i + (e.key === "ArrowDown" ? 1 : -1) + b.length) % b.length].focus(); } };
    for (const r of rows.filter(Boolean)) box.append(r === "-" ? el("hr") : typeof r === "string" ? el("h4", {}, r) : el("button", { type: "button", role: "menuitem", onclick: () => { shut(); r.go(); } }, r.icon ? icon(r.icon) : null, el("span", {}, r.name, r.note ? el("small", {}, r.note) : null)));
    document.body.append(box); const q = at.getBoundingClientRect ? at.getBoundingClientRect() : { left: at.x, bottom: at.y, top: at.y, right: at.x }; const w = box.offsetWidth, h = box.offsetHeight; box.style.left = Math.max(6, Math.min(q.left, innerWidth - w - 6)) + "px"; box.style.top = (q.bottom + 4 + h > innerHeight - 6 ? Math.max(6, q.top - h - 4) : q.bottom + 4) + "px";
    setTimeout(() => { addEventListener("pointerdown", out, true); addEventListener("keydown", key, true); const f = box.querySelector("button"); if (f) f.focus({ preventScroll: true }); }); return shut;
  };
  // A page tells the others what happened: a model was saved, a run is ready, a region was chosen.
  const ears = new Map(); NL.on = (what, f) => { if (!ears.has(what)) ears.set(what, new Set()); ears.get(what).add(f); return () => ears.get(what).delete(f); }; NL.tell = (what, value) => [...(ears.get(what) || [])].forEach(f => { try { f(value); } catch (e) { console.error(e); } });

  // -- memory ---------------------------------------------------------------------------------------------------
  NL.desk = {}; let held = {}; const sendDesk = NL.later(() => { const c = held; held = {}; NL.ask("/api/desk", c).catch(() => {}); }, 600);
  NL.keep = changes => { Object.assign(NL.desk, changes); Object.assign(held, changes); sendDesk(); };

  // -- find anything ----------------------------------------------------------------------------------------------
  NL.finders = [];
  NL.palette = async ({ pane = null } = {}) => {
    const box = el("dialog", { class: "palette", "aria-label": "Find" }), input = el("input", { type: "text", placeholder: "A page, a lesson, a tool, a run, a file", "aria-label": "Find" }), list = el("ul", { role: "listbox" }); let rows = [], at = 0, shown = []; box.append(input, list); document.body.append(box); box.showModal(); box.addEventListener("close", () => box.remove()); box.addEventListener("click", e => { if (e.target === box) box.close(); });
    const go = (r, e) => { box.close(); r.go({ pane, beside: e && (e.ctrlKey || e.metaKey) }); };
    const paint = () => { const words = input.value.toLowerCase().split(/\s+/).filter(Boolean); shown = rows.map(r => { const t = `${r.name} ${r.note || ""} ${r.more || ""}`.toLowerCase(); if (!words.every(w => t.includes(w))) return null; const n = r.name.toLowerCase(); return [r, words.reduce((s, w) => s + (n.startsWith(w) ? 3 : n.includes(w) ? 2 : 0), 0) + (r.top || 0)]; }).filter(Boolean).sort((a, b) => b[1] - a[1]).slice(0, 60).map(r => r[0]); at = 0; list.replaceChildren(...shown.map((r, i) => el("li", { role: "option", class: i ? "" : "on", onclick: e => go(r, e), onpointermove: () => { if (at !== i) { at = i; mark(); } } }, icon(r.icon || "more"), el("span", {}, r.name), r.note ? el("small", {}, r.note) : null))); if (!shown.length) list.append(el("li", {}, "Nothing has that name.")); };
    const mark = () => [...list.children].forEach((e, i) => { e.classList.toggle("on", i === at); if (i === at) e.scrollIntoView({ block: "nearest" }); });
    input.addEventListener("input", paint); input.addEventListener("keydown", e => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); at = (at + (e.key === "ArrowDown" ? 1 : -1) + shown.length) % Math.max(1, shown.length); mark(); } if (e.key === "Enter" && shown[at]) { e.preventDefault(); go(shown[at], e); } });
    rows = Object.entries(NL.pages).filter(([, p]) => p.name && !p.quiet).map(([id, p]) => ({ name: t(p.name), note: t(p.about), icon: p.icon, top: 1, go: how => NL.open(id, {}, { ...how, fresh: !!how.pane }) })); if (!pane) rows.push(...Object.entries(NL.SPACES).map(([id, S]) => ({ name: t("Go to {0}", t(S.name)), note: t(S.about), more: "space", icon: "desk", go: () => NL.go(id) }))); paint(); input.focus();
    for (const f of NL.finders) Promise.resolve(f()).then(more => { if (!box.isConnected) return; rows.push(...more); paint(); }).catch(() => {});
  };

  // -- what is running ----------------------------------------------------------------------------------------------
  NL.jobs = new Map(); let tray = null, clock = 0; const since = {};
  const busy = () => { const run = [...NL.jobs.values()].filter(j => j.state === "running" || j.state === "waiting"), b = $("busy"); if (!b) return; const say = run.length ? `${run.length} running` : NL.jobs.size ? "Runs" : ""; if (b.dataset.say !== say) { b.dataset.say = say; b.replaceChildren(...(say ? [button(say, () => trayed(), { icon: run.length ? "play" : "results", kind: "quiet" })] : [])); } if (tray) fill(); };
  NL.on("busy", () => { const b = $("busy"); if (b) delete b.dataset.say; busy(); });
  const act = j => [j.state === "running" || j.state === "waiting" ? button("", () => NL.ask("/api/stop", { id: j.id }).then(() => poll(true), NL.trouble), { icon: "stop", title: "Stop", kind: "quiet" }) : null, j.saved.length ? button("Open", () => NL.open("run", { id: j.saved[j.saved.length - 1].split("/").pop() }), {}) : null];
  const fill = () => tray.lastChild.replaceChildren(...[...NL.jobs.values()].reverse().slice(0, 40).map(j => el("div", { class: "job" }, el("b", {}, j.title), el("small", {}, j.state === "running" ? j.step || "Running" : { waiting: "Waiting for its turn", done: `Done in ${NL.num(j.seconds)} s`, failed: "It did not work. Open its page to read why.", stopped: "Stopped" }[j.state]), el("div", { class: "acts" }, act(j)), j.state === "running" ? el("div", { class: "bar" }, el("i", { css: { "--p": `${Math.round(j.part * 100)}%` } })) : null)));
  const trayed = () => { if (tray) { tray.remove(); tray = null; return; } tray = el("aside", { class: "jobs", "aria-label": "Runs" }, el("header", {}, "Runs", button("", trayed, { icon: "close", title: "Close", kind: "quiet" })), el("div")); document.body.append(tray); fill(); };
  const poll = async now => {
    clearTimeout(clock); try { const { jobs } = await NL.ask("/api/jobs?since=" + encodeURIComponent(JSON.stringify(since))); for (const j of jobs) { const old = NL.jobs.get(j.id), text = (old ? old.text : "") + j.text; since[j.id] = j.length; const job = { ...j, text: text.slice(-400000) }; NL.jobs.set(j.id, job); if (!old || old.state !== j.state || j.text || old.part !== j.part || old.step !== j.step || JSON.stringify(old.stage) !== JSON.stringify(j.stage)) NL.tell("job", job); if (old && !["done", "failed", "stopped"].includes(old.state) && ["done", "failed", "stopped"].includes(j.state)) { NL.tell("job-end", job); if (j.saved.length) NL.tell("runs"); } } } catch { /* asked again below */ }
    busy(); const run = [...NL.jobs.values()].some(j => j.state === "running" || j.state === "waiting"); clock = setTimeout(poll, run ? 250 : 6000);
  };
  NL.run = async (command, tag = "") => { const j = await NL.ask("/api/command", { command, tag }); NL.jobs.set(j.id, { ...j, stage: {} }); since[j.id] = j.length; poll(); return j; };
  NL.script = async (text, name, tag = "", title = "") => { const j = await NL.ask("/api/script", { text, name, tag, title }); NL.jobs.set(j.id, { ...j, stage: {} }); since[j.id] = j.length; poll(); return j; };
  NL.stop = id => NL.ask("/api/stop", { id }).then(() => poll());

  // What the welcome or the settings were told. SAID is nothing when the questions were skipped.
  NL.answer = said => { const { level = "", goal = "", ...look } = said || {}; NL.look(said ? look : {}); NL.about({ level, goal }); if (NL.SPACES[goal]) NL.go(goal); };

  NL.launch = async at => {
    NL.state = await NL.ask("/api/state"); NL.desk = NL.state.desk || {}; NL.look({}, false); NL.arrange();
    // The welcome, once. A link that leads to a page goes there first, and the questions wait.
    if (!NL.desk.you && !at && NL.welcome) { let said = null; try { said = await NL.welcome({ first: true, now: { level: "", goal: "", theme: NL.desk.theme || "", text: NL.desk.text || 1, language: NL.desk.language || "" }, languages: NL.LANGUAGES, look: c => NL.look(c, false) }); } catch (e) { console.error(e); } NL.answer(said); }
    // The AppImage offers once to stand in the menu of the desktop. Later it is in the settings.
    if (NL.state.packed && !NL.state.in_menu && !NL.desk.offered) { NL.keep({ offered: true }); setTimeout(() => NL.say(NL.t("NeuroLab can stand in the application menu of your computer."), { stay: 20000, act: [NL.t("Add it"), () => NL.ask("/api/menu", {}).then(() => { NL.state.in_menu = true; }, NL.trouble)] }), 4000); }
    NL.frames(); poll(); if (at) { const [page, query = ""] = at.split("?"), params = Object.fromEntries(new URLSearchParams(query)); if (NL.SPACES[page]) NL.go(page); else if (NL.pages[page]) NL.open(page, params); history.replaceState(null, "", "/"); }
    addEventListener("pagehide", () => { NL.rememberNow(); Object.keys(held).length && fetch("/api/desk", { method: "POST", keepalive: true, headers: { "X-NeuroLab": "1", "Content-Type": "application/json" }, body: JSON.stringify(held) }); });
    addEventListener("keydown", e => { const c = e.ctrlKey || e.metaKey, far = c && e.altKey && /^Digit[1-3]$/.test(e.code) ? Object.keys(NL.SPACES)[+e.code.slice(5) - 1] : ""; if (far) { e.preventDefault(); NL.go(far, { beside: e.shiftKey }); } else if (c && e.key.toLowerCase() === "k") { e.preventDefault(); NL.palette(); } else if (c && e.key === "\\") { e.preventDefault(); NL.split(e.shiftKey ? "col" : "row"); } else if (e.altKey && e.key.toLowerCase() === "w" && NL.front()) { e.preventDefault(); NL.close(NL.front().tab.id); } else if (e.altKey && /^[1-9]$/.test(e.key)) { if (NL.pickPane(+e.key - 1)) e.preventDefault(); } });
    addEventListener("dragover", e => { if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) e.preventDefault(); }); addEventListener("drop", e => { if (!e.dataTransfer || !e.dataTransfer.files.length) return; e.preventDefault(); NL.take([...e.dataTransfer.files]); });
  };
  // Files that are dropped on the window: scripts and models open in the Station, recordings go to the data folder.
  NL.bring = async files => { const held = {}; for (const f of files) held[f.name] = await f.text(); const r = await NL.ask("/api/import", { files: held }); NL.open("station", { text: r.text, name: r.name }, { fresh: true }); NL.say(`${r.source} model opened as a program in Neuro. ${r.notes.length ? "What changed on the way is written at its top." : "Change anything and see what happens."}`); };
  NL.take = async files => { const models = files.filter(f => /\.(ode|nml|xml)$/i.test(f.name) && f.size < 2e6); if (models.length) NL.bring(models).catch(NL.trouble); for (const f of files) if (!models.includes(f)) try { if (/\.neuropack$/i.test(f.name)) { await NL.lookInside(f); continue; } if (/\.flow$/i.test(f.name) && f.size < 2e7) { NL.open("canvas", { flow: NL.readFlow(await f.text()), name: f.name, dirty: true }, { fresh: true }); continue; } if (/\.(neuro|py|toml)$/i.test(f.name) && f.size < 2e6) { NL.open("station", { text: await f.text(), name: f.name }, { fresh: true }); continue; } const at = NL.say(`Copying ${f.name}…`, { stay: 0 }), r = await NL.ask("/api/upload?name=" + encodeURIComponent(f.name), f); at.remove(); NL.tell("files"); NL.say(`${f.name} is in your data folder.`, { act: ["Put it on the desk", () => NL.open("home", { file: r.path }, { space: "work" })] }); } catch (e) { NL.trouble(e); } };
})(globalThis.NL || (globalThis.NL = {}));
