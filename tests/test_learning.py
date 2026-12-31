"""The projects of the Studio: what counts as solved, which questions come back when, and what a tutor is told."""

import io
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict

import pytest
from click.testing import CliRunner

import neurolab
from neurolab.assistant import tutor
from neurolab.assistant.mcp import Server
from neurolab.cli import main
from neurolab.core.workspace import _settings_file

STATIC = Path(neurolab.__file__).parent / "studio" / "static"

#: Loads the scripts of the window without a browser. Everything that would draw answers with nothing.
PAGE = """
  const fs = require('fs'), vm = require('vm'), STATIC = %s;
  const none = () => new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => 0 : k === Symbol.iterator ? function* () {} : none(), apply: () => none(), construct: () => none(), set: () => true });
  for (const k of ['document', 'matchMedia', 'addEventListener', 'ResizeObserver', 'IntersectionObserver', 'MutationObserver', 'getComputedStyle', 'requestAnimationFrame', 'location', 'history']) globalThis[k] = none();
  globalThis.window = globalThis;
  for (const [, f] of fs.readFileSync(STATIC + '/index.html', 'utf8').matchAll(/src="\\/static\\/([^"]+)"/g)) if (f !== 'core/start.js') vm.runInThisContext(fs.readFileSync(STATIC + '/' + f, 'utf8'), { filename: f });
  NL.desk = {}; NL.keep = c => Object.assign(NL.desk, c);
  const DAY = 864e5, S = NL.schedule, tasks = L => L.steps.map((s, i) => s.ask ? i : -1).filter(i => i >= 0), say = x => { console.log(JSON.stringify(x)); process.exit(0); };
  const did = (L, how, ago) => ({ done: { [L.id]: tasks(L) }, how: { [L.id]: Object.fromEntries(tasks(L).map(i => [i, how])) }, ended: { [L.id]: Date.now() - ago * DAY } });
"""


