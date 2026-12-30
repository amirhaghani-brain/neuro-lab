"""Read an XPPAUT file (.ode): one neuron, whatever equations it has."""

from __future__ import annotations

import ast
import re
from typing import Dict, List, Optional, Tuple

from .incoming import Arrived, Sketch, finished, names_in, number, rename, safe_name, written

NAME = r"[A-Za-z_]\w*"
CURRENTS = ("iapp", "i_app", "iext", "i_ext", "istim", "iinj", "i_inj", "idc", "ib", "i0", "i_0", "i", "curr", "current", "input")
FUNCTIONS = {"exp", "log10", "sqrt", "abs", "sin", "cos", "tan", "sinh", "cosh", "tanh", "min", "max"}
NOT_HERE = {"delay": "a delay", "shift": "a lattice of variables", "sum": "a sum over many variables", "int": "an integral", "conv": "a convolution", "ran": "random numbers",
            "normal": "random numbers", "poisson": "random numbers", "del_shft": "a delay", "hom_bcs": "boundary conditions", "besseli": "a Bessel function", "besselj": "a Bessel function",
            "bessely": "a Bessel function", "lgamma": "the gamma function"}


def _refuse(line: int, what: str) -> ValueError:
    return ValueError(f"Line {line} has {what}, which NeuroLab cannot take over.")


def _python(text: str, line: int) -> str:
    """An XPPAUT expression in Python's spelling."""
    t = text.lower().strip().replace("^", "**").replace("\t", " ")
    if "[" in t or "]" in t:
        raise _refuse(line, "an array of equations")
    t = re.sub(r"(?<![=<>!])=(?!=)", "==", t).replace("&", " and ").replace("|", " or ")
    t = re.sub(r"(?<![\w.])0+(?=\d)", "", t)                                    # 007 is a number in XPPAUT
    while True:                                                                # if(a)then(b)else(c), also one inside another
        m = re.search(r"\bif\s*\(", t)
        if not m:
            break
        test, at = _bracket(t, m.end() - 1, line)
        parts = [test]
        for word in ("then", "else"):
            k = re.match(rf"\s*{word}\s*\(", t[at:])
            if not k:
                raise ValueError(f"Line {line}: an 'if' needs then(...) and else(...).")
            inner, at = _bracket(t, at + k.end() - 1, line)
            parts.append(inner)
        t = f"{t[:m.start()]}where({', '.join(parts)}){t[at:]}"
    try:
        tree = ast.parse(t.strip(), mode="eval")
    except (SyntaxError, RecursionError, MemoryError, ValueError):
        raise ValueError(f"Line {line}: I cannot read the expression '{text.strip()[:60]}'.") from None
    return ast.unparse(tree)


def _bracket(t: str, at: int, line: int) -> Tuple[str, int]:
    deep = 0
    for k in range(at, len(t)):
        deep += (t[k] == "(") - (t[k] == ")")
        if deep == 0:
            return t[at + 1:k], k + 1
    raise ValueError(f"Line {line}: a bracket is not closed.")


class _Calls(ast.NodeTransformer):
    """Built-in functions in Neuro's names; functions of the file become quantities of their own."""

    def __init__(self, reader: "_Ode", line: int):
        self.reader, self.line = reader, line

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ValueError(f"Line {self.line}: I cannot read a call in this expression.")
        name, args = node.func.id, node.args

        def made(text: str, *parts: ast.expr) -> ast.expr:
            tree = ast.parse(text, mode="eval").body
            swap = {f"_{k}": p for k, p in enumerate(parts)}

            class Put(ast.NodeTransformer):
                def visit_Name(self, n: ast.Name) -> ast.AST:
                    return swap.get(n.id, n)

            return Put().visit(tree)  # type: ignore[no-any-return]

        if name in self.reader.functions and name != "exprel":
            return self.reader.quantity(name, args, self.line)
        if name == "exprel":                                                    # written by NeuroLab, which has it itself
            return node
        if name == "ln" or name == "log":
            return made("log(_0)", *args)
        if name == "heav":
            return made("where(_0 >= 0, 1, 0)", *args)
        if name == "sign":
            return made("where(_0 > 0, 1, where(_0 < 0, -1, 0))", *args)
        if name == "mod":
            return made("_0 % _1", *args)
        if name == "flr":
            return made("_0 - _0 % 1", *args)
        if name == "where" or name in FUNCTIONS:
            return node
        raise _refuse(self.line, NOT_HERE.get(name, f"the function {name}()"))


