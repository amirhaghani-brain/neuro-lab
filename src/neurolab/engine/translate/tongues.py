"""The programs of :mod:`neurolab.engine.translate.plain`, spelled in other languages.

Such a program is a small part of Python: numbers, lists, loops, conditions and functions of
numbers. Each class below says how one language writes these things. Comments, blank lines and
names stay as they are, so the program reads the same everywhere.

A plug-in can add a language: subclass :class:`Tongue`, and put it into :data:`TONGUES`.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from typing import Dict, List, Optional, Sequence, Set, Tuple, Type

TERNARY, OR, AND, NOT, COMPARE, SUM, PRODUCT, SIGN, POWER, ATOM = range(1, 11)
LISTS = {"ints": "int", "floats": "float", "bools": "bool", "texts": "text"}


class Tongue:
    """One language. The base class walks through the program; a subclass spells."""

    key = ""
    name = ""
    ending = ""
    comment = "//"
    #: How to run it, with {file} and {stem} filled in, and what that needs.
    run: Sequence[str] = ()
    needs = ""
    one_based = False
    both, either, negate, unequal = "&&", "||", "!", "!="
    calls: Dict[str, str] = {}

    def __init__(self, source: str, title: str = "model") -> None:
        self.title = title
        self.tree = ast.parse(source)
        self.rows = source.splitlines()
        self.alone: Dict[int, str] = {}
        self.beside: Dict[int, str] = {}
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                place = self.alone if token.line[:token.start[1]].strip() == "" else self.beside
                place[token.start[0]] = token.string[1:].strip()
        self.out: List[str] = []
        self.deep = 0
        self.last = 0
        self.globals: Dict[str, str] = {}
        self.functions: Dict[str, ast.FunctionDef] = {}
        self.returns: Dict[str, List[str]] = {}
        self.used: Set[str] = set()                       # helpers that the text asked for
        self.scopes: List[Dict[str, str]] = []
        self.blocks: List[Tuple[List[ast.stmt], int]] = []
        for node in self.tree.body:
            if isinstance(node, ast.Assign):
                self.globals[self._name(node.targets[0])] = self.kind(node.value)
            elif isinstance(node, ast.FunctionDef):
                self.functions[node.name] = node
        for f in self.functions.values():
            found = next((n for n in ast.walk(f) if isinstance(n, ast.Return) and n.value is not None), None)
            self.returns[f.name] = [] if found is None else ["float"] * (len(found.value.elts) if isinstance(found.value, ast.Tuple) else 1)
        self.throws = self._that_throw()

    # -- what things are ---------------------------------------------------------------------

    @staticmethod
    def _name(node: ast.AST) -> str:
        assert isinstance(node, ast.Name)
        return node.id

    def _that_throw(self) -> Set[str]:
        """Functions that use random numbers, themselves or through others."""
        found = {f.name for f in self.functions.values() if any(isinstance(n, ast.Name) and n.id == "dice" for n in ast.walk(f))}
        while True:
            more = {f.name for f in self.functions.values() if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in found for n in ast.walk(f))}
            if more <= found:
                return found
            found |= more

    def lookup(self, name: str) -> Optional[str]:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return self.globals.get(name)

    def kind(self, node: ast.expr) -> str:
        """int, float, bool, text, a list of them, or file."""
        if isinstance(node, ast.Constant):
            return {bool: "bool", int: "int", float: "float", str: "text"}[type(node.value)]
        if isinstance(node, ast.Name):
            found = self.lookup(node.id)
            if found is None:
                raise ValueError(f"line {node.lineno}: {node.id} has no value here")
            return found
        if isinstance(node, ast.List):
            return self.kind(node.elts[0]) + "s"
        if isinstance(node, ast.Subscript):
            return LISTS[self.kind(node.value)]
        if isinstance(node, ast.BinOp):
            left, right = self.kind(node.left), self.kind(node.right)
            if left in LISTS:
                return left
            return "float" if isinstance(node.op, ast.Div) or "float" in (left, right) else "int"
        if isinstance(node, ast.UnaryOp):
            return "bool" if isinstance(node.op, ast.Not) else self.kind(node.operand)
        if isinstance(node, (ast.Compare, ast.BoolOp)):
            return "bool"
        if isinstance(node, ast.IfExp):
            return self.kind(node.body)
        if isinstance(node, ast.Call):
            name = self._name(node.func)
            return {"int": "int", "open": "file"}.get(name, "float")
        raise ValueError(f"cannot tell what {ast.dump(node)} is")

    # -- expressions ----------------------------------------------------------------------------

    def at(self, node: ast.expr, level: int) -> str:
        text, own = self.expr(node)
        return text if own >= level else f"({text})"

    def say(self, node: ast.expr) -> str:
        return self.expr(node)[0]

    def expr(self, node: ast.expr) -> Tuple[str, int]:
        if isinstance(node, ast.Constant):
            return self.constant(node.value), ATOM
        if isinstance(node, ast.Name):
            return self.variable(node.id), ATOM
        if isinstance(node, ast.Subscript):
            assert isinstance(node.slice, ast.expr)
            return self.element(self.at(node.value, ATOM), node.slice, self.kind(node.value)), ATOM
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return f"{self.negate}({self.say(node.operand)})", SIGN
            return f"-{self.at(node.operand, SIGN)}", SIGN
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Pow):
                return self.power(node.left, node.right)
            if isinstance(node.op, ast.Mod):
                return self.modulo(node.left, node.right)
            sign = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}[type(node.op)]
            level = SUM if sign in "+-" else PRODUCT
            return f"{self.at(node.left, level)} {sign} {self.at(node.right, level + 1)}", level
        if isinstance(node, ast.Compare):
            sign = {ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<=", ast.Eq: "==", ast.NotEq: self.unequal}[type(node.ops[0])]
            return f"{self.at(node.left, SUM)} {sign} {self.at(node.comparators[0], SUM)}", COMPARE
        if isinstance(node, ast.BoolOp):
            sign, level = (self.both, AND) if isinstance(node.op, ast.And) else (self.either, OR)
            return f" {sign} ".join(self.at(v, NOT) for v in node.values), level
        if isinstance(node, ast.IfExp):
            return self.choice(node)
        if isinstance(node, ast.Call):
            return self.call(self._name(node.func), node.args)
        raise ValueError(f"cannot write {ast.dump(node)}")

    def constant(self, value: object) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, float):
            return self.real(value)
        return self.quoted(value) if isinstance(value, str) else str(value)

    def real(self, value: float) -> str:
        text = repr(value)
        if "e" in text and "." not in text:
            text = text.replace("e", ".0e")
        return text

    def quoted(self, text: str) -> str:
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'

    def variable(self, name: str) -> str:
        return name

    def element(self, array: str, index: ast.expr, kind: str) -> str:
        return f"{array}[{self.place(index)}]"

    def place(self, index: ast.expr) -> str:
        """The number of an element. Some languages count from 1."""
        if not self.one_based:
            return self.say(index)
        if isinstance(index, ast.Constant):
            return str(index.value + 1)
        if isinstance(index, ast.BinOp) and isinstance(index.right, ast.Constant) and isinstance(index.right.value, int):
            if isinstance(index.op, ast.Add):
                return f"{self.at(index.left, SUM)} + {index.right.value + 1}"
            if isinstance(index.op, ast.Sub) and index.right.value == 1:
                return self.say(index.left)
        return f"{self.at(index, SUM)} + 1"

    def power(self, base: ast.expr, exponent: ast.expr) -> Tuple[str, int]:
        if isinstance(base, ast.Name) and isinstance(exponent, ast.Constant) and exponent.value in (2.0, 3.0, 4.0):
            return " * ".join([self.variable(base.id)] * int(exponent.value)), PRODUCT
        return f"{self.function('pow')}({self.say(base)}, {self.say(exponent)})", ATOM

    def modulo(self, a: ast.expr, b: ast.expr) -> Tuple[str, int]:
        return f"{self.at(a, PRODUCT)} % {self.at(b, SIGN)}", PRODUCT

    def choice(self, node: ast.IfExp) -> Tuple[str, int]:
        return f"{self.at(node.test, OR)} ? {self.at(node.body, OR)} : {self.at(node.orelse, OR)}", TERNARY

    def function(self, name: str) -> str:
        return self.calls.get(name, name)

    def call(self, name: str, args: Sequence[ast.expr]) -> Tuple[str, int]:
        if name == "float":
            return self.to_real(args[0])
        if name == "int":
            return self.to_whole(args[0])
        given = [self.say(a) for a in args]
        if name in self.throws:
            given = [*self.dice(), *given]
        return f"{self.function(name)}({', '.join(given)})", ATOM

    def dice(self) -> List[str]:
        return []

    def to_real(self, node: ast.expr) -> Tuple[str, int]:
        return self.expr(node)

    def to_whole(self, node: ast.expr) -> Tuple[str, int]:
        return f"int({self.say(node)})", ATOM

    # -- lines -------------------------------------------------------------------------------------

    def put(self, text: str = "") -> None:
        self.out.append("    " * self.deep + text if text else "")

    def catch_up(self, line: int) -> None:
        """Comments and blank lines that stand before this line."""
        for row in range(self.last + 1, line):
            if row in self.alone:
                self.put(f"{self.comment} {self.alone[row]}".rstrip())
            elif not self.rows[row - 1].strip() and self.out and self.out[-1] != "":
                self.out.append("")
        self.last = max(self.last, line)

    def note(self, node: ast.stmt, whole: bool = True) -> str:
        """The comment at the end of this line."""
        row = node.end_lineno if whole and node.end_lineno in self.beside else node.lineno
        found = self.beside.get(row or 0, "")
        return f"  {self.comment} {found}" if found and found not in ("int", "float") else ""

    def body(self, statements: Sequence[ast.stmt], names: Optional[Dict[str, str]] = None) -> None:
        self.deep += 1
        self.scopes.append(dict(names or {}))
        for n, statement in enumerate(statements):
            self.blocks.append((list(statements), n))
            self.catch_up(statement.lineno)
            self.statement(statement)
            self.last = max(self.last, statement.end_lineno or 0)
            self.blocks.pop()
        self.scopes.pop()
        self.deep -= 1

    def changes_later(self, name: str) -> bool:
        """Whether a variable that is made here gets another value later in its block."""
        statements, n = self.blocks[-1]
        return any(self._sets(s, name) for s in statements[n + 1:])

    @staticmethod
    def _sets(node: ast.AST, name: str) -> bool:
        for x in ast.walk(node):
            if isinstance(x, ast.Assign):
                for t in x.targets:
                    for e in t.elts if isinstance(t, ast.Tuple) else [t]:
                        while isinstance(e, ast.Subscript):
                            e = e.value
                        if isinstance(e, ast.Name) and e.id == name:
                            return True
            if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and isinstance(x.func.value, ast.Name) and x.func.value.id == name:
                return True
        return False

    def statement(self, node: ast.stmt) -> None:
        if isinstance(node, ast.Assign):
            self.assign(node)
        elif isinstance(node, ast.Expr):
            self.do(node)
        elif isinstance(node, ast.For):
            assert isinstance(node.iter, ast.Call)
            args = node.iter.args
            low, high = (args[0], args[1]) if len(args) == 2 else (ast.Constant(0), args[0])
            name = self._name(node.target)
            self.idle = not any(isinstance(n, ast.Name) and n.id == name for part in node.body for n in ast.walk(part))
            self.open(self.loop(name, low, high), node)
            self.body(node.body, {name: "int"})
            self.close()
        elif isinstance(node, ast.While):
            self.open(self.while_(node.test), node)
            self.body(node.body)
            self.close()
        elif isinstance(node, ast.If):
            self.branch(node, first=True)
        elif isinstance(node, ast.Return):
            assert node.value is not None
            self.give([self.say(v) for v in (node.value.elts if isinstance(node.value, ast.Tuple) else [node.value])], node)
        elif isinstance(node, (ast.Break, ast.Continue)):
            self.put(self.end("break" if isinstance(node, ast.Break) else "continue") + self.note(node))
        else:
            raise ValueError(f"cannot write {ast.dump(node)}")

    def end(self, text: str) -> str:
        return text + ";"

    def open(self, text: str, node: ast.stmt) -> None:
        self.put(f"{text} {{" + self.note(node, whole=False))

    def close(self) -> None:
        self.put("}")

    def loop(self, name: str, low: ast.expr, high: ast.expr) -> str:
        return f"for (int {name} = {self.say(low)}; {name} < {self.at(high, SUM)}; {name}++)"

    def while_(self, test: ast.expr) -> str:
        return f"while ({self.say(test)})"

    def if_(self, test: ast.expr) -> str:
        return f"if ({self.say(test)})"

    def else_(self, test: Optional[ast.expr]) -> str:
        return "} else {" if test is None else f"}} else {self.if_(test)} {{"

    def branch(self, node: ast.If, first: bool) -> None:
        if first:
            self.open(self.if_(node.test), node)
        self.body(node.body)
        rest = node.orelse
        if len(rest) == 1 and isinstance(rest[0], ast.If) and self.rows[rest[0].lineno - 1].lstrip().startswith("elif"):
            self.catch_up(rest[0].lineno)
            self.put(self.else_(rest[0].test) + self.note(rest[0], whole=False))
            self.branch(rest[0], first=False)
            return
        if rest:
            self.last = max(self.last, rest[0].lineno - 1)
            self.put(self.else_(None))
            self.body(rest)
        self.close()

    def assign(self, node: ast.Assign) -> None:
        target = node.targets[0]
        if isinstance(target, ast.Tuple):
            names = [self._name(e) for e in target.elts]
            new = self.lookup(names[0]) is None or not self.scopes_have(names[0])
            if new:
                self.scopes[-1].update({n: "float" for n in names})
            assert isinstance(node.value, ast.Call)
            self.put(self.unpack(names, node.value, new) + self.note(node))
            return
        if isinstance(target, ast.Name) and not self.scopes_have(target.id):
            if isinstance(node.value, ast.List) and not node.value.elts:
                kind = self.beside[node.lineno] + "s"
                self.scopes[-1][target.id] = kind
                self.put(self.grow(target.id, kind))
                return
            kind = self.kind(node.value)
            self.scopes[-1][target.id] = kind
            self.put(self.declare(target.id, kind, node.value) + self.note(node))
            return
        self.put(self.end(f"{self.say(target)} = {self.say(node.value)}") + self.note(node))

    def scopes_have(self, name: str) -> bool:
        return any(name in scope for scope in self.scopes)

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        raise NotImplementedError

    def grow(self, name: str, kind: str) -> str:
        """An empty list that gets longer."""
        raise NotImplementedError

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        raise NotImplementedError

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        raise NotImplementedError

    @staticmethod
    def repeated(value: ast.expr) -> Tuple[ast.expr, ast.expr]:
        """``[x] * n`` as x and n."""
        assert isinstance(value, ast.BinOp) and isinstance(value.left, ast.List)
        return value.left.elts[0], value.right

    # -- actions ----------------------------------------------------------------------------------

    def do(self, node: ast.Expr) -> None:
        call = node.value
        assert isinstance(call, ast.Call)
        if isinstance(call.func, ast.Attribute):
            owner, what = self._name(call.func.value), call.func.attr
            if what == "append":
                self.put(self.append(owner, self.say(call.args[0])) + self.note(node))
            elif what == "write":
                self.put(self.write_to(owner, *self.text(call.args[0])))
            else:
                self.put(self.shut(owner))
            return
        if self._name(call.func) == "exit":
            self.put(self.stop())
            return
        self.put(self.show(*self.text(call.args[0])))

    def text(self, node: ast.expr) -> Tuple[List[str], List[Tuple[str, str, str]]]:
        """An f-string as its fixed parts and what stands between them: (text, kind, digits)."""
        if isinstance(node, ast.Constant):
            return [str(node.value)], []
        assert isinstance(node, ast.JoinedStr)
        parts, values = [""], []
        for piece in node.values:
            if isinstance(piece, ast.Constant):
                parts[-1] += str(piece.value)
                continue
            assert isinstance(piece, ast.FormattedValue)
            spec = piece.format_spec.values[0].value if isinstance(piece.format_spec, ast.JoinedStr) else ""  # type: ignore[attr-defined]
            values.append((self.say(piece.value), self.kind(piece.value), re.sub(r"\D", "", str(spec))))
            parts.append("")
        return parts, values

    def percent(self, parts: Sequence[str], values: Sequence[Tuple[str, str, str]], quote: str = '"') -> Tuple[str, List[str]]:
        """The text as C's printf wants it."""
        text = ""
        for k, part in enumerate(parts):
            text += part.replace("\\", "\\\\").replace('"', '\\"' if quote == '"' else '"').replace("\n", "\\n").replace("%", "%%")
            if k < len(values):
                kind, digits = values[k][1], values[k][2]
                text += {"int": "%d", "text": "%s"}.get(kind) or f"%.{digits or 6}f"
        return f"{quote}{text}{quote}", [v[0] for v in values]

    def append(self, name: str, value: str) -> str:
        raise NotImplementedError

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        raise NotImplementedError

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        raise NotImplementedError

    def shut(self, name: str) -> str:
        raise NotImplementedError

    def stop(self) -> str:
        raise NotImplementedError

    # -- the file ----------------------------------------------------------------------------------

    def write(self) -> str:
        body: List[str] = []
        for node in self.tree.body:
            self.catch_up(node.lineno)
            if isinstance(node, ast.Assign):
                name = self._name(node.targets[0])
                self.fixed(name, self.globals[name], node)
            elif isinstance(node, ast.FunctionDef):
                self.define(node)
            self.last = max(self.last, node.end_lineno or 0)
        body = self.out
        cut = next((n for n, line in enumerate(body) if line == ""), 0)     # after the title
        return "\n".join(self.finish(body[:cut], body[cut:])).rstrip("\n") + "\n"

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        raise NotImplementedError

    def values(self, node: ast.List, width: int = 120, onward: str = "") -> str:
        """The numbers of a table, over several lines when there are many."""
        lines, row = [], ""
        for e in node.elts:
            text = self.say(e)
            if row and len(row) + len(text) > width:
                lines.append(row.rstrip())
                row = ""
            row += text + ", "
        lines.append(row.rstrip(", "))
        return f"{onward}\n    ".join(lines)

    def define(self, node: ast.FunctionDef) -> None:
        body = list(node.body)
        if isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            self.put(f"{self.comment} {body[0].value.value}")
            self.last = body[0].end_lineno or 0
            body = body[1:]
        self.header(node)
        self.scopes = []
        self.body(body, {a.arg: "float" for a in node.args.args})
        self.finish_function(node)

    def header(self, node: ast.FunctionDef) -> None:
        raise NotImplementedError

    def finish_function(self, node: ast.FunctionDef) -> None:
        self.put("}")

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        return [*title, *body]


