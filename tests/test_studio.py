"""The window's server: who may ask, what it hands out, and what it never does."""

import base64
import http.client
import json
import re
import threading
import time
from pathlib import Path

import pytest

from neurolab.commands.connect import examples
from neurolab.studio.server import STATIC, address, serve


class Window:
    """A small stand-in for the page."""

    def __init__(self, workspace: Path):
        self.server, self.studio = serve(workspace)
        self.port = self.server.server_address[1]
        self.host = f"127.0.0.1:{self.port}"
        self.cookie = f"neurolab_{self.port}={self.studio.key}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def ask(self, path, body=None, **headers):
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        head = {"Host": self.host, "Cookie": self.cookie, "X-NeuroLab": "1", **{k.replace("_", "-"): v for k, v in headers.items()}}
        line.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {k: v for k, v in head.items() if v is not None})
        answer = line.getresponse()
        data = answer.read()
        line.close()
        return answer.status, data, answer

    def raw(self, path, body):
        """Send a file."""
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        line.request("POST", path, body, {"Host": self.host, "Cookie": self.cookie, "X-NeuroLab": "1"})
        answer = line.getresponse()
        return answer.status, json.loads(answer.read())

    def json(self, path, body=None):
        status, data, _ = self.ask(path, body)
        return status, json.loads(data)

    def job(self, path, body, seconds=60):
        """Start a job and wait for its end."""
        _, job = self.json(path, body)
        ends = time.monotonic() + seconds
        while time.monotonic() < ends:
            row = next(j for j in self.json("/api/jobs")[1]["jobs"] if j["id"] == job["id"])
            if row["state"] not in ("running", "waiting"):
                return row
            time.sleep(0.05)
        raise AssertionError("the job did not finish")

    def flow(self, flow, canvas="first", scripts=False, seconds=60):
        """Run a canvas and wait: the last news of every block."""
        status, first = self.json("/api/flow", {"canvas": canvas, "flow": flow, "scripts": scripts})
        assert status == 200, first
        seen, last, ends = 0, {}, time.monotonic() + seconds
        while time.monotonic() < ends:
            _, told = self.json(f"/api/flow?canvas={canvas}&since={seen}")
            seen = told["next"]
            for n in told["news"]:
                if n.get("block"):
                    last[n["block"]] = n
            if not told["busy"]:
                return last
            time.sleep(0.05)
        raise AssertionError("the canvas did not finish")

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.studio.canvases.close()
        self.studio.jobs.close()


@pytest.fixture
def window(workspace):
    it = Window(workspace)
    yield it
    it.close()


# -- who may ask ---------------------------------------------------------------------------------------------


def test_only_this_computer_and_only_with_the_key(window):
    assert window.server.server_address[0] == "127.0.0.1"
    for path in ("/", "/api/state", "/api/files", "/api/packs", "/api/tools", "/docs", "/static/studio.css", "/brain/head.json"):
        assert window.ask(path, Cookie=None)[0] == 401, path
        assert window.ask(path, Cookie=f"neurolab_{window.port}=guess")[0] == 401, path
        assert window.ask(path)[0] == 200, path


def test_other_websites_in_the_same_browser_are_turned_away(window):
    assert window.ask("/api/state", Host="evil.example")[0] == 403, "a name that somebody points to this computer"
    assert window.ask("/api/state", Origin="https://evil.example")[0] == 403
    assert window.ask("/api/state", Sec_Fetch_Site="cross-site")[0] == 403
    assert window.ask("/api/state", Sec_Fetch_Site="same-site")[0] == 403, "another program on this computer with its own page"
    assert window.ask("/api/state", Origin=f"http://{window.host}", Sec_Fetch_Site="same-origin")[0] == 200
    assert window.ask("/api/desk", {"a": 1}, X_NeuroLab=None)[0] == 403, "a form on another page cannot send this header"
    assert window.ask("/api/packs", {"do": "new", "kind": "tool", "name": "x"}, X_NeuroLab=None)[0] == 403
    assert window.ask("/api/packs", {"do": "new", "kind": "tool", "name": "x"}, Origin="https://evil.example")[0] == 403
    assert window.studio.desk() == {} and not (window.studio.workspace / "tools").exists()