def page(script: str) -> Any:
    if not shutil.which("node"):
        pytest.skip("needs Node.js")
    run = subprocess.run(["node", "-e", PAGE % json.dumps(str(STATIC)) + script], capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout, run.stderr[-2000:]
    return json.loads(run.stdout.splitlines()[-1])


# -- the questions that come back ------------------------------------------------------------------------------------


def test_a_question_waits_longer_each_time_it_was_known_and_returns_soon_when_it_was_not() -> None:
    seen = page("""
      const days = c => Math.round(c.due / DAY); let c = { n: 0, seen: 0, right: 0 }; const gaps = []; for (let i = 0; i < 5; i++) { c = S.after(c, 'alone', 0); gaps.push(days(c)); }
      const two = S.after(S.after(null, 'alone', 0), 'alone', 0);
      say({ first: S.GAPS[0], gaps, kept: S.KEPT, two: two.n, gone: S.after(two, 'shown', 0), hint: S.after(two, 'hint', 0).n, tries: S.after(two, 'tries', 0).n, early: S.after(two, 'alone', 0, true).n, days: days(S.after(two, 'shown', 0)) });""")
    assert seen["first"] == 7 and seen["gaps"] == [21, 60, 150, 150, 150]
    assert seen["two"] == seen["kept"] == 2, "learned means known again three weeks after the first time"
    assert seen["gone"]["n"] == 0 and seen["days"] == 2
    assert seen["hint"] == seen["tries"] == seen["early"] == 2, "help and impatience do not count as knowing"


def test_only_what_was_done_is_asked_a_week_later_and_neighbours_differ() -> None:
    seen = page("""
      const [A, B] = NL.lessons, m = (a, b) => ({ done: { ...a.done, ...b.done }, how: { ...a.how, ...b.how }, ended: { ...a.ended, ...b.ended } }), ideas = L => NL.practiceFor(L).length;
      NL.desk.learn = did(A, 'alone', 6.9); const before = NL.practiceDue(); NL.desk.learn = did(A, 'alone', 7.1); const later = NL.practiceDue();
      NL.desk.learn = { ended: { [A.id]: Date.now() - 90 * DAY } }; const skipped = NL.practiceDue(); NL.desk.learn = did(A, 'shown', 2.1); const shown = NL.practiceDue();
      NL.desk.learn = m(did(A, 'alone', 9), did(B, 'alone', 9)); const round = NL.practice({ seed: 4 }).steps.filter(s => s.idea).map(s => s.idea.of);
      say({ before, later, all: ideas(A), skipped, shown, round, both: ideas(A) + ideas(B), most: S.MOST });""")
    assert seen["before"] == 0 and seen["later"] == seen["all"] == seen["shown"]
    assert seen["skipped"] == 0, "nobody can remember what they skipped"
    assert len(seen["round"]) == min(seen["most"], seen["both"])
    assert sum(a == b for a, b in zip(seen["round"], seen["round"][1:])) <= 1


def test_every_question_can_be_answered_whatever_its_numbers_are() -> None:
    seen = page(r"""
      const bad = []; let asks = 0; for (const q of NL.ideas) {
        const L = NL.lessons.find(l => l.id === q.of); if (!L || !L.steps[q.at]) bad.push(`${q.id} belongs to no step`); if (q.asks.length < 2) bad.push(`${q.id} is always asked alike`);
        q.asks.forEach((make, k) => { asks++; const texts = new Set(); for (let seed = 1; seed <= 40; seed++) {
          const s = make(NL.lots(seed * 7 + k)), at = `${q.id} ${k}`, all = JSON.stringify(s, (_, v) => typeof v === 'number' && !isFinite(v) ? 'NaN' : v); texts.add(all); if (/NaN|undefined|Infinity/.test(all)) bad.push(`${at} has a hole`); if (!s.ask || !s.then) bad.push(`${at} says too little`);
          if (s.number && !(s.number.within > 0 && Math.abs(+Number(s.number.is).toPrecision(3) - s.number.is) <= s.number.within)) bad.push(`${at} refuses its own answer`);
          if (s.guess && (s.guess.length < 3 || s.guess.filter(g => g[2]).length !== 1)) bad.push(`${at} needs one right answer`);
        } if (JSON.stringify(make(NL.lots(1))).includes('"number"') && texts.size < 3) bad.push(`${q.id} ${k} has always the same numbers`); }); }
      say({ bad: [...new Set(bad)], asks, ideas: NL.ideas.length, of: [...new Set(NL.ideas.map(q => q.of))].length, same: NL.ideas.length - new Set(NL.ideas.map(q => q.id)).size });""")
    assert not seen["bad"] and not seen["same"]
    assert seen["of"] == 11 and seen["asks"] >= 2 * seen["ideas"]


# -- what counts -----------------------------------------------------------------------------------------------------


def test_a_project_counts_what_you_solved_and_not_what_you_were_shown() -> None:
    seen = page("""
      const L = NL.lessons[0], all = tasks(L); const of = m => { NL.desk.learn = m; return NL.lessonShare(L); }, half = did(L, 'alone', 1); half.how[L.id][all[0]] = 'shown';
      const skipped = of({ ended: { [L.id]: 1 }, at: { [L.id]: L.steps.length - 1 } }), shown = of(did(L, 'shown', 1)), own = of(did(L, 'alone', 1)), one = of(half); say({ skipped, shown, own, one, tasks: all.length, open: NL.learning.openOf(L) });""")
    assert seen["skipped"] == seen["shown"] == 0 and seen["own"] == 1
    assert seen["one"] == pytest.approx(1 - 1 / seen["tasks"]) and len(seen["open"]) == 1


def test_every_project_has_a_task_from_an_empty_page() -> None:
    """What the answers do is tried in the window. Here: each has goals, hints and an answer that is not in the text."""
    seen = page("""say(NL.lessons.map(L => { const B = NL.buildLesson(L.id), s = B && B.steps[0]; return B && { goals: s.goals.length, hints: [s.hints].flat().length, start: s.write.text, answer: s.write.answer, lang: s.write.lang || 'neuro' }; }));""")
    assert len(seen) == 11 and all(seen)
    for b in seen:
        assert b["goals"] >= 2 and b["hints"] >= 2 and b["answer"].strip() not in b["start"]
        if b["lang"] == "python":
            compile(b["answer"], "answer", "exec")


def test_a_prediction_has_one_right_answer_and_hides_the_result_until_then() -> None:
    seen = page("""say(NL.lessons.flatMap(L => L.steps.map((s, i) => [L, s, i]).filter(([, s]) => s.expect).map(([L, s, i]) => ({ at: `${L.id} ${i}`, n: s.expect.options.length, right: s.expect.right, ask: !!s.expect.ask, own: !!s.ask }))));""")
    assert len(seen) >= 15
    assert all(e["n"] >= 2 and 0 <= e["right"] < e["n"] and e["ask"] and e["own"] for e in seen), seen
    assert len({e["right"] for e in seen}) > 1, "the right one must not always stand in the same place"


# -- the tutor -------------------------------------------------------------------------------------------------------


@pytest.fixture
def sheet(workspace: Path) -> Dict[str, Any]:
    """What the window writes down while somebody is stuck in the first project."""
    now = 1000 * time.time()
    found = {"at": now, "here": {"project": "Build a neuron from one equation", "step": 4, "hints": ["Look at the unit."], "wrong tries": 2, "solution": "31.7 ms"},
             "projects": [{"number": 1, "title": "Build a neuron from one equation", "solved": 3, "tasks": 10, "finished": False, "built": False, "learned": 0, "ideas": 3}],
             "ideas": [{"name": "The time constant", "project": 1, "n": 1, "due": now - 1, "last": "alone"}, {"name": "The threshold", "project": 1, "n": 0, "due": now + 5 * 864e5, "last": ""}]}
    file = _settings_file().with_name("studio.json")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"learning": found}), encoding="utf-8")
    return found


