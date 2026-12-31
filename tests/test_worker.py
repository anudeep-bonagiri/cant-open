"""The agent's own logic, with a scripted stand-in for the model and a temporary folder standing in for the machine.
Nothing here is a result: it tests the rules around the model, not whether files can be opened."""
import hashlib, json, os, shutil, subprocess, time
from types import SimpleNamespace as NS

import pytest

from agent import check
from agent.checkpoint import Checkpoint
from agent.inbox import LocalFolderInbox
from agent.memory import LocalFolderMemory
from agent.model import Budget, CapReached, Claude, DayCapReached, cost
from agent.worker import Limits, Worker, safe_name

GOOD = "dear family, " + "we are all well and the snow is deep and the dog is asleep by the fire " * 3
BAD = " ".join(w[:-1] if len(w) > 2 else w for w in GOOD.split())
ODD = b"\x1dOLD\x00\x01\x02" + bytes(range(128, 200))


class FolderMachine:
    """Stands in for the machine. Runs made-up commands from these tests only."""

    def __init__(self, top):
        self.top, self.ran = str(top), []

    def _p(self, p):
        return self.top + p

    def new_case(self):
        shutil.rmtree(self._p("/case"), ignore_errors=True)
        for d in ("in", "out", "tmp"):
            os.makedirs(self._p("/case/" + d))

    def end_case(self):
        shutil.rmtree(self._p("/case"), ignore_errors=True)

    def connect(self):
        return {}

    def put(self, path, data):
        open(self._p(path), "wb").write(data)

    def get(self, path, offset=0, length=1 << 26):
        d = open(self._p(path) if not path.startswith(self.top) else path, "rb").read()
        return d[offset:offset + length], len(d)

    def ls(self, path):
        return [{"path": path + "/" + f, "bytes": os.path.getsize(self._p(path + "/" + f))} for f in sorted(os.listdir(self._p(path)))]

    def clear(self, path):
        shutil.rmtree(self._p(path)), os.makedirs(self._p(path))

    def run(self, command, mode="work", timeout=60, env=None, keep=0):
        self.ran.append((mode, command))
        command = command.replace("/case/", self.top + "/case/")
        r = subprocess.run(["bash", "-c", command], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "IN": self.top + env["IN"], "OUT": self.top + env["OUT"]})
        return {"exit": r.returncode, "seconds": 0.1, "output": r.stdout + r.stderr, "output_bytes": 0, "stopped": None}

    def check(self, paths):
        out = self._p("/case/tmp")
        return {"copies": [{**check.check(self._p(p), out, f"c{i}"), "path": p} for i, p in enumerate(paths)]}


class Points(Checkpoint):
    def __init__(self, machine):
        self.machine, self.log = machine, []

    def save(self, comment):
        self.log.append("save")
        return f"v{len(self.log)}"

    def restore(self, id):
        self.log.append("restore " + id)
        shutil.rmtree(self.machine.top + "/case", ignore_errors=True)


class Script:
    """A model that says what the test tells it to. Each entry is a tool call, or a function of the messages."""

    def __init__(self, memory, calls, eyes="readable"):
        self.budget, self.calls, self.eyes, self.seen = Budget(memory, 1, 5), list(calls), eyes, []

    def step(self, job, system, tools, messages, container=None):
        self.seen.append(json.loads(json.dumps(messages, default=lambda o: o.__dict__)))
        name, given = self.calls.pop(0)
        self.budget.add(job, 0.01, "step")
        r = NS(content=[NS(type="tool_use", name=name, input=given, id=f"t{len(self.seen)}")], stop_reason="tool_use", container=None)
        return r, {"seconds": 0.1, "dollars": 0.01}

    def look(self, job, copy, pictures):
        return {"what_i_see": "A letter.", "verdict": self.eyes, "damage": ""}, {"seconds": 0.1, "dollars": 0.001}


def run(cmd, purpose="work"):
    return "run_command", {"command": cmd, "purpose": purpose, "why": "Trying something."}


def finish(recipe, **kw):
    return "finish", {"outcome": "copy_ready", "what_it_was": "An old letter.", "what_went_wrong": "", "not_perfect": "", "kind": "old letter", "how_to_tell": "starts with 1d", "recipe": recipe, **kw}


