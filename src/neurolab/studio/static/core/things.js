// Things that travel. A recording, a result, a model, a program or a project can be handed to another space, and each
// space says what it does with it. By dragging, or from a menu: both do the same.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, icon = NL.icon, ORDER = Object.keys(NL.SPACES);
  // A THING is { kind, title, ...where it is }:
  //   recording { path }   result { id, command, sort }   model { id }   program { path } or { text, name }
  //   canvas { path }   project { id }   tool { id }
  // A space takes it with NL.SPACES[space].takes[kind] = { say: "Ask it a question", go: thing => …, when: thing => true }.
  const taker = (id, thing) => { const T = (NL.SPACES[id].takes || {})[thing.kind]; return T && (!T.when || T.when(thing)) ? T : null; };
  NL.canTake = (id, thing) => !!taker(id, thing);
  // Hands THING to a space, which comes beside the one you are in.
  NL.hand = async (thing, id, { at = null } = {}) => { const T = taker(id, thing); if (!T) return; if (at) spark(at, id); NL.go(id, { beside: true }); try { await T.go(thing); } catch (e) { NL.trouble(e); } NL.tell("handed", { thing, to: id }); };
  // The rows of a menu that hand THING on.
  NL.handRows = (thing, from = NL.space()) => ORDER.filter(id => id !== from).map(id => [id, taker(id, thing)]).filter(([, T]) => T).map(([id, T]) => ({ name: t(T.say), note: t("in {0}", t(NL.SPACES[id].name)), icon: "send", go: () => NL.hand(thing, id) }));

  // A short light from where you let go to the space that takes it.
  const spark = (from, id) => { if (NL.calm.matches) return; const goal = document.querySelector(`#top [data-space="${id}"]`); if (!goal) return; const r = goal.getBoundingClientRect(), dot = el("i", { class: "spark", css: { left: `${from.x}px`, top: `${from.y}px` } }); document.body.append(dot); const a = dot.animate([{ transform: "translate(-50%,-50%) scale(1)", opacity: 1 }, { transform: `translate(calc(${r.left + r.width / 2 - from.x}px - 50%), calc(${r.top + r.height / 2 - from.y}px - 50%)) scale(.5)`, opacity: .9 }], { duration: 420, easing: "cubic-bezier(.3,0,.2,1)" }); a.onfinish = () => { dot.remove(); goal.animate([{ boxShadow: "0 0 0 0 var(--a)" }, { boxShadow: "0 0 0 7px transparent" }], { duration: 380 }); }; };

  // Makes NODE something you can drag to another space. MAKE gives the thing. A plain click stays a click.
  NL.carry = (node, make) => {
    let from = null, ghost = null, docks = null, thing = null, goal = null;
    const end = () => { if (ghost) ghost.remove(); if (docks) docks.remove(); ghost = docks = goal = from = null; document.body.classList.remove("carrying"); };
    node.classList.add("carried"); node.addEventListener("dragstart", e => e.preventDefault());
    node.addEventListener("pointerdown", e => { if (e.button || e.pointerType === "touch" || innerWidth <= 760) return; from = [e.clientX, e.clientY]; });
    node.addEventListener("pointermove", e => {
      if (!from) return;
      if (!ghost) {
        if (Math.hypot(e.clientX - from[0], e.clientY - from[1]) < 8) return; thing = make(); const mine = (node.closest(".page,.room") || { dataset: {} }).dataset.space || NL.space(), goals = ORDER.filter(id => id !== mine && taker(id, thing)); if (!goals.length) { from = null; return; }
        node.setPointerCapture(e.pointerId); document.body.classList.add("carrying"); ghost = el("div", { class: "ghost" }, thing.title); docks = el("div", { class: "docks" }); const desk = document.getElementById("desk").getBoundingClientRect(), seen = NL.inSight(), away = goals.filter(id => !seen.includes(id));
        // A space in sight is a place to let go. Those that are not wait at the right edge.
        for (const id of goals) { const T = taker(id, thing), d = el("div", { class: "dock", "data-to": id }, icon("send"), el("b", {}, t(NL.SPACES[id].name)), el("span", {}, t(T.say))); if (seen.includes(id)) { const q = document.querySelector(`.room[data-space="${id}"]`).getBoundingClientRect(); Object.assign(d.style, { left: `${q.left}px`, top: `${q.top}px`, width: `${q.width}px`, height: `${q.height}px` }); } else { const h = desk.height / away.length, w = Math.min(300, desk.width * .3); Object.assign(d.style, { left: `${desk.right - w}px`, top: `${desk.top + h * away.indexOf(id)}px`, width: `${w}px`, height: `${h}px` }); } docks.append(d); }
        document.body.append(docks, ghost);
      }
      ghost.style.left = `${e.clientX + 14}px`; ghost.style.top = `${e.clientY + 12}px`; goal = null; for (const d of docks.children) { const q = d.getBoundingClientRect(), on = e.clientX >= q.left && e.clientX <= q.right && e.clientY >= q.top && e.clientY <= q.bottom; d.classList.toggle("on", on); if (on) goal = d.dataset.to; }
    });
    node.addEventListener("pointerup", e => { const to = goal, moved = ghost; end(); if (moved) { const no = x => { x.stopPropagation(); x.preventDefault(); }; addEventListener("click", no, true); setTimeout(() => removeEventListener("click", no, true), 0); if (to) NL.hand(thing, to, { at: { x: e.clientX, y: e.clientY } }); } });
    node.addEventListener("pointercancel", end); addEventListener("keydown", e => { if (e.key === "Escape" && ghost) end(); }); return node;
  };
})(globalThis.NL || (globalThis.NL = {}));
