// What comes after a project: its ideas come back as questions, weeks later and with other numbers, and its task can be built from an empty page.
// Why this way, and how sure the studies are: docs/learning.md.
"use strict";
(NL => {
  const el = NL.el, button = NL.button, icon = NL.icon, DAY = 864e5, { memory, remember, asks, ownOf } = NL.learning;

  // -- when a question comes back ---------------------------------------------------------------------------------
  // GAPS are the days after a right answer. A question that was missed is new again after SOON days. KEPT: the level from which an idea counts as learned, a right answer at least three weeks later.
  const GAPS = [7, 21, 60, 150], SOON = 2, KEPT = 2, MOST = 8;
  // A card: n is how many reviews in a row were right, due the time of the next one, seen how often it was asked.
  const after = (card, how, now, early = false) => {
    const c = { n: 0, seen: 0, right: 0, ...card }, n = how === "shown" ? 0 : how === "alone" && !early ? Math.min(c.n + 1, GAPS.length) : c.n;
    return { n, due: now + DAY * (how === "shown" ? SOON : GAPS[Math.min(n, GAPS.length - 1)]), seen: c.seen + 1, right: c.right + (how === "alone" ? 1 : 0), last: how };
  };
  // The cards of the projects that are behind this person. Only ideas whose step was done are asked, because nobody can remember what they skipped.
  const cardsOf = (m, lessons = NL.lessons, ideas = NL.ideas) => ideas.flatMap(q => {
    const L = lessons.find(x => x.id === q.of), since = (m.built || {})[q.of] || (m.ended || {})[q.of]; if (!L || !since) return []; const did = ((m.done || {})[q.of] || []).includes(q.at) || !L.steps[q.at] || !L.steps[q.at].ask || (m.built || {})[q.of]; if (!did) return [];
    const c = (m.cards || {})[q.id], shown = ((m.how || {})[q.of] || {})[q.at] === "shown"; return [{ q, card: c || { n: 0, seen: 0, right: 0, due: since + DAY * (shown ? SOON : GAPS[0]) } }];
  });
  // Which questions to ask now: the ones that have waited longest, and then in an order in which neighbours come from different projects.
  const apart = list => { const out = [], rest = [...list]; while (rest.length) { const last = out.length ? out[out.length - 1].q.of : "", i = Math.max(0, rest.findIndex(x => x.q.of !== last)); out.push(...rest.splice(i, 1)); } return out; };
  const waiting = (m, now, lessons, ideas) => cardsOf(m, lessons, ideas).filter(x => x.card.due <= now).sort((a, b) => a.card.due - b.card.due);
  NL.schedule = { GAPS, SOON, KEPT, MOST, after, cardsOf, waiting, apart };
  NL.practiceDue = () => waiting(memory(), Date.now()).length;
  NL.practiceFor = L => NL.ideas.filter(q => q.of === L.id);
  // An idea is learned when it was still there weeks later, without help. A project is learned when all its ideas are.
  NL.lessonKept = L => { const m = memory(), all = NL.practiceFor(L); return all.length > 0 && all.every(q => ((m.cards || {})[q.id] || { n: 0 }).n >= KEPT); };
  const when = (t, now = Date.now()) => { const d = Math.round((t - now) / DAY); return d <= 0 ? "today" : d === 1 ? "tomorrow" : d < 14 ? `in ${d} days` : d < 60 ? `in ${Math.round(d / 7)} weeks` : `in ${Math.round(d / 30)} months`; };

  // -- a round of questions, as a lesson that is not one of the projects ---------------------------------------------------
  const stepOf = (q, n, lots) => ({ ...q.asks[n % q.asks.length](lots), idea: q, from: { of: q.of, step: q.at } });
  NL.practice = ({ seed = Date.now() % 1e6, now = Date.now() } = {}) => {
    const m = memory(), lots = NL.lots(seed), due = waiting(m, now), early = !due.length, list = early ? cardsOf(m).sort((a, b) => a.card.due - b.card.due) : due; if (!list.length) return null;
    const round = apart(list.slice(0, MOST)), left = Math.max(0, due.length - MOST), said = new Map(), again = new Set(), L = {
      loose: true, quiz: true, id: "practice", title: "Questions that come back", back: "Projects",
      steps: [...round.map(({ q, card }) => stepOf(q, card.seen, lots)), { say: "That was it.", end: true }],
      onSolve(i, how, player) {
        const q = L.steps[i].idea; if (!q || again.has(i)) return; const m = memory(), was = (cardsOf(m).find(x => x.q.id === q.id) || {}).card, card = after(was, how, Date.now(), early); said.set(q, { how, card }); remember({ cards: { ...m.cards, [q.id]: card } });
        // What was gone is asked once more before the round ends, in another way.
        if (how === "shown") { L.steps.splice(-1, 0, stepOf(q, card.seen, lots)); again.add(L.steps.length - 2); player.paint(); }
      },
      ending(player) {
        const rows = [...said], own = rows.filter(([, r]) => r.how === "alone").length; return el("div", { class: "ending" }, rows.length ? el("p", { class: "tally" }, el("b", {}, `${own} of ${rows.length}`), " from memory, without help") : el("p", {}, "You answered none this time. The questions wait for you."),
          rows.length ? el("ul", { class: "kept-ideas" }, rows.map(([q, r]) => el("li", { class: r.how }, el("i", {}, r.how === "alone" ? icon("check") : null), el("span", {}, q.name), el("small", {}, `${{ alone: "from memory", tries: "after a try", hint: "with a hint", shown: "was gone" }[r.how]}, again ${when(r.card.due)}`)))) : null,
          rows.some(([, r]) => r.how === "shown") ? el("p", { class: "quiet" }, "Something was gone? That is normal, and trying to find it is what brings it back. These come again in two days.") : null,
          el("div", { class: "acts" }, button("All projects", () => player.onBack(), { kind: "main big" }), left ? button(`${left} more ${left === 1 ? "is" : "are"} waiting`, () => NL.open("learn", { practice: 1, round: Date.now() }), { kind: "big" }) : null));
      },
    }; return L;
  };

  // -- the task of a project, without steps ---------------------------------------------------------------------------------
  NL.buildLesson = id => {
    const B = NL.buildOf(id), of = NL.lessons.find(q => q.id === id); if (!B || !of) return null;
    return { loose: true, keep: true, id: `build-${id}`, build: id, title: B.title, back: "Projects", onSolve(_, how) { const m = memory(); if (how === "alone" || how === "hint") remember({ built: { ...m.built, [id]: (m.built || {})[id] || Date.now() } }); },
      steps: [{ say: B.title, text: B.text, ask: "Make all of these true at the same time.", goals: B.goals, hints: B.hints, write: { text: B.start, answer: B.answer, lang: B.lang, test: B.test }, see: { ...B.see, hide: /^\d+ (yes|no)(, .*)?$\n?/gm }, then: B.then, from: { of: id, step: 0 } }] };
  };

  // -- what an assistant may know -----------------------------------------------------------------------------------------------
  // A short sheet about this person's projects and the open step. `lab learning` shows it, and a tutor over `lab mcp` reads it. It stays on this computer.
  const plainly = t => [t || []].flat().join(" ").replace(/\[\[([^\]|]+)(\|[^\]]+)?\]\]/g, "$1");
  const solutionOf = s => s.write ? s.write.answer : s.number ? `${NL.num(s.number.is, 4)}${s.number.unit ? ` ${s.number.unit}` : ""}` : s.guess ? s.guess.find(g => g[2])[0] : s.show && typeof s.show === "object" ? `Set ${Object.entries(s.show).map(([k, v]) => `${k} to ${v}`).join(", ")}` : null;
  const openStep = P => {
    const s = P.step, L = P.L; if (L.quiz) return { review: true, about: "The person answers questions from memory. Do not help before they have answered.", ...(P.open ? {} : { task: plainly(s.ask), answer: solutionOf(s) }) };
    return { project: L.title, step: P.at + 1, of: L.steps.length, heading: s.say || (s.word ? NL.WORDS[s.word][0] : ""), text: plainly(P.waits ? s.expect.text || "" : s.text), formula: s.formula || null, task: plainly(P.waits ? s.expect.ask : s.ask) || null, goals: s.goals ? s.goals.map(g => g[0]) : null, "solved": !P.open, "wrong tries": P.misses,
      hints: [s.hints || s.hint || []].flat().map(plainly), "hints already read": P.hinted, "what they wrote": P.editor ? P.editor.text.slice(0, 4000) : null, solution: P.waits ? s.expect.options[s.expect.right] : solutionOf(s), "why it is so": plainly(s.then) };
  };
  NL.learning.sheet = P => {
    const m = memory(), held = cardsOf(m), one = L => ({ number: L.number, title: L.title, solved: ownOf(L).length, tasks: asks(L).length, finished: !!m.ended[L.id], built: !!m.built[L.id], learned: held.filter(x => x.q.of === L.id && x.card.n >= KEPT).length, ideas: NL.practiceFor(L).length });
    return { at: Date.now(), here: P ? openStep(P) : null, projects: NL.lessons.map(one), ideas: held.map(({ q, card }) => ({ name: q.name, project: NL.lessons.find(L => L.id === q.of).number, n: card.n, due: card.due, last: card.last || "" })) };
  };
  NL.learning.note = NL.later(P => NL.keep({ learning: NL.learning.sheet(P && !P.gone_ ? P : null) }), 500);

  // -- their place on the page of the projects --------------------------------------------------------------------------------
  NL.practiceCard = start => {
    const m = memory(), all = cardsOf(m), due = waiting(m, Date.now()), n = Math.min(due.length, MOST), next = all.map(x => x.card.due).sort((a, b) => a - b)[0], kept = all.filter(x => x.card.n >= KEPT).length;
    const words = !all.length ? ["Questions come back here", "A week after you finish a project, NeuroLab asks about it again, with other numbers. What you can still do then is what you have learned."]
      : due.length ? [due.length === 1 ? "1 question is back" : `${due.length} questions are back`, `From projects you finished. ${n === 1 ? "It takes about a minute." : `${n} of them take about ${Math.max(5, Math.round(n * 1.2))} minutes.`} Answer from memory: the effort is what makes it stay.`]
        : [`The next questions come ${when(next)}`, "Waiting is part of it. Answering again too soon feels good and helps little."];
    return el("section", { class: `practice${due.length ? " due" : ""}` }, el("div", {}, el("h2", {}, words[0]), el("p", {}, words[1]), kept ? el("p", { class: "quiet" }, `${kept} of ${NL.ideas.length} ideas learned: you still knew them after weeks.`) : null), all.length ? button(due.length ? "Answer them" : "Ask me now anyway", start, { kind: due.length ? "main big" : "" }) : null);
  };
  NL.buildList = begin => { const m = memory(); return el("section", { class: "builds" }, el("h2", {}, "From an empty page"), el("p", {}, "One task for every project, without steps. You write it, and NeuroLab tests whether it works. If you can already do it, you can leave out that project."), el("ol", {}, NL.builds.map(B => { const L = NL.lessons.find(q => q.id === B.of), done = (m.built || {})[B.of]; return L ? el("li", {}, el("button", { type: "button", class: "buildcard", onclick: () => begin(B.of) }, el("small", {}, `${L.number}. ${B.lang === "python" ? "Python" : "Neuro"}`), el("b", {}, B.title), done ? icon("check") : icon("go"))) : null; }))); };
})(globalThis.NL || (globalThis.NL = {}));
