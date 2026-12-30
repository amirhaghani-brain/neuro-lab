"""Wiring diagrams as files that people and other programs use.

``.csv`` ``.tsv``   a list of connections with a heading, such as ``pre,post,synapses``. A second table
                    beside it (NAME-neurons.csv) says more about each neuron.
                    Or a square table: names along the top and down the side, numbers in between.
``.graphml``        what NetworkX, Gephi, Cytoscape and igraph read and write.
``.npz``            NeuroLab's own format, which keeps everything.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.etree import ElementTree
from xml.sax.saxutils import escape, quoteattr

import numpy as np

from .diagram import CHEMICAL, ELECTRICAL, Connectome

LARGEST = 2_000_000_000          # bytes
PRE = ("pre", "presynaptic", "source", "from", "sender", "pre_id", "source_id", "pre_pt_root_id", "bodyid_pre", "body_pre", "presynaptic_id", "neuron1", "neuron 1", "cell1", "node1", "origin")
POST = ("post", "postsynaptic", "target", "to", "receiver", "post_id", "target_id", "post_pt_root_id", "bodyid_post", "body_post", "postsynaptic_id", "neuron2", "neuron 2", "cell2", "node2", "destination")
COUNT = ("synapses", "syn_count", "count", "weight", "n", "nbr", "number", "synapse_count", "connectivity", "strength", "value")
KIND = ("kind", "type", "connection", "synapse_type", "syn_type", "synclass")
SENT = ("transmitter", "neurotransmitter", "nt", "nt_type", "top_nt", "predicted_nt")
SIGN = ("sign", "effect", "excitatory")
ID = ("id", "root_id", "neuron", "body", "bodyid", "name", "cell", "node", "neuron_id", "cell_id", "cell name", "label")
GAPS = ("electrical", "gap", "gapjunction", "gap junction", "gap_junction", "gj", "ej", "e", "generic_gj")
ENDINGS = (".csv", ".tsv", ".txt", ".graphml", ".npz")


def open_diagram(path: Path, neurons: Optional[Path] = None) -> Connectome:
    """Read a wiring diagram from a file."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"there is no file at {path}")
    if path.suffix.lower() not in ENDINGS:
        raise ValueError(f"I can open {', '.join(ENDINGS)}, and this file ends in '{path.suffix or path.name}'")
    if path.stat().st_size > LARGEST:
        raise ValueError(f"{path.name} is over two gigabytes")
    if path.suffix.lower() == ".npz":
        return Connectome.load(path)
    if path.suffix.lower() == ".graphml":
        return _from_graphml(path)
    beside = neurons or next((q for q in (path.with_name(f"{path.stem}{tail}{path.suffix}") for tail in ("-neurons", "_neurons")) if q.is_file()), None)
    with open(path, encoding="utf-8-sig", newline="") as text:
        start = text.read(65536)
        text.seek(0)
        rows = csv.reader(text, delimiter=_mark(start, path))
        head = next((r for r in rows if any(x.strip() for x in r)), None)
        if head is None:
            raise ValueError(f"{path.name} is empty")
        small = [h.strip().lower() for h in head]
        pre, post = _column(small, PRE), _column(small, POST)
        if pre is None or post is None:
            return _square(path, head, rows, beside)
        many, kind, sent, sign = _column(small, COUNT), _column(small, KIND), _column(small, SENT), _column(small, SIGN)
        at: Dict[str, int] = {}
        parts: Dict[str, Tuple[List[int], List[int], List[float]]] = {CHEMICAL: ([], [], []), ELECTRICAL: ([], [], [])}
        transmitter: Dict[int, str] = {}
        signs: Dict[int, float] = {}
        for line, row in enumerate(rows, 2):
            if not row or not any(row):
                continue
            try:
                a, b = row[pre].strip(), row[post].strip()
                w = 1.0 if many is None or not row[many].strip() else float(row[many])
            except IndexError:
                raise ValueError(f"{path.name}, line {line}: this line is shorter than the heading") from None
            except ValueError:
                raise ValueError(f"{path.name}, line {line}: '{row[many or 0]}' is not a number of synapses") from None
            if not a or not b:
                continue
            _exact(a, path, line)
            i, j = at.setdefault(a, len(at)), at.setdefault(b, len(at))
            where = parts[ELECTRICAL if kind is not None and kind < len(row) and row[kind].strip().lower() in GAPS else CHEMICAL]
            where[0].append(i)
            where[1].append(j)
            where[2].append(abs(w))
            if w < 0:
                signs[i] = -1.0
            if sent is not None and sent < len(row) and row[sent].strip():
                transmitter.setdefault(i, row[sent].strip().lower())
            if sign is not None and sign < len(row) and row[sign].strip():
                signs[i] = _signed(row[sign], path, line)
    if not at:
        raise ValueError(f"{path.name} has a heading and no connections")
    return _together(path, at, parts, transmitter, signs, beside)