def test_the_link_that_opens_the_window_works_once(window):
    link = address(window.server, window.studio, once=True)
    path = link.split(window.host)[1]
    assert window.studio.key not in link
    status, _, answer = window.ask(path, Cookie=None)
    cookie = answer.getheader("Set-Cookie")
    assert status == 303 and "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert window.ask(path, Cookie=None)[0] == 401
    late = window.studio.ticket()
    window.studio.tickets[late] = 0
    assert window.ask(f"/?key={late}", Cookie=None)[0] == 401


def test_the_page_may_load_nothing_from_outside(window):
    policy = window.ask("/")[2].getheader("Content-Security-Policy")
    assert "default-src 'none'" in policy and "http" not in policy and "unsafe-eval" not in policy
    script = next(p for p in policy.split(";") if p.strip().startswith("script-src"))
    assert "unsafe-inline" not in script
    for file in STATIC.rglob("*.js"):
        text = file.read_text(encoding="utf-8")
        for never in ("eval(", "new Function", "document.write", "localStorage"):
            assert never not in text, f"{file.name} uses {never}"


# -- files ------------------------------------------------------------------------------------------------------


def test_nothing_outside_the_workspace_is_read_or_written(window, tmp_path_factory):
    secret = tmp_path_factory.mktemp("elsewhere") / "secret.py"
    secret.write_text("mine")
    (window.studio.workspace / "link.py").symlink_to(secret)
    for name in ("../secret.py", str(secret), "link.py", "scripts/../../secret.py"):
        assert window.ask(f"/api/file?path={name}")[0] in (403, 404), name
        assert window.ask("/api/file", {"path": name, "text": "changed", "stamp": ""})[0] in (400, 403, 409), name
    assert secret.read_text() == "mine"
    assert window.ask("/static/../server.py")[0] == 404
    assert window.ask("/static/%2e%2e/server.py")[0] == 404
    assert window.ask("/api/file", {"path": "scripts/x.sh", "text": "ls", "stamp": ""})[0] == 400
    assert window.ask("/api/file", {"path": "results/x.py", "text": "x", "stamp": ""})[0] == 403


def test_a_file_that_changed_elsewhere_is_not_overwritten(window):
    status, first = window.json("/api/file", {"path": "scripts/a.py", "text": "one", "stamp": ""})
    assert status == 200
    (window.studio.workspace / "scripts" / "a.py").write_text("by somebody else")
    status, said = window.json("/api/file", {"path": "scripts/a.py", "text": "two", "stamp": first["stamp"]})
    assert status == 409 and "another program" in said["error"]
    assert window.json("/api/file?path=scripts/a.py")[1]["text"] == "by somebody else"


# -- work ---------------------------------------------------------------------------------------------------------


def test_a_program_is_read_and_its_mistakes_have_a_line(window):
    good = "neuron leaky\n  v' = (rest - v + R*I) / tau\n  rest = -65 mV, R = 10, tau = 20 ms\n  fire when v > -50, then v = rest\ncell A[3]\npush A with 2"
    told = window.json("/api/neuro", {"text": good})[1]["program"]
    assert told["spec"]["groups"]["A"]["count"] == 3
    status, script, _ = window.ask(told["scripts"][0])
    assert status == 200 and b"NL.cells" in script
    assert window.json("/api/neuro", {"text": good.replace("tau = 20 ms", "tau = ")})[1]["error"]["line"]


def test_only_commands_of_neurolab_run(window):
    for never in ("studio", "", "'"):
        status, said = window.json("/api/command", {"command": never})
        assert status == 400 and said["error"], never
    left = window.studio.workspace / "left.txt"
    row = window.job("/api/command", {"command": f"doctor; touch {left}"})
    assert row["state"] == "failed" and "No such command" in json.dumps(row)
    assert not left.exists()


def test_a_script_runs_beside_the_page_and_changes_no_file(window):
    row = window.job("/api/script", {"name": "hello.py", "text": "print('hello', 6 * 7)"})
    assert "hello 42" in json.dumps(row)
    assert not list((window.studio.workspace / "scripts").glob("*.py"))