NO = ("finish", {"outcome": "cannot_open", "what_it_was": "Unknown.", "what_went_wrong": "No tool reads it.", "not_perfect": ""})


@pytest.fixture
def desk(tmp_path):
    (tmp_path / "inbox").mkdir()
    (tmp_path / "inbox" / "letter.old").write_bytes(ODD)

    def make(calls, eyes="readable", limits=None):
        mem = LocalFolderMemory(str(tmp_path / "memory"))
        m = FolderMachine(tmp_path / "machine")
        w = Worker(m, Points(m), LocalFolderInbox(str(tmp_path / "inbox")), mem, Script(mem, calls, eyes), limits)
        w.box = tmp_path / "inbox"
        return w
    return make


def untouched(w):
    return hashlib.sha256((w.box / "letter.old").read_bytes()).digest() == hashlib.sha256(ODD).digest()


def test_a_good_copy_is_delivered_with_a_note_and_a_lesson(desk):
    w = desk([finish(f'echo "{GOOD}" > "$OUT/x.txt"')])
    end, = w.once()
    assert end["outcome"] == "rescued" and sorted(os.listdir(w.box)) == ["letter.old", "letter.old - note.txt", "letter.txt"]
    note = (w.box / "letter.old - note.txt").read_text()
    assert "What it was\nAn old letter." in note and "How long it took" in note and untouched(w)
    assert w.memory.read("lessons")[0]["kind"] == "old letter"
    assert w.once() == []               # nothing is done twice, and our own files are left alone


def test_exit_code_zero_is_not_proof(desk):
    w = desk([finish("true"), finish(f'echo "{BAD}" > "$OUT/x.txt"'), finish(': > "$OUT/x.txt"')])
    end, = w.once()
    assert end["outcome"] == "cannot_open" and sorted(os.listdir(w.box)) == ["letter.old", "letter.old - note.txt"]
    told = json.dumps(w.model.seen)
    assert "left nothing in $OUT" in told and "words are not right" in told
    assert w.memory.read("lessons") == [] and "I could not open this" in (w.box / "letter.old - note.txt").read_text()


@pytest.mark.parametrize("eyes", ["damaged", "unsure"])
def test_the_look_can_only_say_no(desk, eyes):
    w = desk([finish(f'echo "{GOOD}" > "$OUT/x.txt"')] * 3, eyes=eyes)
    assert w.once()[0]["outcome"] == "cannot_open"


def test_a_good_look_cannot_save_a_copy_that_fails_the_checks(desk):
    w = desk([finish(f'echo "{BAD}" > "$OUT/x.txt"')] * 3, eyes="readable")
    assert w.once()[0]["outcome"] == "cannot_open"


def test_a_recipe_that_makes_something_else_than_the_draft_is_sent_back_once(desk, tmp_path):
    """Seen on the Sprite: the draft had two pages, the recipe made three, and the note said two."""
    from PIL import Image, ImageDraw
    def pdf(n):
        pages = []
        for i in range(n):
            im = Image.new("RGB", (600, 800), "white")
            ImageDraw.Draw(im).text((60, 60 + 40 * i), "A letter to the family about the holidays\n" * 12, fill="black", font_size=20)
            pages.append(im)
        pages[0].save(tmp_path / f"{n}.pdf", save_all=True, append_images=pages[1:])
        return tmp_path / f"{n}.pdf"
    two, three = pdf(2), pdf(3)
    w = desk([run(f"cp {two} /case/tmp/x.pdf"), ("look_at_output", {"path": "/case/tmp/x.pdf"}), finish(f'cp {three} "$OUT/x.pdf"'), finish(f'cp {three} "$OUT/x.pdf"', not_perfect="It has three pages now.")])
    end, = w.once()
    assert end["outcome"] == "rescued" and "with 3 pages, but the last draft you looked at had 2" in json.dumps(w.model.seen)
    assert "It has three pages now." in (w.box / "letter.old - note.txt").read_text()
    # The page asks for the picture by the name the person gets (letter.pdf), not by the draft's name (x.pdf).
    job = end["job"]
    assert os.listdir(tmp_path / "memory" / "copies") == [f"{job}--letter.pdf"] and os.listdir(tmp_path / "memory" / "previews") == [f"{job}--letter.pdf.png"]