def test_the_tutor_gets_the_open_step_with_the_rules_in_front(sheet: Dict[str, Any]) -> None:
    told = tutor.lesson()
    assert list(told)[0].startswith("rules") and told["here"] == sheet["here"]
    assert told["waiting"] == 1 and [i["comes back in days"] for i in told["ideas"]] == [0, 5]
    assert "note" not in told


def test_an_old_sheet_says_so_and_a_broken_one_is_nothing(sheet: Dict[str, Any]) -> None:
    file = _settings_file().with_name("studio.json")
    file.write_text(json.dumps({"learning": {**sheet, "at": sheet["at"] - 3 * 864e5}}), encoding="utf-8")
    assert "3 days ago" in tutor.progress()["note"]
    for text in ("", "[]", '{"learning": 3}', '{"learning": {"projects": 1}}'):
        file.write_text(text, encoding="utf-8")
        assert tutor.progress()["projects"] == []


def test_an_assistant_can_ask_for_the_lesson_and_choose_the_prompt(sheet: Dict[str, Any], workspace: Path) -> None:
    server = Server(workspace)

    def ask(method: str, **params: Any) -> Dict[str, Any]:
        return json.loads(json.dumps(server.handle(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))))

    assert "prompts" in ask("initialize", protocolVersion="2025-06-18")["result"]["capabilities"]
    assert [p["name"] for p in ask("prompts/list")["result"]["prompts"]] == ["teach"]
    said = ask("prompts/get", name="teach", arguments={"about": "synapses"})["result"]["messages"][0]["content"]["text"]
    assert "synapses" in said and "`learning`" in said and tutor.RULES[0] in said
    assert "error" in ask("prompts/get", name="nothing")
    told = ask("tools/call", name="learning", arguments={})["result"]
    assert not told.get("isError") and "31.7 ms" in told["content"][0]["text"] and tutor.RULES[0] in told["content"][0]["text"]


def test_learning_shows_where_you_are(sheet: Dict[str, Any]) -> None:
    run = CliRunner().invoke(main, ["learning"])
    assert run.exit_code == 0 and "3 of 10" in run.output and "31.7" not in run.output, run.output
    run = CliRunner().invoke(main, ["learning", "--json"])
    assert run.exit_code == 0 and json.loads(run.output)["here"]["step"] == 4