def _mark(start: str, path: Path) -> str:
    if path.suffix.lower() == ".tsv":
        return "\t"
    first = next((x for x in start.splitlines() if x.strip()), "")
    return max(",;\t", key=first.count) if any(m in first for m in ",;\t") else " "


def _column(head: Sequence[str], names: Sequence[str]) -> Optional[int]:
    return next((head.index(n) for n in names if n in head), None)


def _exact(cell: str, path: Path, line: int) -> None:
    if re.fullmatch(r"\d\.\d+[eE]\+\d+", cell):
        raise ValueError(f"{path.name}, line {line}: the id {cell} was rounded, probably by a spreadsheet program, so nobody knows which neuron it was. Export the table again with the ids as text")


def _signed(word: str, path: Path, line: int) -> float:
    low = word.strip().lower()
    if low in ("e", "exc", "excitatory", "excites", "true"):
        return 1.0
    if low in ("i", "inh", "inhibitory", "holds back", "false"):
        return -1.0
    try:
        return float(np.sign(float(low)))
    except ValueError:
        raise ValueError(f"{path.name}, line {line}: '{word}' should be 1 (excites) or -1 (holds back)") from None


def _square(path: Path, head: List[str], rows: Any, beside: Optional[Path]) -> Connectome:
    names = [h.strip() for h in head[1:]]
    while names and not names[-1]:
        names.pop()
    body, side = [], []
    for line, row in enumerate(rows, 2):
        if not row or not any(x.strip() for x in row):
            continue
        side.append(row[0].strip())
        try:
            body.append([float(x) if x.strip() else 0.0 for x in row[1:len(names) + 1]])
        except ValueError:
            body = []
            break
        if len(side) > 5000:
            raise ValueError(f"{path.name}: a square table may have up to 5,000 neurons. Use a list of connections for more")
    if not body or len(names) < 2 or any(len(r) != len(names) for r in body):
        raise ValueError(f"{path.name}: I look for a heading with a sender and a receiver, such as pre,post,synapses, or for a square table with names along the top and down the side. The heading here is: {', '.join(head[:6])}")
    at = {n: k for k, n in enumerate(dict.fromkeys([*side, *names]))}
    table = np.array(body)
    i, j = np.nonzero(table)
    signs = {at[side[k]]: -1.0 for k in np.flatnonzero((table < 0).any(1))}
    parts = {CHEMICAL: ([at[side[k]] for k in i], [at[names[k]] for k in j], np.abs(table[i, j]).tolist()), ELECTRICAL: ([], [], [])}
    return _together(path, at, parts, {}, signs, beside)


def _together(path: Path, at: Dict[str, int], parts: Dict[str, Tuple[List[int], List[int], List[float]]], transmitter: Dict[int, str], signs: Dict[int, float],
              beside: Optional[Path]) -> Connectome:
    labels: Dict[str, List[str]] = {}
    place = None
    notes = [f"read from {path.name}"]
    if beside is not None:
        with open(beside, encoding="utf-8-sig", newline="") as text:
            start = text.read(65536)
            text.seek(0)
            table = csv.DictReader(text, delimiter=_mark(start, beside))
            columns = {(k or "").strip().lower(): k for k in table.fieldnames or []}
            key = next((columns[k] for k in ID if k in columns), None)
            if key is None:
                raise ValueError(f"{beside.name}: I look for a column with the neurons, called id or name")
            told = {str(r[key]).strip(): r for r in table if r.get(key)}
        for one in told:                                   # neurons without connections belong to the diagram as well
            at.setdefault(one, len(at))
        cells = list(at)
        for low, column in columns.items():
            if column == key or low in ("x", "y", "z", *SIGN) or not low:
                continue
            labels["transmitter" if low in SENT else low.replace(" ", "_")[:40]] = [str(told.get(c, {}).get(column) or "").strip() for c in cells]
        if all(k in columns for k in "xyz"):
            place = np.array([[_number(told.get(c, {}).get(columns[k])) for k in "xyz"] for c in cells])
        signed = next((columns[k] for k in SIGN if k in columns), None)
        if signed:
            for c, r in told.items():
                if (r.get(signed) or "").strip():
                    signs[at[c]] = _signed(str(r[signed]), beside, 0)
        notes.append(f"with the neurons described in {beside.name}")
    if transmitter and "transmitter" not in labels:
        labels["transmitter"] = [transmitter.get(k, "") for k in range(len(at))]
    c = Connectome.made(clean(path.stem), list(at), parts[CHEMICAL], parts[ELECTRICAL], labels=labels, place=place, about=f"From {path.name}", notes=tuple(notes))
    if signs:
        sign = c.sign.copy()
        for k, s in signs.items():
            sign[k] = int(s)
        c = c._with("signs as given in the table", sign=sign)
    return c


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def clean(name: str) -> str:
    """A name that can be a file and a word in Neuro."""
    return re.sub(r"[^\w-]+", "-", name).strip("-")[:60] or "wiring"