def test_second_file_of_a_kind_uses_the_lesson(desk):
    w = desk([finish(f'echo "{GOOD}" > "$OUT/x.txt"'), ("use_lesson", {"lesson": "PLACEHOLDER", "what_it_was": "Another old letter."})])
    w.once()
    (w.box / "second.old").write_bytes(ODD + b"2")
    w.model.calls[0][1]["lesson"] = w.memory.read("lessons")[0]["id"]
    end, = w.once()
    assert end["outcome"] == "rescued" and (w.box / "second.txt").exists()
    assert "old letter" in w.model.seen[-1][0]["content"]


def test_it_asks_to_stay_awake_before_every_file_not_once_for_all(desk):
    w = desk([finish(f'echo "{GOOD}" > "$OUT/x.txt"'), NO])
    (w.box / "other.old").write_bytes(ODD[::-1])
    asked = []
    w.before_each = lambda: asked.append(1)
    assert len(w.once()) == 2 and len(asked) == 2


def test_save_point_before_each_install_and_life_after_a_restore(desk):
    w = desk([run("echo installing", "install"), run("echo more", "install"), ("restore_save_point", {"why": "The tool broke things."}),
              run("echo again", "install"), finish(f'echo "{GOOD}" > "$OUT/x.txt"')])
    end, = w.once()
    assert end["outcome"] == "rescued" and w.checkpoint.log == ["save", "save", "restore v2"]
    after = w.model.seen[3]
    assert len(after) == 1 and "(undone) install: echo more" in after[0]["content"] and "- install: echo installing" in after[0]["content"]
    assert w.memory.read("lessons")[0]["installs"] == ["echo installing", "echo again"]


def test_a_job_cut_off_by_a_real_restart_is_picked_up_from_memory(desk):
    w = desk([run("echo installing", "install"), ("restore_save_point", {"why": "Broken."})])
    w.checkpoint.restore = lambda id: (_ for _ in ()).throw(SystemExit("the Sprite stopped"))
    with pytest.raises(SystemExit):
        w.once()
    w2 = desk([finish(f'echo "{GOOD}" > "$OUT/x.txt"')])       # a new program with nothing but Memory
    end, = w2.once()
    assert end["outcome"] == "rescued" and "already working on this file" in w2.model.seen[0][0]["content"]


def test_a_job_that_keeps_breaking_off_ends_with_an_honest_no(desk):
    w = desk([])                                                # the script is empty, so every try breaks off
    for _ in range(5):
        assert w.once() == []
    assert w.once()[0]["outcome"] == "cannot_open"


def test_a_name_that_is_taken_is_never_replaced(desk):
    w = desk([finish(f'echo "{GOOD}" > "$OUT/x.txt"')])
    for n in ("letter.txt", "letter.old.txt"):                  # open as they are, and are somebody's
        (w.box / n).write_text(GOOD)
    ends = {e["name"]: e for e in w.once()}
    assert ends["letter.old"]["copies"] == ["letter.old (2).txt"] and ends["letter.txt"]["outcome"] == ends["letter.old.txt"]["outcome"] == "already_opens"
    assert (w.box / "letter.txt").read_text() == (w.box / "letter.old.txt").read_text() == GOOD


def test_off_limits_places_are_refused(desk):
    w = desk([run("curl http://sprite.internal/v1/gateway/list", "install"), run("ls /opt/cant-open"), NO])
    w.once()
    assert w.machine.ran == [] and "off limits" in json.dumps(w.model.seen[1])


def test_turn_limit_ends_in_an_honest_no(desk):
    w = desk([run("echo thinking")] * 10, limits=Limits(turns=4))
    assert w.once()[0]["outcome"] == "cannot_open"


def test_bad_tool_input_is_sent_back_not_run(desk):
    w = desk([("run_command", {"command": "echo hi"}), ("run_command", {"command": 5, "purpose": "work", "why": ""}), ("nonsense", {}), NO])
    w.once()
    assert w.machine.ran == [] and "purpose is missing" in json.dumps(w.model.seen[1])