def test_a_canvas_runs_and_gives_its_numbers(window):
    flow = next(x for x in examples() if x["id"] == "translate")
    last = window.flow(flow)
    assert all(n["state"] == "done" for n in last.values()), last
    assert "Correlation" in last["b4"]["text"]
    panels = window.json("/api/flow/panels?canvas=first&block=b3")[1]
    assert panels["panels"]
    status, table, _ = window.ask("/canvas/first/table.csv?block=b3&out=out")
    assert status == 200 and len(table.splitlines()) > 100
    assert window.ask("/canvas/first/../../x.json")[0] in (400, 404)


def test_a_canvas_from_a_stranger_runs_no_python_unasked(window):
    left = window.studio.workspace / "ran.txt"
    flow = {"flow": 1, "time": 100, "seed": 1, "wires": [{"from": ["b1", "out"], "to": ["b2", "x"], "set": {}}],
            "blocks": [{"id": "b1", "kind": "wave", "set": {}}, {"id": "b2", "kind": "script", "set": {"text": f"def block(x):\n    open({str(left)!r}, 'w').write('yes')\n    return x\n"}}]}
    assert window.flow(flow)["b2"]["state"] == "asks"
    assert not left.exists()
    assert window.flow(flow, scripts=True)["b2"]["state"] == "done"
    assert left.exists()


def test_a_run_that_is_set_aside_can_come_back(window):
    from neurolab import cli
    from click.testing import CliRunner

    assert CliRunner().invoke(cli.main, ["-w", str(window.studio.workspace), "sim", "hh", "--time", "50ms", "--save"]).exit_code == 0
    run = window.json("/api/runs")[1]["runs"][0]["id"]
    assert window.ask(f"/run/{run}")[2].getheader("Content-Security-Policy")
    name = window.json("/api/remove-run", {"id": run})[1]["removed"]
    assert window.json("/api/runs")[1]["runs"] == []
    assert window.json("/api/restore-run", {"id": name})[0] == 200
    assert window.json("/api/runs")[1]["runs"][0]["id"] == run
    assert window.ask("/api/remove-run", {"id": "../scripts"})[0] in (403, 404)


def test_the_page_loads_every_part_it_is_made_of():
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    asked = set(re.findall(r'(?:src|href)="/static/([^"]+\.(?:js|css))"', page))
    here = {f.relative_to(STATIC).as_posix() for f in STATIC.rglob("*") if f.suffix in (".js", ".css")}
    assert asked <= here, asked - here
    lessons = {f for f in here if f.startswith("learn/projects/")}
    assert len(lessons) >= 12 and lessons <= asked, lessons - asked


def test_the_window_and_a_script_learn_from_the_same_pictures(window):
    import neurolab as nl

    x, y, new_x, new_y = nl.digits(8)
    assert x.shape == (3823, 64) and new_x.shape == (1797, 64) and 0 <= x.min() < x.max() <= 1
    given = window.json("/api/digits")[1]
    ink = base64.b64decode(given["ink"])
    assert given["known"] == len(x) and len(ink) == 64 * len(given["y"]) == 64 * 5620
    assert [int(c) for c in given["y"][len(x):]] == new_y.tolist()
    assert max(abs(a / 16 - b) for a, b in zip(ink[:640], x[:10].ravel())) <= 1 / 32 + 1e-9
    with pytest.raises(ValueError, match="8, 16 or 32"):
        nl.digits(9)


# -- tools of your own and packs -----------------------------------------------------------------------------


def test_run_uses_a_tool_that_is_being_written(window):
    job = window.job("/api/script", {"text": "def tool(n=2):\n    '''Twice?'''\n    return f'{n * 2}', {'Twice': n * 2}\n", "name": "twice.py"})
    assert job["state"] == "done" and len(job["saved"]) == 1
    assert window.json("/api/runs")[1]["runs"][0]["command"] == "lab tool twice"