def _from_graphml(path: Path) -> Connectome:
    if path.stat().st_size > 400_000_000:
        raise ValueError(f"{path.name} is too long. Use a list of connections (.csv)")
    text = path.read_text(encoding="utf-8-sig")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError(f"{path.name} declares entities, which this program does not read")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        raise ValueError(f"{path.name} is not a complete XML file ({error})") from None
    tag = re.match(r"\{[^}]*\}", root.tag)
    ns = tag.group(0) if tag else ""
    graph = root.find(f"{ns}graph")
    if graph is None:
        raise ValueError(f"{path.name} has no graph in it")
    keys = {k.get("id", ""): (k.get("for", ""), (k.get("attr.name") or k.get("id", "")).strip().lower()) for k in root.iter(f"{ns}key")}

    def said(item: Any) -> Dict[str, str]:
        return {keys.get(d.get("key", ""), ("", d.get("key", "")))[1]: (d.text or "").strip() for d in item.findall(f"{ns}data")}

    at: Dict[str, int] = {}
    rows: List[Dict[str, str]] = []
    for node in graph.iter(f"{ns}node"):
        if node.get("id", "") not in at:
            at[node.get("id", "")] = len(at)
            rows.append(said(node))
    parts: Dict[str, Tuple[List[int], List[int], List[float]]] = {CHEMICAL: ([], [], []), ELECTRICAL: ([], [], [])}
    signs: Dict[int, float] = {}
    for k, (_, name) in enumerate(keys.values()):
        if k > 200:
            raise ValueError(f"{path.name} has too many kinds of labels")
    for edge in graph.iter(f"{ns}edge"):
        a, b = edge.get("source", ""), edge.get("target", "")
        if a not in at or b not in at:
            raise ValueError(f"{path.name}: a connection from '{a}' to '{b}' names a node that is not there")
        data = said(edge)
        w = _number(next((data[k] for k in COUNT if data.get(k)), "1"))
        w = 1.0 if np.isnan(w) else w
        gap = next((data[k].lower() for k in KIND if data.get(k)), "") in GAPS
        both = edge.get("directed", "true" if graph.get("edgedefault") != "undirected" else "false") == "false"
        for i, j in ((at[a], at[b]), (at[b], at[a])) if both and not gap else ((at[a], at[b]),):
            where = parts[ELECTRICAL if gap else CHEMICAL]
            where[0].append(i)
            where[1].append(j)
            where[2].append(abs(w))
        if w < 0:
            signs[at[a]] = -1.0
    if not at:
        raise ValueError(f"{path.name} has no neurons in it")
    columns = list(dict.fromkeys(k for r in rows for k in r))
    labels = {("transmitter" if k in SENT else k.replace(" ", "_")[:40]): [r.get(k, "") for r in rows] for k in columns if k not in ("x", "y", "z", *SIGN)}
    place = np.array([[_number(r.get(k)) for k in "xyz"] for r in rows]) if all(k in columns for k in "xyz") else None
    for k, r in enumerate(rows):
        word = next((r[q] for q in SIGN if r.get(q)), "")
        if word:
            signs[k] = _signed(word, path, 0)
    c = Connectome.made(clean(path.stem), list(at), parts[CHEMICAL], parts[ELECTRICAL], labels=labels, place=place, about=f"From {path.name}", notes=(f"read from {path.name}",))
    if signs:
        sign = c.sign.copy()
        for k, s in signs.items():
            sign[k] = int(s)
        c = c._with("signs as given in the file", sign=sign)
    return c