class _Ode:
    def __init__(self, text: str):
        self.rates: Dict[str, Tuple[str, int]] = {}
        self.fixed: Dict[str, Tuple[str, int]] = {}
        self.functions: Dict[str, Tuple[List[str], str, int]] = {}
        self.params: Dict[str, float] = {}
        self.start: Dict[str, float] = {}
        self.events: List[Tuple[str, str, List[Tuple[str, str]], int]] = []
        self.options: Dict[str, str] = {}
        self.about: List[str] = []
        self.notes: List[str] = []
        self.made: Dict[str, str] = {}                                          # quantities that came from functions
        self.known: Dict[Tuple[str, str], str] = {}
        self.read(text)

    # -- the file -------------------------------------------------------------------------------------

    def read(self, text: str) -> None:
        rows, held, first = [], "", 0
        for n, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
            first = first if held else n
            if raw.rstrip().endswith("\\"):
                held += raw.rstrip()[:-1] + " "
                continue
            rows.append((held + raw, first))
            held = ""
        begun = False
        for raw, n in rows:
            line = raw.strip()
            if not line or line[0] in '"':
                continue
            if line[0] == "#":
                if not begun and line[1:].strip():
                    self.about.append(line[1:].strip())
                continue
            begun = True
            if re.fullmatch(r"d(one)?", line, re.I):
                break
            self.statement(line, n)

    def values(self, text: str, n: int) -> List[Tuple[str, float]]:
        out = []
        for name, value in re.findall(rf"({NAME})\s*=\s*([^\s,]+)", text):
            try:
                out.append((name.lower(), float(value)))
            except ValueError:
                tree = ast.parse(_python(value, n), mode="eval")
                if any(isinstance(k, (ast.Name, ast.Call)) for k in ast.walk(tree)):
                    raise ValueError(f"Line {n}: {name} should be a number, not '{value}'.") from None
                out.append((name.lower(), float(eval(compile(tree, "number", "eval"), {"__builtins__": {}}))))  # noqa: S307 - numbers and signs only, checked above
        return out

    def statement(self, line: str, n: int) -> None:
        low = line.lower()
        if line[0] == "@" or re.match(r"o(ption)?s?\s+\S", low) and "=" not in low.split()[0] and low.startswith("option"):
            for name, value in re.findall(rf"({NAME})\s*=\s*([^\s,]+)", line):
                self.options[name.lower()] = value.lower()
            if self.options.get("meth", self.options.get("method", "")).startswith("disc"):
                raise _refuse(n, "a map in steps instead of an equation in time")
            return
        m = re.match(r"(p|par|param|params|parameter|parameters|n|num|number|numbers)\s+(?=[A-Za-z_]\w*\s*(=|,|$))(.*)", line, re.I)
        if m:
            for name in re.findall(rf"(?:^|[\s,])({NAME})(?=\s*(?:,|$))", m.group(3)):
                self.params.setdefault(name.lower(), 0.0)
            self.params.update(self.values(m.group(3), n))
            return
        m = re.match(r"(i|init|initial)\s+(?=[A-Za-z_]\w*\s*=)(.*)", line, re.I)
        if m:
            self.start.update(self.values(m.group(2), n))
            return
        if re.match(r"(aux|a)\s+\S+\s*=", low):
            self.notes.append("Extra columns for plotting (aux) are left out.")
            return
        if re.match(r"(b|bdry|bndry)\s+", low):
            self.notes.append("Boundary conditions are left out: NeuroLab runs forward from where the variables start.")
            return
        if re.match(r"(set|only|command|xplot|yplot|options?)\b", low):
            return
        m = re.match(r"(g|global)\s+([-+]?\d)\s+(.*?)\s*\{(.*)\}\s*$", line, re.I)
        if m:
            steps = []
            for part in m.group(4).split(";"):
                if part.strip():
                    name, _, value = part.partition("=")
                    steps.append((name.strip().lower(), _python(value, n)))
            self.events.append((m.group(2).lstrip("+"), _python(m.group(3), n), steps, n))
            return
        word = re.match(r"[a-z_]+", low)
        for key, what in (("wiener", "random input (wiener)"), ("markov", "a random switch (markov)"), ("table", "a table from another file"), ("volt", "an integral equation"),
                          ("solve", "an equation that has to be solved at every step"), ("special", "a special kernel"), ("export", "code of its own"), ("bandpass", "a filter")):
            if word and re.match(rf"{key}\w*\s+\S", low):
                raise _refuse(n, what)
        if re.match(r"w\s+[a-z]", low):
            raise _refuse(n, "random input (wiener)")
        if re.match(r"0\s*=", low):
            raise _refuse(n, "an equation that has to be solved at every step")
        if "[" in line.split("=")[0]:
            raise _refuse(n, "an array of equations")
        m = re.match(rf"({NAME})\s*'\s*=\s*(.+)", line) or re.match(rf"d({NAME})\s*/\s*dt\s*=\s*(.+)", line, re.I)
        if m:
            self.rates[m.group(1).lower()] = (_python(m.group(2), n), n)
            return
        m = re.match(rf"({NAME})\s*\(\s*0\s*\)\s*=\s*(.+)", line)
        if m:
            self.start.update(self.values(f"{m.group(1)}={m.group(2).replace(' ', '')}", n))
            return
        if re.match(rf"{NAME}\s*\(\s*t\s*(\+\s*1)?\s*\)\s*=", low) and not re.match(rf"({NAME})\s*\(\s*t\s*\)", low):
            raise _refuse(n, "a map in steps instead of an equation in time")
        m = re.match(rf"({NAME})\s*\(([^)]*)\)\s*=\s*(.+)", line)
        if m:
            given = [a.strip().lower() for a in m.group(2).split(",")]
            if not all(re.fullmatch(NAME, a) for a in given):
                raise ValueError(f"Line {n}: I cannot read what {m.group(1)}() takes.")
            self.functions[m.group(1).lower()] = (given, _python(m.group(3), n), n)
            return
        m = re.match(rf"!?\s*({NAME})\s*=\s*(.+)", line)
        if m:
            self.fixed[m.group(1).lower()] = (_python(m.group(2), n), n)
            return
        raise ValueError(f"Line {n}: I cannot read '{line[:60]}'.")

    # -- expressions ------------------------------------------------------------------------------------

    def quantity(self, name: str, args: List[ast.expr], line: int) -> ast.expr:
        """What a function of the file is for these arguments, under a name of its own."""
        given, body, where = self.functions[name]
        if len(args) != len(given):
            raise ValueError(f"Line {line}: {name}() takes {len(given)} values, not {len(args)}.")
        mark = (name, ", ".join(ast.unparse(a) for a in args))
        if mark not in self.known:
            if len(self.known) > 400:
                raise _refuse(line, "functions that call each other too often")
            own, k = name, 1
            while own in self.made or own in self.rates or own in self.params or own in self.fixed or k > 1 and own in self.functions:
                k += 1
                own = f"{name}_{k}"
            self.known[mark], self.made[own] = own, "0"
            swap = dict(zip(given, args))

            class Put(ast.NodeTransformer):
                def visit_Name(self, n: ast.Name) -> ast.AST:
                    return swap.get(n.id, n)

            self.made[own] = self.plain(ast.unparse(Put().visit(ast.parse(body, mode="eval"))), where)
        return ast.Name(self.known[mark], ast.Load())

    def plain(self, text: str, line: int) -> str:
        return ast.unparse(ast.fix_missing_locations(_Calls(self, line).visit(ast.parse(text, mode="eval"))))


