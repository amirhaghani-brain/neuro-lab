// Add what NeuroLab does not have: tools, readers and blocks of your own, and packs from other people. Nothing from a pack runs before you have seen it.
"use strict";
(NL => {
  const el = NL.el, button = NL.button, icon = NL.icon;
  const STARTS = [
    ["tool", "tools", "A tool", "One question, and the Python that answers it. It gets a form, charts and a report", "my-tool"],
    ["reader", "files", "A file reader", "Opens a kind of recording that NeuroLab does not know yet", "my-amplifier"],
    ["block", "script", "A block", "A step for the canvas: what comes in, what goes out", "my-block"],
    ["neuron", (NL.pages.station || {}).icon || "wiring", "A neuron", "Equations as text. Watch it live while you write", ""]];
  const slug = text => text.toLowerCase().replace(/\.py$/, "").replace(/[^a-z0-9]+/g, "-").replace(/^[^a-z]+|-+$/g, "");
  const size = n => n < 1000 ? `${n} bytes` : n < 1e6 ? `${(n / 1e3).toFixed(n < 1e4 ? 1 : 0)} kB` : `${(n / 1e6).toFixed(1)} MB`;
  const by = p => [p.author && `By ${p.author}`, `version ${p.version}`, p.licence && `licence ${p.licence}`].filter(Boolean).join(", ").replace(/^v/, "V");
  const send = given => NL.ask("/api/packs", given);

  // -- a window that asks ---------------------------------------------------------------------------------------
  const sheet = (title, body, acts) => { const box = el("dialog", { class: "asksheet", "aria-label": title }, el("h2", {}, title), body, el("footer", {}, button("Cancel", () => box.close()), ...acts(() => box.close()))); document.body.append(box); box.addEventListener("close", () => box.remove()); box.showModal(); (box.querySelector(".inside input, .inside button") || box.querySelector("footer .main") || box).focus(); return box; };

  // What is in a pack that arrived, file by file, before anything of it is added.
  NL.lookInside = async file => {
    const p = await NL.ask("/api/packs/look", file), text = el("pre", { class: "codeview", hidden: true }), files = el("ul", { class: "filelist" }); let programs = false;
    const read = async (name, at) => { const same = text.dataset.of === name && !text.hidden; files.querySelectorAll("button").forEach(b => b.setAttribute("aria-expanded", b === at && !same)); if (same) { text.hidden = true; return; } try { text.textContent = (await NL.ask(`/api/packs/text?token=${p.token}&file=${encodeURIComponent(name)}`)).text; text.dataset.of = name; text.hidden = false; text.scrollTop = 0; } catch (e) { NL.trouble(e); } };
    files.append(...p.files.map(f => el("li", {}, /\.(npz|npy)$/.test(f) ? el("span", {}, f) : el("button", { type: "button", "aria-expanded": "false", onclick: e => read(f, e.currentTarget) }, f), p.programs.includes(f) ? el("em", {}, "Python") : null, el("small", {}, size(p.sizes[f] || 0)))));
    const many = p.programs.length, body = el("div", { class: "inside" }, el("p", { class: "soft" }, by(p)), p.about ? el("p", {}, p.about) : null, el("p", {}, `It holds ${p.told}. Choose a file to read it.`), files, text,
      many ? el("div", { class: "notice care" }, el("span", {}, `${many === 1 ? "One file holds" : `${many} files hold`} Python. A program can do whatever you can do on this computer, so ${many === 1 ? "it stays" : "they stay"} out unless you want ${many === 1 ? "it" : "them"}.`), NL.toggle({ label: many === 1 ? "Add it too, I trust its maker" : "Add them too, I trust their maker", value: false, onChange: v => { programs = v; } }).host) : null,
      p.needs.length ? el("p", { class: "soft" }, `Its programs use these Python packages: ${p.needs.join(", ")}.`) : null, p.there ? el("p", {}, `This project has version ${p.there} of it. Adding it replaces that one, with any change you made in its folder.`) : null);
    sheet(p.title, body, shut => [button(p.there ? "Replace it" : "Add it", async () => { try { const r = await send({ do: "add", token: p.token, programs, replace: !!p.there }); shut(); NL.tell("files"); NL.tell("packs"); NL.say(`${r.title} is in this project now: ${r.told}.`, { act: ["Look at it", () => NL.open("extend")] }); } catch (e) { NL.trouble(e); } }, { kind: "main" })]);
  };

  NL.pages.extend = {
    name: "Extend NeuroLab", short: "Extend", icon: "plus", about: "Tools, readers and blocks of your own, and packs from other people", one: true,
    open(host, params, ctx) {
      const box = el("div", { class: "wide extend" }), pick = el("input", { type: "file", hidden: true, accept: ".neuropack", onchange: () => { const f = pick.files[0]; pick.value = ""; if (f) NL.lookInside(f).catch(NL.trouble); } }); let shut = false, held = null; host.append(el("div", { class: "scroll" }, box, pick));
      const station = path => NL.open("station", { path }, { from: ctx.tab, beside: host.clientWidth > 1000 });
      const start = async ([kind, , , , name]) => { if (kind === "neuron") { NL.open("station", { example: "leaky", fresh: true }, { from: ctx.tab, fresh: true }); return; } const said = slug(await NL.askName(`Name of the ${kind}`, name) || ""); if (!said) return; try { const r = await send({ do: "new", kind, name: said }); NL.tell("files"); load(); station(r.path); NL.say({ tool: "It works as it stands. Change it, save it, and run it under Tools.", reader: "Say in it which files it opens, and how to read them.", block: "It is on the canvas now, under Yours." }[kind]); } catch (e) { NL.trouble(e); } };
      const trust = r => sheet(`Let ${r.name}.py run?`, el("div", { class: "inside" }, el("p", {}, `It came with this project and opens files that end in ${r.endings.join(", ")}. It is Python: it can do whatever you can do on this computer. Read it first.`)), done => [button("Read it", () => { done(); station(r.path); }), button("Let it run", async () => { try { await send({ do: "trust", path: r.path }); done(); load(); } catch (e) { NL.trouble(e); } }, { kind: "main" })]);
      const row = (name, note, ...acts) => el("li", {}, el("div", {}, el("b", {}, name), el("small", {}, note)), el("div", { class: "acts" }, acts));
      const yours = () => [...held.tools.map(t => row(t.name, t.trouble ? `It cannot be used yet: ${t.trouble}` : t.question, t.path ? button("Edit", () => station(t.path), { kind: "quiet" }) : null, button("Use it", () => NL.open("tools", { tool: `own/${t.name}` }, { from: ctx.tab })))),
        ...held.readers.map(r => row(r.name, `Opens ${r.endings.join(", ")}`, r.path ? button("Edit", () => station(r.path), { kind: "quiet" }) : null, r.trusted ? null : button("Let it run", () => trust(r)))),
        ...held.blocks.map(b => row(b.name, "A block on the canvas, under Yours", b.path.endsWith(".py") ? button("Edit", () => station(b.path), { kind: "quiet" }) : null, button("Open the canvas", () => NL.open("canvas", {}, { from: ctx.tab }))))];
      const remove = p => sheet(`Remove ${p.title}?`, el("div", { class: "inside" }, el("p", {}, `Its folder packs/${p.name} is deleted, with any change you made in it.`)), done => [button("Remove it", async () => { try { await send({ do: "remove", name: p.name }); done(); NL.tell("files"); load(); } catch (e) { NL.trouble(e); } }, { kind: "main" })]);
      const card = p => el("article", { class: "wired" }, el("h3", {}, p.title), el("p", { class: "many" }, by(p)), el("p", {}, p.about || `It holds ${p.told}.`), el("details", {}, el("summary", {}, p.told[0].toUpperCase() + p.told.slice(1)), el("ul", { class: "filelist" }, p.files.filter(f => f.includes("/")).map(f => el("li", {}, /\.(toml|neuro|py|flow)$/.test(f) && !p.installed_with_python ? el("button", { type: "button", onclick: () => /\.flow$/.test(f) ? NL.open("canvas", { path: `packs/${p.name}/${f}` }, { from: ctx.tab }) : station(`packs/${p.name}/${f}`) }, f) : el("span", {}, f))))),
        p.left_out.length ? el("p", { class: "soft" }, `Left out: ${p.left_out.join(", ")}. ${p.left_out.length === 1 ? "It holds" : "They hold"} Python. Add the pack again if you want ${p.left_out.length === 1 ? "it" : "them"}.`) : null, p.installed_with_python ? el("p", { class: "soft" }, "It came with a Python package.") : el("div", { class: "doing" }, button("Remove", () => remove(p), { kind: "quiet" })));
      const make = () => {
        const chosen = new Set(held.own), given = { name: "", about: "", author: "", licence: "" }, field = (key, label, hint, help) => { const id = `pk-${key}`; return el("div", { class: "field" }, el("label", { for: id }, label), el("input", { id, type: "text", placeholder: hint, autocomplete: "off", oninput: e => { given[key] = e.target.value; } }), help ? el("small", {}, help) : null); };
        const all = on => { files.querySelectorAll("input").forEach(i => { if (i.checked !== on) i.click(); }); }, some = el("div", { class: "goesrow tight" }, el("b", {}, "What goes in"), button("All", () => all(true), { kind: "chip" }), button("None", () => all(false), { kind: "chip" }));
        const files = el("ul", { class: "filelist" }, held.own.map(f => el("li", {}, el("label", {}, el("input", { type: "checkbox", checked: true, onchange: e => { if (e.target.checked) chosen.add(f); else chosen.delete(f); } }), f))));
        const body = el("div", { class: "inside" }, el("p", {}, "Everything you chose goes into one file. Whoever adds it to a project can use it as you do."), el("div", { class: "fields" }, field("name", "Name", "my-lab"), field("about", "What is it for?", "One sentence"), field("author", "Your name", "Not needed"), field("licence", "Licence", "MIT, or CC BY 4.0", "Says what others may do with it")), some, files);
        sheet("Make a pack", body, done => [button("Make the file", async () => { const ask = async replace => { try { return await send({ do: "make", ...given, files: [...chosen], replace }); } catch (e) { if (!replace && /is there already/.test(e.message)) { if (await sure("There is a pack file with this name already. Replace it?")) return ask(true); return null; } throw e; } };
          if (!slug(given.name)) { NL.say("Give the pack a name first.", { bad: true }); return; } if (!chosen.size) { NL.say("Choose at least one file.", { bad: true }); return; }
          try { const r = await ask(false); if (!r) return; done(); made(r); } catch (e) { NL.trouble(e); } }, { kind: "main" })]);
      };
      const sure = question => new Promise(ok => { let yes = false; sheet(question, "", done => [button("Replace it", () => { yes = true; done(); }, { kind: "main" })]).addEventListener("close", () => ok(yes)); });
      const made = r => sheet(`${r.path} is ready`, el("div", { class: "inside" }, el("p", {}, `It holds ${r.told}, and it lies in this project. Nothing was sent anywhere.`), ...(r.care.length ? [el("div", { class: "notice care" }, el("span", {}, `Look at this before you share it: ${r.care.join("; ")}.`))] : []), r.licence ? null : el("p", { class: "soft" }, "It has no licence, so others may look at it but not use it.")), done => [button("Save a copy", () => { const a = el("a", { href: `/api/packs/file?name=${encodeURIComponent(r.path)}`, download: r.path }); document.body.append(a); a.click(); a.remove(); done(); }, { icon: "below", kind: "main" })]);
      const paint = () => {
        const mine = yours();
        box.replaceChildren(el("header", { class: "bartop" }, el("h1", {}, "Extend NeuroLab")), el("p", { class: "lede" }, "Add what is not here yet. What you make works like everything else in this window, and one file takes it to somebody else."),
          el("div", { class: "begins" }, STARTS.map(s => el("button", { type: "button", onclick: () => start(s) }, icon(s[1]), el("b", {}, s[2]), el("small", {}, s[3])))),
          ...(mine.length ? [el("h2", {}, "Yours"), el("ul", { class: "ownlist" }, mine)] : []),
          el("h2", {}, "Packs"), el("p", { class: "lede" }, "A pack is one file with models, tools, blocks, canvases or connectomes that somebody made. You see what is in it before anything is added."),
          el("div", { class: "goesrow" }, button("Add a pack", () => pick.click(), { icon: "files", kind: "main" }), button("Make a pack", make, { icon: "plus", title: held.own.length ? "" : "Make a model, a tool or a canvas first" }), el("span", { class: "soft" }, "Or drop a .neuropack file on this window.")),
          held.packs.length ? el("div", { class: "wirings" }, held.packs.map(card)) : el("p", { class: "soft" }, "There is no pack in this project yet."),
          el("p", { class: "from" }, el("a", { href: "#", onclick: e => { e.preventDefault(); NL.open("guide", { at: "extend" }, { beside: true }); } }, "How to write a tool, a reader and a block, in the guide")));
      };
      const load = () => NL.ask("/api/packs").then(r => { if (shut) return; held = r; paint(); }, NL.trouble); load(); const offs = ["files", "packs"].map(n => NL.on(n, load));
      return { command: () => "lab pack", params: () => ({}), close: () => { shut = true; offs.forEach(f => f()); }, show() {} };
    },
  };
  NL.finders.push(() => [{ name: "Make a tool of your own", note: "Extend", more: "plugin extension python add new", icon: "plus", go: how => NL.open("extend", {}, how) }, { name: "Add a pack", note: "Extend", more: "plugin extension share neuropack install", icon: "plus", go: how => NL.open("extend", {}, how) }]);
})(globalThis.NL || (globalThis.NL = {}));