def save_diagram(c: Connectome, path: Path) -> List[Path]:
    """Write a diagram for another program. Gives the files that were made."""
    path = Path(path)
    end = path.suffix.lower()
    if end not in (".csv", ".tsv", ".graphml", ".npz"):
        raise ValueError(f"a wiring diagram can be written as .csv, .tsv, .graphml or .npz, not as '{end or path.name}'")
    path.parent.mkdir(parents=True, exist_ok=True)
    if end == ".npz":
        return [c.save(path)]
    if end == ".graphml":
        if c.chemical.size + c.electrical.size > 2_000_000:
            raise ValueError("that is over two million connections, far too many for a .graphml file. Cut out a circuit first, or use .csv")
        path.write_text(_graphml(c), encoding="utf-8")
        return [path]
    mark = "\t" if end == ".tsv" else ","
    names = c.names(np.arange(len(c)))
    with open(path, "w", encoding="utf-8", newline="") as out:
        w = csv.writer(out, delimiter=mark)
        w.writerow(["pre", "post", c.counted, "kind"])
        for kind, x in ((CHEMICAL, c.chemical), (ELECTRICAL, c.electrical)):
            for a in range(0, x.size, 200_000):
                part = slice(a, a + 200_000)
                w.writerows((c.ids[i], c.ids[j], f"{n:g}", kind) for i, j, n in zip(x.pre[part], x.post[part], x.count[part].tolist()))
    beside = path.with_name(f"{path.stem}-neurons{path.suffix}")
    columns = [k for k in c.labels if k != "name"]
    with open(beside, "w", encoding="utf-8", newline="") as out:
        w = csv.writer(out, delimiter=mark)
        w.writerow(["id", "name", *columns, "sign", *(["x", "y", "z"] if c.place is not None else [])])
        lists = [c.labels[k][np.arange(len(c))] for k in columns]
        for k in range(len(c)):
            spot = [] if c.place is None else ["" if np.isnan(v) else f"{v:.3f}" for v in c.place[k]]
            w.writerow([c.ids[k], _harmless(names[k]), *[_harmless(col[k]) for col in lists], int(c.sign[k]), *spot])
    return [path, beside]


def _harmless(text: str) -> str:
    """A spreadsheet runs what begins with one of these signs."""
    return "'" + text if text[:1] in ("=", "+", "@") or (text[:1] == "-" and not re.fullmatch(r"-?[\d.]+", text)) else text


def _graphml(c: Connectome) -> str:
    out = io.StringIO()
    out.write('<?xml version="1.0" encoding="UTF-8"?>\n<graphml xmlns="http://graphml.graphdrawing.org/xmlns">\n')
    columns = list(c.labels)
    for k, name in enumerate(columns):
        out.write(f'  <key id="n{k}" for="node" attr.name={quoteattr(name)} attr.type="string"/>\n')
    out.write('  <key id="sign" for="node" attr.name="sign" attr.type="int"/>\n')
    if c.place is not None:
        for q in "xyz":
            out.write(f'  <key id="{q}" for="node" attr.name="{q}" attr.type="double"/>\n')
    out.write(f'  <key id="w" for="edge" attr.name="weight" attr.type="double"/>\n  <key id="k" for="edge" attr.name="kind" attr.type="string"/>\n  <graph id={quoteattr(c.name)} edgedefault="directed">\n')
    lists = [c.labels[k][np.arange(len(c))] for k in columns]
    for i in range(len(c)):
        data = "".join(f'<data key="n{k}">{escape(col[i])}</data>' for k, col in enumerate(lists) if col[i])
        if c.place is not None and not np.isnan(c.place[i]).any():
            data += "".join(f'<data key="{q}">{v:.3f}</data>' for q, v in zip("xyz", c.place[i]))
        out.write(f'    <node id={quoteattr(str(c.ids[i]))}>{data}<data key="sign">{int(c.sign[i])}</data></node>\n')
    for kind, x in ((CHEMICAL, c.chemical), (ELECTRICAL, c.electrical)):
        for i, j, n in zip(x.pre, x.post, x.count.tolist()):
            out.write(f'    <edge source={quoteattr(str(c.ids[i]))} target={quoteattr(str(c.ids[j]))}><data key="w">{n:g}</data><data key="k">{kind}</data></edge>\n')
    out.write("  </graph>\n</graphml>\n")
    return out.getvalue()


__all__ = ["ENDINGS", "clean", "open_diagram", "save_diagram"]