def test_the_window_makes_tools_and_packs_and_looks_before_it_adds(window, tmp_path_factory):
    status, made = window.json("/api/packs", {"do": "new", "kind": "tool", "name": "irregular"})
    assert status == 200 and made["path"] == "tools/irregular.py"
    own = [t for t in window.json("/api/tools")[1]["tools"] if t["group"] == "Yours"]
    assert [t["id"] for t in own] == ["own/irregular"] and own[0]["commands"] == ["lab tool irregular practice/arm"] and [f["name"] for f in own[0]["form"]["fields"] if f["name"] == "fewest"]
    assert window.json("/api/packs", {"do": "new", "kind": "tool", "name": "../x"})[0] == 400
    status, pack = window.json("/api/packs", {"do": "make", "name": "My Lab", "files": ["tools/irregular.py"], "licence": "MIT"})
    assert status == 200 and pack["path"] == "my-lab.neuropack" and pack["programs"] == ["tools/irregular.py"]
    status, body, answer = window.ask("/api/packs/file?name=my-lab.neuropack")
    assert status == 200 and body[:2] == b"PK" and "attachment" in answer.getheader("Content-Disposition")
    for name in ("../my-lab.neuropack", "tools/irregular.py", "/etc/passwd", "no.neuropack"):
        assert window.ask("/api/packs/file?name=" + name)[0] == 400

    other = Window(tmp_path_factory.mktemp("other"))
    try:
        status, seen = other.raw("/api/packs/look", body)
        assert status == 200 and seen["programs"] == ["tools/irregular.py"] and seen["there"] == "" and not (other.studio.workspace / "packs").exists()
        assert "def tool" in other.json(f"/api/packs/text?token={seen['token']}&file=tools/irregular.py")[1]["text"]
        assert other.json(f"/api/packs/text?token={seen['token']}&file=../../x")[0] == other.json("/api/packs/text?token=../../x&file=pack.toml")[0] == 400
        assert other.json("/api/packs", {"do": "add", "token": seen["token"], "programs": "yes"})[1]["left_out"] == ["tools/irregular.py"]
        assert other.json("/api/packs", {"do": "add", "token": seen["token"], "programs": True})[0] == 400                  # it is there already
        assert other.json("/api/packs", {"do": "add", "token": seen["token"], "programs": True, "replace": True})[1]["left_out"] == []
        assert [p["name"] for p in other.json("/api/packs")[1]["packs"]] == ["my-lab"]
        assert other.json("/api/packs", {"do": "remove", "name": "../results"})[0] == 400 and other.json("/api/packs", {"do": "remove", "name": "my-lab"})[0] == 200
        assert other.raw("/api/packs/look", b"not a zip")[0] == 400 and not [f for f in (other.studio.jobs.scratch / "packs").iterdir() if f.stem != seen["token"]]
    finally:
        other.close()


def test_every_space_leads_to_pages_that_exist():
    """A space names its pages. Each of them is made somewhere, and every space has a start of its own."""
    spaces = (STATIC / "core" / "spaces.js").read_text(encoding="utf-8")
    code = "\n".join(p.read_text(encoding="utf-8") for p in STATIC.rglob("*.js"))
    rows = dict(re.findall(r"^    (\w+): \{ name: \"\w+\".*?pages: \[([^\]]*)\]", spaces, re.M))
    assert set(rows) == {"learn", "work", "build"}
    for space, pages in rows.items():
        for page in re.findall(r"\"(\w+)\"", pages):
            assert re.search(rf"NL\.pages\.{page} = ", code), f"{space} leads to {page}, which nobody makes"
        assert "S.start = " in (STATIC / "spaces" / f"{space}.js").read_text(encoding="utf-8")


def test_larger_text_enlarges_every_text_of_the_window(window):
    """The style sheets have plain sizes. The server hands them out so that one setting enlarges them all."""
    for name in ("studio.css", "learn/learn.css", "spaces/learn.css", "spaces/work.css", "spaces/build.css", "welcome/welcome.css"):
        status, body, _ = window.ask(f"/static/{name}")
        assert status == 200
        plain = [s for s in re.findall(r"font(?:-size)?:([^;}]*\d(?:\.\d+)?px[^;}]*)", body.decode()) if "var(--t" not in s]
        assert not plain, f"{name} has sizes that do not grow: {plain[:3]}"