def test_names_from_strangers_are_made_safe():
    assert safe_name("../../etc/passwd") == ".._.._etc_passwd" and "\n" not in safe_name("a\nb") and len(safe_name("x" * 900)) < 180


# ---- money ----

def usage(i=0, o=0, w=0, r=0, web=0):
    return NS(input_tokens=i, output_tokens=o, cache_creation_input_tokens=w, cache_read_input_tokens=r, server_tool_use=NS(web_search_requests=web))


def test_cost_is_counted_from_the_usage():
    assert cost("claude-opus-5-6", usage(1_000_000, 100_000, 10_000, 1_000_000, 2)) == pytest.approx(4 + 2 + 0.05 + 0.2 + 0.02)


def test_caps_stop_the_next_call(tmp_path):
    sent = []

    class Messages:
        def create(self, **kw):
            sent.append(kw["max_tokens"])
            return NS(model="claude-opus-5-6", usage=usage(o=8000), stop_reason="end_turn", content=[])

    b = Budget(LocalFolderMemory(str(tmp_path)), per_file=0.35, per_day=0.5)
    c = Claude(b, client=NS(beta=NS(messages=Messages())))
    c.step("a", [], [], []), c.step("a", [], [], [])
    with pytest.raises(CapReached):
        c.step("a", [], [], [])                                 # the file's cap
    c.step("b", [], [], [])
    with pytest.raises(CapReached):
        c.step("c", [], [], [])                                 # the day's cap, although this file has spent nothing
    assert sent[0] == 12000 and sent[1] < 10000                 # an answer can never be longer than the money left
    assert Budget(LocalFolderMemory(str(tmp_path)), 0.35, 0.5).spent() == pytest.approx(b.spent())     # survives a restart


def test_a_model_without_a_known_price_is_refused(tmp_path):
    with pytest.raises(ValueError):
        Claude(Budget(LocalFolderMemory(str(tmp_path))), model="claude-something-new", client=NS())


def test_when_todays_money_is_used_the_other_files_wait_for_tomorrow(desk):
    """A box of old disks is more than one day's money. A file the agent never really tried must not get "I could not open this"."""
    w = desk([])
    (w.box / "second.old").write_bytes(ODD + b"2")
    w.model.budget.per_day = 0.02
    w.memory.append("spend", {"day": time.strftime("%Y-%m-%d", time.gmtime()), "job": "earlier", "dollars": 0.02, "what": "step"})
    assert w.once() == [] and not w.memory.read("jobs") and len(w.pending()) == 2 and sorted(os.listdir(w.box)) == ["letter.old", "second.old"]
    w.model.budget.per_day = 5                                                  # the next day
    w.model.calls = [finish(f'echo "{GOOD}" > "$OUT/x.txt"')] * 2
    assert [e["outcome"] for e in w.once()] == ["rescued", "rescued"] and w.pending() == []


def test_a_job_cut_off_by_the_days_money_goes_on_the_next_day(desk):
    w = desk([])

    def used_up(*a, **k):
        raise DayCapReached("today's money is used")
    step, w.model.step = w.model.step, used_up
    for _ in range(8):                                                          # more looks than the number of starts that ends a job
        assert w.once() == []
    assert [i.name for i in w.pending()] == ["letter.old"]
    w.model.step, w.model.calls = step, [finish(f'echo "{GOOD}" > "$OUT/x.txt"')]
    assert w.once()[0]["outcome"] == "rescued"


def test_files_that_differ_only_in_their_ending_keep_it(desk):
    """On an old disk the ending is often part of the name: SMITH.MOM and SMITH.DAD are two letters."""
    w = desk([finish(f'echo "{GOOD}" > "$OUT/x.txt"')] * 3)
    os.remove(w.box / "letter.old")
    for n in ("SMITH.MOM", "SMITH.DAD", "XMAIL.DOC"):
        (w.box / n).write_bytes(ODD + n.encode())
    assert sorted(c for e in w.once() for c in e["copies"]) == ["SMITH.DAD.txt", "SMITH.MOM.txt", "XMAIL.txt"]