class C(Tongue):
    key, name, ending = "c", "C", ".c"
    run = ("cc -O2 -o {stem} {file} -lm", "./{stem}")
    needs = "a C compiler, such as gcc or clang. It is valid C++ as well"
    calls = {"min": "fmin", "max": "fmax", "abs": "fabs"}
    types = {"int": "int", "float": "double", "bool": "bool", "text": "const char *"}

    def _typed(self, kind: str, name: str) -> str:
        return f"{self.types[kind]}{'' if self.types[kind].endswith('*') else ' '}{name}"

    def to_real(self, node: ast.expr) -> Tuple[str, int]:
        return f"(double){self.at(node, ATOM)}", SIGN

    def to_whole(self, node: ast.expr) -> Tuple[str, int]:
        return f"(int){self.at(node, ATOM)}", SIGN

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        if name == "dice":
            self.put(f"static double dice[6] = {{{', '.join(['12345.0'] * 6)}}};")
        elif isinstance(node.value, ast.List):
            self.put(f"static {'' if kind == 'texts' else 'const '}{self._typed(LISTS[kind], name)}[] = {{{self.values(node.value)}}};{self.note(node)}")
        else:
            self.put(f"static const {self._typed(kind, name)} = {self.say(node.value)};{self.note(node)}")

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        if kind == "file":
            assert isinstance(value, ast.Call)
            return f'FILE *{name} = fopen({self.say(value.args[0])}, "w");'
        if kind in LISTS:
            what, count = self.repeated(value)
            self.used.add(kind)
            return f"{self.types[LISTS[kind]]} *{name} = {kind}({self.say(count)}, {self.say(what)});"
        return f"{self._typed(kind, name)} = {self.say(value)};"

    def grow(self, name: str, kind: str) -> str:
        self.used.add("ADD")
        return f"{self.types[LISTS[kind]]} *{name} = NULL; int {name}_count = 0, {name}_room = 0;"

    def append(self, name: str, value: str) -> str:
        cast = self.types[LISTS[str(self.lookup(name))]]
        return f"ADD({cast}, {name}, {value});"

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        given = ", ".join([self.say(a) for a in value.args] + [f"&{n}" for n in names])
        head = f"double {', '.join(names)};\n{'    ' * self.deep}" if new else ""
        return f"{head}{self._name(value.func)}({given});"

    def header(self, node: ast.FunctionDef) -> None:
        outs = self.returns[node.name]
        args = [f"double {a.arg}" for a in node.args.args]
        if node.name == "main":
            self.put("int main(void) {")
            return
        self.several = len(outs) > 1
        if self.several:
            args += [f"double *out_{k + 1}" for k in range(len(outs))]
        self.put(f"static {'void' if self.several else 'double'} {node.name}({', '.join(args) or 'void'}) {{")

    def finish_function(self, node: ast.FunctionDef) -> None:
        if node.name == "main":
            self.put("    return 0;")
        self.put("}")

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        if len(values) == 1:
            self.put(f"return {values[0]};")
        else:
            for k, v in enumerate(values, 1):
                self.put(f"*out_{k} = {v};")

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text, given = self.percent([*parts[:-1], parts[-1] + "\n"], values)
        return f"printf({', '.join([text, *given])});"

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text, given = self.percent(parts, values)
        return f"fprintf({', '.join([name, text, *given])});"

    def shut(self, name: str) -> str:
        return f"fclose({name});"

    def stop(self) -> str:
        return "return 1;"

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        head = ["#include <math.h>", "#include <stdbool.h>", "#include <stdio.h>", "#include <stdlib.h>", ""]
        for kind in ("ints", "floats", "bools"):
            if kind in self.used:
                own = self.types[LISTS[kind]]
                head += [f"// {'whole numbers' if kind == 'ints' else 'numbers' if kind == 'floats' else 'yes or no'}: a list of COUNT times the same value",
                         f"static {own} *{kind}(int count, {own} value) {{", f"    {own} *list = ({own} *)malloc((size_t)(count > 0 ? count : 1) * sizeof({own}));",
                         "    if (list == NULL) exit(2);", "    for (int n = 0; n < count; n++) list[n] = value;", "    return list;", "}", ""]
        if "ADD" in self.used:
            head += ["// Put a value at the end of a list, which gets longer when it is full", "#define ADD(type, list, value) do { \\",
                     "        if (list##_count == list##_room) { \\", "            list##_room = list##_room > 0 ? 2 * list##_room : 1024; \\",
                     "            list = (type *)realloc(list, (size_t)list##_room * sizeof(type)); \\", "            if (list == NULL) exit(2); \\", "        } \\",
                     "        list[list##_count++] = (value); \\", "    } while (0)", ""]
        return [*title, "", *head, *body[1:]]