def _level(test: str) -> Optional[str]:
    """``v - 30`` crosses zero where v crosses 30."""
    tree = ast.parse(test, mode="eval").body
    if isinstance(tree, ast.BinOp) and isinstance(tree.left, ast.Name) and tree.left.id == "v" and isinstance(tree.op, (ast.Sub, ast.Add)):
        return ast.unparse(tree.right if isinstance(tree.op, ast.Sub) else ast.UnaryOp(ast.USub(), tree.right))
    if isinstance(tree, ast.Name) and tree.id == "v":
        return "0"
    return None


def read_ode(text: str, name: str) -> Arrived:
    """The file as a program in Neuro."""
    ode = _Ode(text)
    if not ode.rates:
        raise ValueError("There is no differential equation in this file, such as v' = ...")
    rates = {k: ode.plain(f, n) for k, (f, n) in ode.rates.items()}
    fixed = {k: ode.plain(f, n) for k, (f, n) in ode.fixed.items() if k not in ("done",)}
    params = {k: x for k, x in ode.params.items() if k not in rates}
    events = [(sign, ode.plain(test, n), [(k, ode.plain(f, n)) for k, f in steps], n) for sign, test, steps, n in ode.events]
    helpers = {**fixed, **ode.made}
    notes, start = list(ode.notes), {k: ode.start.get(k, 0.0) for k in rates}
    voltage = next((k for k in rates if k in ("v", "vm", "vs", "v_m", "volt", "voltage", "u1", "v1")), next((k for k in rates if k.startswith("v")), next(iter(rates))))
    pushes, pause = [], ""
    if voltage != "v":
        notes.append(f"{voltage} is called v here: v is what other neurons see.")

    # A pause after a spike, as NeuroLab itself writes it for XPPAUT
    held = re.fullmatch(r"where\(t < hold, 0, (.+)\)", rates[voltage])
    if held and rates.get("hold") == "0" and len(events) == 1:
        step = next((f for k, f in events[0][2] if k == "hold"), "")
        if step.startswith("t + "):
            pause = step[4:]
            rates[voltage] = held.group(1)
            events = [(events[0][0], events[0][1], [(k, f) for k, f in events[0][2] if k != "hold"], events[0][3])]
            del rates["hold"], start["hold"]
    # The current
    if "Written by NeuroLab" in text and "itot" in helpers:
        marks = [k[3:] for k in params if re.fullmatch(r"amp\d*", k)]
        if "steady" in params:
            pushes.append(number(params.pop("steady")))
        for m in marks:
            shape = helpers.pop(f"drive{m}", "")
            wave = re.search(r"cos\(2 \* pi \* ([\d.e+-]+) \*", shape)
            line = f"{number(params.pop('amp' + m))} from {number(params.pop('ton' + m))} to {number(params.pop('toff' + m))} ms"
            pulse = re.search(r"where\(([\d.e+-]+) - \(t - ton\d*\) % ([\d.e+-]+) >= 0", shape)
            pushes.append(line + (f" as a wave at {number(float(wave.group(1)))} Hz" if wave else f" every {number(float(pulse.group(2)))} ms for {number(float(pulse.group(1)))} ms" if pulse
                                  else " as a ramp" if "/ (toff" in shape else ""))
        del helpers["itot"]
        current: Optional[str] = "itot"
    else:
        used = names_in(rates[voltage])
        for _ in range(12):
            used |= {q for k in used & set(helpers) for q in names_in(helpers[k])}
        current = next((c for c in CURRENTS if c in params and c in used), None)
        if current:
            pushes.append(number(params.pop(current)))
            notes.append(f"{current} is the current I now, pushed into the neuron from outside.")
        else:
            rates[voltage] = f"{rates[voltage]} + I"
            notes.append("The file has no current from outside, so I was added to v', in units of v per ms. It is 0 until you push.")
    everything = " ".join([*rates.values(), *helpers.values(), *[f for _, _, steps, _ in events for _, f in steps]])
    if re.search(r"\bt\b", everything):
        rates["clock"], start["clock"] = "1", 0.0
        notes.append("The equations look at the time itself, so there is a variable clock that counts the ms.")

    # Names that Neuro accepts
    names = {voltage: "v", "t": "clock", "pi": "pi"}
    if current:
        names[current] = "I"
    for old in [*rates, *helpers, *params]:
        if old not in names:
            names[old] = "clock" if old == "clock" else safe_name(old, names.values())
    say = lambda f: rename(f, names)  # noqa: E731
    about = [line for line in ode.about if not line.startswith(("Written by NeuroLab", "Open it with: xppaut", "XPPAUT needs short names"))][:8]
    s = Sketch(safe_name(re.sub(r"\W", "_", name.lower())[:30] or "neuron", ()))
    s.rates = {names[k]: say(f) for k, f in sorted(rates.items(), key=lambda kv: kv[0] != voltage)}
    wanted = set().union(*[names_in(f) for f in [*s.rates.values(), *[say(f) for _, test, steps, _ in events for f in [test, *[x for _, x in steps]]], say(pause or "0")]])
    ready = {names[k]: say(f) for k, f in helpers.items()}
    for _ in range(len(ready) + 1):
        more = {q for k in wanted & set(ready) for q in names_in(ready[k])}
        if more <= wanted:
            break
        wanted |= more
    s.helpers = {k: f for k, f in ready.items() if k in wanted}
    s.params = {names[k]: x for k, x in params.items() if names[k] in wanted}
    s.start = {names[k]: x for k, x in start.items()}
    known = set(s.rates) | set(s.helpers) | set(s.params) | {"I", "pi"}
    functions = FUNCTIONS | {"log", "where", "exprel"}
    missing = sorted({q for f in [*s.rates.values(), *s.helpers.values()] for q in names_in(f)} - known - functions)
    if missing:
        raise ValueError(f"The file uses {', '.join(missing[:4])} without saying what it is.")
    asked = next((e for e in events if "v" in names_in(say(e[1]))), None)
    if asked and _level(say(asked[1])) is not None and asked[0] != "-1":
        s.level, s.pause = _level(say(asked[1])) or "0", say(pause) if pause else ""
        # XPPAUT changes the variables one after the other, and so does Neuro.
        s.then = [(names[k], say(f)) for k, f in asked[2] if k in names and k in rates]
        if len(events) > 1:
            notes.append("Only the event that belongs to the voltage was taken over.")
    elif events:
        raise _refuse(events[0][3], "an event that is not about the voltage reaching a level from below")

    counted = re.search(r"^# NeuroLab counts a spike when v rises through ([-+\d.e]+)$", text, re.M)
    if not s.level and counted:
        s.level = counted.group(1)
    try:
        total = min(max(float(ode.options.get("total", "20")), 1.0), 60_000.0)
        step = min(max(abs(float(ode.options.get("dt", "0.05"))), 0.001), 0.05)
    except ValueError:
        total, step = 20.0, 0.05

    rest = lambda dt: ["cell A", *[f"push A with {p}" for p in pushes if p != "0"], f"run {number(total)} ms", f"step {number(dt)} ms"]  # noqa: E731
    text = written([s], about, f"From the XPPAUT file {re.sub(r'[^A-Za-z0-9._ -]', '', name)}.ode", rest, step, notes)
    return finished(name, "XPPAUT", text, notes)