class Rust(Tongue):
    key, name, ending = "rust", "Rust", ".rs"
    run = ("rustc -O {file}", "./{stem}")
    needs = "Rust, from rustup.rs"
    calls = {**{n: f"f64::{n}" for n in ("exp", "sqrt", "sin", "cos", "tan", "sinh", "cosh", "tanh", "min", "max", "abs", "floor", "log10")}, "log": "f64::ln", "pow": "f64::powf"}
    types = {"int": "usize", "float": "f64", "bool": "bool", "text": "&str"}

    def dice(self) -> List[str]:
        return ["dice"] if self.inside != "main" else ["&mut dice"]

    def power(self, base: ast.expr, exponent: ast.expr) -> Tuple[str, int]:
        if isinstance(exponent, ast.Constant) and float(exponent.value).is_integer() and abs(exponent.value) < 64 and not isinstance(base, ast.Name):
            return f"f64::powi({self.say(base)}, {int(exponent.value)})", ATOM
        return super().power(base, exponent)

    def to_real(self, node: ast.expr) -> Tuple[str, int]:
        return f"({self.at(node, SIGN)} as f64)", ATOM

    def to_whole(self, node: ast.expr) -> Tuple[str, int]:
        return f"({self.at(node, SIGN)} as usize)", ATOM

    def choice(self, node: ast.IfExp) -> Tuple[str, int]:
        return f"(if {self.say(node.test)} {{ {self.say(node.body)} }} else {{ {self.say(node.orelse)} }})", ATOM

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        if name == "dice":
            return
        if isinstance(node.value, ast.List):
            self.put(f"static {name}: [{self.types[LISTS[kind]]}; {len(node.value.elts)}] = [{self.values(node.value)}];{self.note(node)}")
        else:
            self.put(f"const {name}: {self.types[kind]} = {self.say(node.value)};{self.note(node)}")

    def loop(self, name: str, low: ast.expr, high: ast.expr) -> str:
        return f"for {'_' if self.idle else name} in {self.at(low, SUM)}..{self.at(high, SUM)}"

    def while_(self, test: ast.expr) -> str:
        return f"while {self.say(test)}"

    def if_(self, test: ast.expr) -> str:
        return f"if {self.say(test)}"

    def _let(self, name: str) -> str:
        return ("mut " if self.changes_later(name) else "") + name

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        if kind == "file":
            assert isinstance(value, ast.Call)
            return f"let mut {name} = BufWriter::new(File::create({self.say(value.args[0])})?);"
        if kind in LISTS:
            what, count = self.repeated(value)
            return f"let {self._let(name)} = vec![{self.say(what)}{'_usize' if kind == 'ints' else ''}; {self.say(count)}];"
        return f"let {self._let(name)}: {self.types[kind]} = {self._bare(value)};"

    def _bare(self, value: ast.expr) -> str:
        """Without brackets around everything, which the compiler does not like."""
        text = self.say(value)
        if isinstance(value, (ast.IfExp,)) or isinstance(value, ast.Call) and self._name(value.func) in ("float", "int"):
            return text[1:-1]
        return text

    def grow(self, name: str, kind: str) -> str:
        return f"let mut {name}: Vec<{self.types[LISTS[kind]]}> = Vec::new();"

    def append(self, name: str, value: str) -> str:
        return f"{name}.push({value[1:-1] if value.endswith(' as usize)') else value});"

    def assign(self, node: ast.Assign) -> None:
        target = node.targets[0]
        if not isinstance(target, ast.Tuple) and not (isinstance(target, ast.Name) and not self.scopes_have(target.id)):
            self.put(f"{self.say(target)} = {self._bare(node.value)};{self.note(node)}")
            return
        super().assign(node)

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        return f"{'let ' if new else ''}({', '.join(self._let(n) if new else n for n in names)}) = {self.say(value)};"

    def header(self, node: ast.FunctionDef) -> None:
        self.inside = node.name
        if node.name == "main":
            self.put("fn main() -> std::io::Result<()> {")
            if "dice" in self.globals:
                self.put("    let mut dice = [12345.0_f64; 6];")
            return
        args = (["dice: &mut [f64; 6]"] if node.name in self.throws else []) + [f"{a.arg}: f64" for a in node.args.args]
        outs = ["f64"] * len(self.returns[node.name])
        self.put(f"fn {node.name}({', '.join(args)}) -> {outs[0] if len(outs) == 1 else '(' + ', '.join(outs) + ')'} {{")

    def finish_function(self, node: ast.FunctionDef) -> None:
        if node.name == "main":
            self.put("    Ok(())")
        self.put("}")

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        text = values[0] if len(values) == 1 else f"({', '.join(values)})"
        self.put(text if self.deep == 1 else f"return {text};")

    def _format(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text = ""
        for k, part in enumerate(parts):
            text += self.quoted(part)[1:-1].replace("{", "{{").replace("}", "}}")
            if k < len(values):
                text += f"{{:.{values[k][2]}}}" if values[k][1] == "float" else "{}"
        return ", ".join([f'"{text}"', *[v[0] for v in values]])

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        return f"println!({self._format(parts, values)});"

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        if parts[-1].endswith("\n"):
            return f"writeln!({name}, {self._format([*parts[:-1], parts[-1][:-1]], values)})?;" if len(parts) > 1 or parts[0] != "\n" else f"writeln!({name})?;"
        return f"write!({name}, {self._format(parts, values)})?;"

    def shut(self, name: str) -> str:
        return f"{name}.flush()?;"

    def stop(self) -> str:
        return "std::process::exit(1);"

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        return [*title, "", "#![allow(non_snake_case, non_upper_case_globals, clippy::all)]", "", "use std::fs::File;", "use std::io::{BufWriter, Write};", *body]


class CSharp(Tongue):
    key, name, ending = "csharp", "C#", ".cs"
    run = ("dotnet run {file}",)
    needs = "the .NET SDK, version 10 or newer. With an older one: dotnet new console -o {stem}, put this file in place of Program.cs, and dotnet run there"
    calls = {**{n: f"Math.{n.capitalize()}" for n in ("exp", "sqrt", "sin", "cos", "tan", "sinh", "cosh", "tanh", "min", "max", "abs", "floor", "log", "log10", "pow")}}
    types = {"int": "int", "float": "double", "bool": "bool", "text": "string"}

    def __init__(self, source: str, title: str = "model") -> None:
        super().__init__(source, title)
        self.deep = 1

    to_real, to_whole = C.to_real, C.to_whole

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        if name == "dice":
            self.put(f"static readonly double[] dice = {{ {', '.join(['12345.0'] * 6)} }};")
        elif isinstance(node.value, ast.List):
            text = self.values(node.value).replace("\n    ", "\n        ")
            self.put(f"static readonly {self.types[LISTS[kind]]}[] {name} = {{ {text} }};{self.note(node)}")
        else:
            self.put(f"const {self.types[kind]} {name} = {self.say(node.value)};{self.note(node)}")

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        if kind == "file":
            assert isinstance(value, ast.Call)
            return f"var {name} = new StreamWriter({self.say(value.args[0])});"
        if kind in LISTS:
            what, count = self.repeated(value)
            own = self.types[LISTS[kind]]
            if isinstance(what, ast.Constant) and not what.value:
                return f"var {name} = new {own}[{self.say(count)}];"
            self.used.add("Filled")
            return f"var {name} = Filled({self.say(count)}, {self.say(what)});"
        return f"{self.types[kind]} {name} = {self.say(value)};"

    def grow(self, name: str, kind: str) -> str:
        return f"var {name} = new List<{self.types[LISTS[kind]]}>();"

    def append(self, name: str, value: str) -> str:
        return f"{name}.Add({value});"

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        return f"{'var ' if new else ''}({', '.join(names)}) = {self.say(value)};"

    def header(self, node: ast.FunctionDef) -> None:
        if node.name == "main":
            self.put("static void Main()")
            self.put("{")
            self.put("    CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;  // a point in numbers, never a comma")
            return
        outs = ["double"] * len(self.returns[node.name])
        self.put(f"static {outs[0] if len(outs) == 1 else '(' + ', '.join(outs) + ')'} {node.name}({', '.join(f'double {a.arg}' for a in node.args.args)})")
        self.put("{")

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        self.put(f"return {values[0] if len(values) == 1 else '(' + ', '.join(values) + ')'};")

    def _format(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text = ""
        for k, part in enumerate(parts):
            text += self.quoted(part)[1:-1].replace("{", "{{").replace("}", "}}") if values else self.quoted(part)[1:-1]
            if k < len(values):
                text += f"{{{values[k][0]}:F{values[k][2]}}}" if values[k][1] == "float" else f"{{{values[k][0]}}}"
        return f'{"$" if values else ""}"{text}"'

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        return f"Console.WriteLine({self._format(parts, values)});"

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        return f"{name}.Write({self._format(parts, values)});"

    def shut(self, name: str) -> str:
        return f"{name}.Close();"

    def stop(self) -> str:
        return "Environment.Exit(1);"

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        extra = ["", "    static T[] Filled<T>(int count, T value)", "    {", "        var list = new T[count];", "        Array.Fill(list, value);", "        return list;", "    }"] if "Filled" in self.used else []
        return [*[t.strip() for t in title], "", "using System;", "using System.Collections.Generic;", "using System.Globalization;", "using System.IO;", "", "static class Model", "{",
                *body[1:], *extra, "}"]


class Go(Tongue):
    key, name, ending = "go", "Go", ".go"
    run = ("go run {file}",)
    needs = "Go, from go.dev"
    calls = {**{n: f"math.{n.capitalize()}" for n in ("exp", "sqrt", "sin", "cos", "tan", "sinh", "cosh", "tanh", "min", "max", "abs", "floor", "log", "log10", "pow")}}
    types = {"int": "int", "float": "float64", "bool": "bool", "text": "string"}

    def end(self, text: str) -> str:
        return text

    def to_real(self, node: ast.expr) -> Tuple[str, int]:
        return f"float64({self.say(node)})", ATOM

    def choice(self, node: ast.IfExp) -> Tuple[str, int]:
        self.used.add("pick")
        return f"pick({self.say(node.test)}, {self.say(node.body)}, {self.say(node.orelse)})", ATOM

    def loop(self, name: str, low: ast.expr, high: ast.expr) -> str:
        return f"for {name} := {self.say(low)}; {name} < {self.at(high, SUM)}; {name}++"

    def while_(self, test: ast.expr) -> str:
        return f"for {self.say(test)}"

    def if_(self, test: ast.expr) -> str:
        return f"if {self.say(test)}"

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        if name == "dice":
            self.put(f"var dice = []float64{{{', '.join(['12345.0'] * 6)}}}")
        elif isinstance(node.value, ast.List):
            text = self.values(node.value)
            self.put(f"var {name} = []{self.types[LISTS[kind]]}{{{text}}}{self.note(node)}")
        else:
            self.put(f"const {name} = {self.say(node.value)}{self.note(node)}")

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        if kind == "file":
            assert isinstance(value, ast.Call)
            self.used.add("create")
            return f"{name}_file, {name} := create({self.say(value.args[0])})"
        if kind in LISTS:
            what, count = self.repeated(value)
            own = self.types[LISTS[kind]]
            if isinstance(what, ast.Constant) and not what.value:
                return f"{name} := make([]{own}, {self.say(count)})"
            self.used.add("filled")
            return f"{name} := filled[{own}]({self.say(count)}, {self.say(what)})"
        return f"{name} := {self.say(value)}" if kind != "float" else f"var {name} float64 = {self.say(value)}"

    def grow(self, name: str, kind: str) -> str:
        return f"{name} := []{self.types[LISTS[kind]]}{{}}"

    def append(self, name: str, value: str) -> str:
        return f"{name} = append({name}, {value})"

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        return f"{', '.join(names)} {':=' if new else '='} {self.say(value)}"

    def header(self, node: ast.FunctionDef) -> None:
        outs = ["float64"] * len(self.returns[node.name])
        args = f"{', '.join(a.arg for a in node.args.args)} float64" if node.args.args else ""
        back = "" if not outs else outs[0] + " " if len(outs) == 1 else f"({', '.join(outs)}) "
        self.put(f"func {node.name}({args}) {back}{{")

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        self.put(f"return {', '.join(values)}")

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text, given = self.percent([*parts[:-1], parts[-1] + "\n"], values)
        return f"fmt.Printf({', '.join([text, *given])})"

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text, given = self.percent(parts, values)
        return f"fmt.Fprintf({', '.join([name, text, *given])})"

    def shut(self, name: str) -> str:
        return f"{name}.Flush()\n{'    ' * self.deep}{name}_file.Close()"

    def stop(self) -> str:
        self.used.add("os")
        return "os.Exit(1)"

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        extra: List[str] = []
        if "create" in self.used:
            extra += ["", "// A file to write to", "func create(name string) (*os.File, *bufio.Writer) {", "    file, err := os.Create(name)", "    if err != nil {", "        panic(err)", "    }",
                      "    return file, bufio.NewWriter(file)", "}"]
        if "filled" in self.used:
            extra += ["", "// A list of count times the same value", "func filled[T any](count int, value T) []T {", "    list := make([]T, count)", "    for n := range list {",
                      "        list[n] = value", "    }", "    return list", "}"]
        if "pick" in self.used:
            extra += ["", "func pick(yes bool, a, b float64) float64 {", "    if yes {", "        return a", "    }", "    return b", "}"]
        whole = "\n".join([*body, *extra])
        needs = [f'    "{n}"' for n, mark in (("bufio", "bufio."), ("fmt", "fmt."), ("math", "math."), ("os", "os.")) if mark in whole]
        text = [*title, "", "package main", "", "import (", *needs, ")", *body, *extra]
        return [re.sub(r"^(?:    )+", lambda m: "\t" * (len(m.group()) // 4), line) for part in text for line in part.split("\n")]


class JavaScript(Tongue):
    key, name, ending = "javascript", "JavaScript", ".js"
    run = ("node {file}",)
    needs = "Node.js, from nodejs.org"
    calls = {n: f"Math.{n}" for n in ("exp", "sqrt", "sin", "cos", "tan", "sinh", "cosh", "tanh", "min", "max", "abs", "floor", "log", "log10", "pow")}
    unequal = "!=="

    def expr(self, node: ast.expr) -> Tuple[str, int]:
        text, level = super().expr(node)
        return (text.replace(" == ", " === "), level) if isinstance(node, ast.Compare) else (text, level)

    def to_whole(self, node: ast.expr) -> Tuple[str, int]:
        return f"Math.trunc({self.say(node)})", ATOM

    def loop(self, name: str, low: ast.expr, high: ast.expr) -> str:
        return f"for (let {name} = {self.say(low)}; {name} < {self.at(high, SUM)}; {name}++)"

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        if name == "dice":
            self.put("const dice = new Float64Array(6).fill(12345.0);")
        elif isinstance(node.value, ast.List):
            self.put(f"const {name} = [{self.values(node.value)}];{self.note(node)}")
        else:
            self.put(f"const {name} = {self.say(node.value)};{self.note(node)}")

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        if kind == "file":
            assert isinstance(value, ast.Call)
            self.used.add("table")
            return f"const {name} = table({self.say(value.args[0])});"
        if kind in LISTS:
            what, count = self.repeated(value)
            own = {"ints": "Int32Array", "floats": "Float64Array", "bools": "Array"}[kind]
            fill = "" if isinstance(what, ast.Constant) and not what.value and kind != "bools" else f".fill({self.say(what)})"
            return f"const {name} = new {own}({self.say(count)}){fill};"
        return f"{'let' if self.changes_later(name) else 'const'} {name} = {self.say(value)};"

    def grow(self, name: str, kind: str) -> str:
        return f"const {name} = [];"

    def append(self, name: str, value: str) -> str:
        return f"{name}.push({value});"

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        return f"{'let ' if new else ''}[{', '.join(names)}] = {self.say(value)};"

    def header(self, node: ast.FunctionDef) -> None:
        self.put(f"function {node.name}({', '.join(a.arg for a in node.args.args)}) {{")

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        self.put(f"return {values[0] if len(values) == 1 else '[' + ', '.join(values) + ']'};")

    def _format(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        if not values:
            return self.quoted(parts[0])
        text = ""
        for k, part in enumerate(parts):
            text += part.replace("\\", "\\\\").replace("`", "\\`").replace("$", "\\$").replace("\n", "\\n")
            if k < len(values):
                text += f"${{{values[k][0]}.toFixed({values[k][2]})}}" if values[k][1] == "float" else f"${{{values[k][0]}}}"
        return f"`{text}`"

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        return f"console.log({self._format(parts, values)});"

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        return f"{name}.write({self._format(parts, values)});"

    def shut(self, name: str) -> str:
        return f"{name}.close();"

    def stop(self) -> str:
        return "process.exitCode = 1;"

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        extra = ['const fs = require("fs");', "", "// A file to write to", "function table(name) {", "    const parts = [];",
                 "    return { write: text => parts.push(text), close: () => fs.writeFileSync(name, parts.join(\"\")) };", "}"] if "table" in self.used else []
        return [*title, "", '"use strict";', *extra, *body, "", "main();"]


class Julia(Tongue):
    key, name, ending, comment = "julia", "Julia", ".jl", "#"
    run = ("julia {file}",)
    needs = "Julia, from julialang.org"
    one_based = True
    types = {"int": "Int", "float": "Float64", "bool": "Bool", "text": "String"}

    def end(self, text: str) -> str:
        return text

    def open(self, text: str, node: ast.stmt) -> None:
        self.put(text + self.note(node, whole=False))

    def close(self) -> None:
        self.put("end")

    def quoted(self, text: str) -> str:
        return super().quoted(text).replace("$", "\\$")

    def loop(self, name: str, low: ast.expr, high: ast.expr) -> str:
        return f"for {name} in {self.span(low, high)}"

    def span(self, low: ast.expr, high: ast.expr) -> str:
        if isinstance(high, ast.Constant):
            return f"{self.at(low, SUM)}:{high.value - 1}"
        if isinstance(high, ast.BinOp) and isinstance(high.op, ast.Add) and isinstance(high.right, ast.Constant) and high.right.value == 1:
            return f"{self.at(low, SUM)}:{self.at(high.left, SUM)}"
        return f"{self.at(low, SUM)}:{self.at(high, SUM)} - 1"

    def while_(self, test: ast.expr) -> str:
        return f"while {self.say(test)}"

    def if_(self, test: ast.expr) -> str:
        return f"if {self.say(test)}"

    def else_(self, test: Optional[ast.expr]) -> str:
        return "else" if test is None else f"elseif {self.say(test)}"

    def power(self, base: ast.expr, exponent: ast.expr) -> Tuple[str, int]:
        if isinstance(exponent, ast.Constant) and float(exponent.value).is_integer() and abs(exponent.value) < 64:
            return f"{self.at(base, ATOM)}^{int(exponent.value)}" if exponent.value >= 0 else f"{self.at(base, ATOM)}^({int(exponent.value)})", POWER
        return f"{self.at(base, ATOM)}^{self.at(exponent, ATOM)}", POWER

    def to_real(self, node: ast.expr) -> Tuple[str, int]:
        return f"Float64({self.say(node)})", ATOM

    def to_whole(self, node: ast.expr) -> Tuple[str, int]:
        return f"trunc(Int, {self.say(node)})", ATOM

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        if name == "dice":
            self.put("const dice = fill(12345.0, 6)")
        elif isinstance(node.value, ast.List):
            self.put(f"const {name} = [{self.values(node.value)}]{self.note(node)}")
        else:
            self.put(f"const {name} = {self.say(node.value)}{self.note(node)}")

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        if kind == "file":
            assert isinstance(value, ast.Call)
            return f'{name} = open({self.say(value.args[0])}, "w")'
        if kind in LISTS:
            what, count = self.repeated(value)
            return f"{name} = fill({self.say(what)}, {self.say(count)})"
        return f"{name} = {self.say(value)}"

    def grow(self, name: str, kind: str) -> str:
        return f"{name} = {self.types[LISTS[kind]]}[]"

    def append(self, name: str, value: str) -> str:
        return f"push!({name}, {value})"

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        return f"{', '.join(names)} = {self.say(value)}"

    def header(self, node: ast.FunctionDef) -> None:
        self.put(f"function {node.name}({', '.join(a.arg for a in node.args.args)})")

    def finish_function(self, node: ast.FunctionDef) -> None:
        self.put("end")

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        self.put(f"return {', '.join(values)}")

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        if not values:
            return f"println({self.quoted(parts[0])})"
        text, given = self.percent([*parts[:-1], parts[-1] + "\n"], values)
        return f"@printf({', '.join([text, *given])})"

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        if not values:
            return f"print({name}, {self.quoted(parts[0])})"
        text, given = self.percent(parts, values)
        return f"@printf({', '.join([name, text, *given])})"

    def shut(self, name: str) -> str:
        return f"close({name})"

    def stop(self) -> str:
        return "exit(1)"

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        return [*title, "", "using Printf", *body, "", "main()"]


class Matlab(Julia):
    key, name, ending, comment = "matlab", "MATLAB", ".m", "%"
    run = ("matlab -batch {stem}", "octave --eval {stem}")
    needs = "MATLAB, or the free GNU Octave. Keep the file's name: it is the name of the function in it"
    both, either, negate, unequal = "&&", "||", "~", "~="

    def __init__(self, source: str, title: str = "model") -> None:
        super().__init__(source, title)
        self.deep = 1
        self.results: List[str] = []

    def end(self, text: str) -> str:
        return text + ";"

    def constant(self, value: object) -> str:
        return super().constant(value)

    def quoted(self, text: str) -> str:
        return "'" + text.replace("'", "''").replace("\n", "\\n") + "'"

    def element(self, array: str, index: ast.expr, kind: str) -> str:
        return f"{array}{{{self.place(index)}}}" if kind == "texts" else f"{array}({self.place(index)})"

    def modulo(self, a: ast.expr, b: ast.expr) -> Tuple[str, int]:
        return f"mod({self.say(a)}, {self.say(b)})", ATOM

    def choice(self, node: ast.IfExp) -> Tuple[str, int]:
        self.used.add("pick")
        return f"pick({self.say(node.test)}, {self.say(node.body)}, {self.say(node.orelse)})", ATOM

    def to_real(self, node: ast.expr) -> Tuple[str, int]:
        return self.expr(node)

    def to_whole(self, node: ast.expr) -> Tuple[str, int]:
        return f"fix({self.say(node)})", ATOM

    def loop(self, name: str, low: ast.expr, high: ast.expr) -> str:
        return f"for {name} = {self.span(low, high)}"

    def fixed(self, name: str, kind: str, node: ast.Assign) -> None:
        if name == "dice":
            self.put("dice = 12345.0 * ones(1, 6);")
        elif isinstance(node.value, ast.List):
            text = self.values(node.value, onward=" ...").replace("\n    ", "\n        ")
            self.put(f"{name} = {{{text}}};" if kind == "texts" else f"{name} = [{text}];{self.note(node)}")
        else:
            self.put(f"{name} = {self.say(node.value)};{self.note(node)}")

    def declare(self, name: str, kind: str, value: ast.expr) -> str:
        if kind == "file":
            assert isinstance(value, ast.Call)
            return f"{name} = fopen({self.say(value.args[0])}, 'w');"
        if kind in LISTS:
            what, count = self.repeated(value)
            if kind == "bools":
                return f"{name} = {self.say(what)}(1, {self.say(count)});"
            if isinstance(what, ast.Constant) and not what.value:
                return f"{name} = zeros(1, {self.say(count)});"
            return f"{name} = {self.at(what, PRODUCT)} * ones(1, {self.say(count)});"
        return f"{name} = {self.say(value)};"

    def grow(self, name: str, kind: str) -> str:
        return f"{name} = [];"

    def append(self, name: str, value: str) -> str:
        return f"{name}(end + 1) = {value};"

    def unpack(self, names: Sequence[str], value: ast.Call, new: bool) -> str:
        return f"[{', '.join(names)}] = {self.say(value)};"

    def header(self, node: ast.FunctionDef) -> None:
        last = node.body[-1]
        outs = len(self.returns[node.name])
        self.results = [f"out_{k + 1}" for k in range(outs)] if outs > 1 else ["value"] * outs
        returns = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
        if len(returns) == 1 and isinstance(last, ast.Return) and last.value is not None:
            given = last.value.elts if isinstance(last.value, ast.Tuple) else [last.value]
            if all(isinstance(g, ast.Name) and g.id not in [a.arg for a in node.args.args] for g in given):
                self.results = [self._name(g) for g in given]
        back = "" if not outs else self.results[0] + " = " if outs == 1 else f"[{', '.join(self.results)}] = "
        self.put(f"function {back}{node.name}({', '.join(a.arg for a in node.args.args)})")

    def give(self, values: Sequence[str], node: ast.stmt) -> None:
        if list(values) == self.results:
            return
        for name, value in zip(self.results, values):
            self.put(f"{name} = {value};")
        if self.deep > 2:
            self.put("return;")

    def show(self, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text, given = self.percent([*parts[:-1], parts[-1] + "\n"], values, "'")
        return f"fprintf({', '.join([text, *given])});"

    def write_to(self, name: str, parts: List[str], values: List[Tuple[str, str, str]]) -> str:
        text, given = self.percent(parts, values, "'")
        return f"fprintf({', '.join([name, text, *given])});"

    def shut(self, name: str) -> str:
        return f"fclose({name});"

    def stop(self) -> str:
        return "error('This program does not agree with NeuroLab.');"

    def finish(self, title: List[str], body: List[str]) -> List[str]:
        extra = ["", "    function value = pick(yes, a, b)", "        if yes", "            value = a;", "        else", "            value = b;", "        end", "    end"] if "pick" in self.used else []
        first = next(n for n, line in enumerate(body) if line.startswith("    function ") or line.startswith("    % ") and body[n + 1].startswith("    function "))
        return [f"function {self.title}()", *[t.strip() for t in title], *body[:first], "    main();", "", *body[first:], *extra, "", "end"]


class Python(Tongue):
    key, name, ending, comment = "python", "Python", ".py", "#"
    run = ("python3 {file}",)
    needs = "Python 3.8 or newer, without any package"

    def __init__(self, source: str, title: str = "model") -> None:
        super().__init__(source, title)
        self.source = source

    def write(self) -> str:
        """The program is Python already."""
        called = {n.func.id for n in ast.walk(self.tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        wanted = sorted(called & {"exp", "sqrt", "sin", "cos", "tan", "sinh", "cosh", "tanh", "floor", "log", "log10"})
        head, _, rest = self.source.partition("\n\n")
        text = rest.replace("exit(1)", "raise SystemExit(1)").replace("[]  # int", "[]").replace("[]  # float", "[]")
        given = f"\nfrom math import {', '.join(wanted)}\n" if wanted else ""
        return f'#!/usr/bin/env python3\n{head}\n{given}\n{text.rstrip()}\n\n\nif __name__ == "__main__":\n    main()\n'


TONGUES: Dict[str, Type[Tongue]] = {t.key: t for t in (Python, Rust, CSharp, C, Julia, Matlab, Go, JavaScript)}
#: Other ways to ask for a language.
CALLED = {"rs": "rust", "c#": "csharp", "cs": "csharp", "jl": "julia", "m": "matlab", "octave": "matlab", "js": "javascript", "py": "python", "golang": "go", "c++": "c", "cpp": "c"}


def translate(program: str, language: str, title: str = "model") -> str:
    """A program in the common part of Python, written in another language."""
    key = CALLED.get(language.lower().lstrip("."), language.lower())
    if key not in TONGUES:
        raise ValueError(f"I cannot write {language}. I can write {', '.join(t.name for t in TONGUES.values())}.")
    return TONGUES[key](program, title).write()
