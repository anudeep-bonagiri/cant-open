"""The agent: takes one file at a time from the inbox and ends every job with a checked copy or an honest no."""
import hashlib, json, os, re, time

from .machine import HandsError, MachineLost
from .memory import Trace
from .model import CapReached, DayCapReached, ModelStopped
from .prompt import RULES, TOOLS, bad_input

CASE, OUT = "/case", "/case/out"
OFF_LIMITS = re.compile(r"sprite\.internal|sprites\.dev|sprite-env|/opt/cant-open|/\.fly\b|/\.sprite\b")
NOTE_END = " - note.txt"


class Restarted(Exception):
    """The machine was put back. The job goes on from what Memory holds, as it would after a real Sprite restart."""


class Limits:
    def __init__(self, turns=40, minutes=20, failed_checks=3, restores=2, copies=12, original=60 << 20, copy=31_000_000, tries=3):
        self.turns, self.minutes, self.failed_checks, self.restores = turns, minutes, failed_checks, restores
        self.copies, self.original, self.copy, self.tries = copies, original, copy, tries


def safe_name(name):
    name = re.sub(r"[\x00-\x1f\x7f/\\]", "_", name).strip() or "file"
    return name if len(name.encode()) <= 180 else name[:60] + "~" + name[-60:]


def job_id(item):
    return re.sub(r"[^A-Za-z0-9]+", "-", item.name).strip("-")[:40] + "-" + hashlib.sha256(f"{item.id}|{item.size}".encode()).hexdigest()[:8]


def hexdump(data, start=0):
    return "\n".join(f"{start + i:08x}  {data[i:i + 16].hex(' '):<47}  " + "".join(chr(b) if 32 <= b < 127 else "." for b in data[i:i + 16])
                     for i in range(0, len(data), 16))


def clock(seconds):
    s = int(round(seconds))
    return f"{s} seconds" if s < 60 else f"{s // 60} min {s % 60} s"


class Worker:
    def __init__(self, machine, checkpoint, inbox, memory, model, limits=None, say=lambda text: None, by=""):
        self.by = by        # what started this look: "timer" or "hand"
        self.before_each = lambda: None     # on a Sprite: ask to stay awake again, so a whole box of files does not outlast one request
        self.machine, self.checkpoint, self.inbox, self.memory, self.model = machine, checkpoint, inbox, memory, model
        self.limits, self.say = limits or Limits(), say

    # ---- which files, and picking up after a restart ----

    def pending(self):
        """Files with no finished job, leaving out everything the agent itself put there."""
        skip = {r["file"] for r in self.memory.read("jobs") if r["event"] in ("end", "added")}
        return [i for i in self.inbox.list() if i.id not in skip and not i.name.endswith(NOTE_END)]

    def once(self):
        """One look at the inbox. A job that breaks off stays open and is picked up again at the next look.
        When today's money is used, the files that are left wait for tomorrow and get no note."""
        ends = []
        for i in self.pending():
            if not self.model.budget.open_today():
                self.say("Today's money is used. The files that are left wait for tomorrow.")
                break
            try:
                self.before_each()
                ends.append(self.handle(i))
            except DayCapReached as e:
                self.memory.append("jobs", {"event": "waits", "job": job_id(i), "file": i.id, "why": str(e), "at": time.time()})
                self.memory.flush()
                self.say(f"{i.name}: {e}, I go on tomorrow.")
                break
            except Exception as e:
                self.memory.append("jobs", {"event": "broke_off", "job": job_id(i), "file": i.id, "why": f"{type(e).__name__}: {str(e)[:300]}", "at": time.time()})
                self.memory.flush()
                self.say(f"{i.name}: broke off, I will try again. {type(e).__name__}")
        return ends

    def handle(self, item):
        job = job_id(item)
        trace = Trace(self.memory, job)
        self.memory.append("jobs", {"event": "start", "job": job, "file": item.id, "name": item.name, "at": time.time(),
                                    **({"by": self.by} if self.by else {}), **({"in_box_at": item.added} if item.added else {})})
        if not trace.n:
            trace.add("start", name=item.name, bytes=item.size, at_s=time.time())
        while True:
            try:
                return self._job(item, job, trace)
            except Restarted:
                trace = Trace(self.memory, job)     # nothing is carried over in the program: Memory is all there is
            except MachineLost as e:
                trace.add("machine_lost", why=str(e)[:300])
                if sum(s["kind"] == "machine_lost" for s in trace.steps()) > 3:
                    raise
                self.machine.connect()

    # ---- one job ----

    def _job(self, item, job, trace):
        steps = trace.steps()
        self.job, self.item, self.trace = job, item, trace
        log = [r["event"] for r in self.memory.read("jobs") if r["file"] == item.id]
        starts = log.count("start") - log.count("waits")        # waiting for tomorrow's money is not a try that failed
        # The time a job took is the time spent on it: this start, and the steps of any start before it. Not a night in between.
        self.began, self.earlier = time.time(), sum(s.get("seconds", 0) for s in steps)
        if starts > self.limits.tries + self.limits.restores:
            return self._end("cannot_open", why=f"I started on this {starts - 1} times and was cut off each time, so I stopped.")
        original = self.inbox.fetch(item)
        if len(original) > self.limits.original:
            return self._end("cannot_open", why=f"It is larger than {self.limits.original >> 20} MB, which is the most I take.")
        if not original:
            return self._end("cannot_open", why="The file is empty. There is nothing in it to read.")
        self.path = f"{CASE}/in/{safe_name(item.name)}"
        self.env = {"IN": self.path, "OUT": OUT}
        self.machine.new_case()
        self.machine.put(self.path, original)
        if not any(s["kind"] == "bytes" for s in steps):
            from .page import text_of      # what a laptop shows for the file today, kept so the page can show it beside the copy
            trace.add("bytes", sha256=hashlib.sha256(original).hexdigest(), first=original[:32].hex(" "), text=text_of(original))
            already = self.machine.check([self.path]).get("copies", [{}])[0]
            if already.get("ok") and (already["type"] != "text" or (already.get("words") or {}).get("verdict") == "good"):
                return self._end("already_opens", why=f"This file already opens as it is ({already['type']}), so I left it alone.")
        try:
            return self._think(original, steps)
        except DayCapReached:
            raise
        except CapReached as e:
            return self._end("cannot_open", why=f"I stopped before I had a copy I trust: {e}.")
        except ModelStopped as e:
            return self._end("cannot_open", why=f"I stopped before I had a copy I trust: {e}.")

    def _first_message(self, original, steps):
        lessons = {}
        for l in self.memory.read("lessons"):
            lessons[l["id"]] = l
        text = [f"The file: name {json.dumps(self.item.name)}, {len(original)} bytes. First bytes:", hexdump(original[:192])]
        if len(original) > 512:
            text += ["Last bytes:", hexdump(original[-48:], len(original) - 48)]
        if lessons:
            text.append("Kinds of file you have already learnt on this computer. If this file is one of them, call use_lesson straight away. If it is not, ignore them.")
            text += [json.dumps({k: l[k] for k in ("id", "kind", "how_to_tell")}, ensure_ascii=False) for l in lessons.values()]
        else:
            text.append("You have not learnt any kinds of file on this computer yet.")
        story = self._story(steps)
        if story:
            text.append("You were already working on this file when the computer was restarted. The scratch folder is empty again. What you did so far:\n" + story)
        return "\n".join(text)

    @staticmethod
    def _story(steps):
        out, undone_from = [], None
        for s in steps:
            if s["kind"] == "restore":
                undone_from = s["to_step"]
        for s in steps:
            gone = undone_from is not None and s["n"] >= undone_from
            if s["kind"] == "command":
                out.append(f"- {'(undone) ' if gone and s['purpose'] == 'install' else ''}{s['purpose']}: {s['command'][:600]}\n  exit {s['exit']}: {s['output'][-300:].strip()}")
            elif s["kind"] == "restore":
                out.append(f"- you went back to the save point before the last install, because: {s['why']}")
            elif s["kind"] == "check" and not s["ok"]:
                out.append(f"- a copy was refused: {'; '.join(s['problems'])[:400]}")
        return "\n".join(out)

    def _think(self, original, steps):
        messages = [{"role": "user", "content": self._first_message(original, steps)}]
        self.save_id = next((s["id"] for s in reversed(steps) if s["kind"] == "save_point"), None)
        turns, quiet, container, warned = sum(s["kind"] == "model" for s in steps), 0, None, False
        while True:
            # Time spent working, not the clock: a computer that sleeps in the middle of a job must not use it up.
            used = sum(s.get("seconds", 0) for s in self.trace.steps()) / 60
            if turns >= self.limits.turns or used >= self.limits.minutes:
                return self._end("cannot_open", why=f"I did not get a copy I trust within my limits ({self.limits.turns} rounds, {self.limits.minutes} minutes).")
            turns += 1
            r, facts = self.model.step(self.job, RULES, TOOLS, messages, container)
            container = getattr(getattr(r, "container", None), "id", None) or container
            self.trace.add("model", **facts)
            self._trace_web(r)
            if r.stop_reason in ("refusal", "max_tokens", "model_context_window_exceeded"):
                raise ModelStopped(f"the model stopped early ({r.stop_reason})")
            messages.append({"role": "assistant", "content": r.content})
            if r.stop_reason == "pause_turn":
                continue
            calls = [b for b in r.content if b.type == "tool_use"]
            if not calls:
                quiet += 1
                if quiet > 2:
                    raise ModelStopped("the model stopped without handing anything in")
                messages.append({"role": "user", "content": "Go on with the tools, or end the job with finish."})
                continue
            results = []
            for c in calls:
                answer, bad = self._do(c.name, c.input)
                if isinstance(answer, dict):        # the job has ended
                    return answer
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": answer, **({"is_error": True} if bad else {})})
            messages.append({"role": "user", "content": results})
            if not warned and (turns >= self.limits.turns * 0.75 or used >= self.limits.minutes * 0.75
                               or self.model.budget.left(self.job) < self.model.budget.per_file * 0.25):
                warned = True
                messages.append({"role": "system", "content": "This app received the following while you were working. Three quarters of the time or money for this file is used. "
                                 "Hand in the best recipe you can prove now, or finish with cannot_open."})

    # ---- the tools ----

    def _do(self, name, given):
        """Returns (answer for the model, is it an error). A dict as the answer means the job is over."""
        tool = next((t for t in TOOLS if t["name"] == name and "input_schema" in t), None)
        wrong = bad_input(tool, given) if tool else "there is no such tool"
        if wrong:
            return wrong, True
        try:
            return getattr(self, "_do_" + name)(**given)
        except HandsError as e:
            self.trace.add("error", tool=name, why=str(e)[:300])
            return str(e)[:600], True

    def _do_run_command(self, command, purpose, why, timeout_seconds=180):
        if OFF_LIMITS.search(command):
            self.trace.add("refused", command=command[:500], why="it names a place that is off limits")
            return "Refused: that command names a place that is off limits.", True
        self.say(why)
        if purpose == "install":
            self._save_point(why)
        r = self.machine.run(command, purpose, max(1, min(timeout_seconds, 600)), self.env, keep=6000)
        self.trace.add("command", purpose=purpose, why=why, command=command, exit=r["exit"], seconds=r["seconds"],
                       output=r["output"][-2500:], output_bytes=r["output_bytes"], stopped=r["stopped"])
        return f"exit code {r['exit']}, {r['seconds']} seconds" + (f", {r['stopped']}" if r["stopped"] else "") + "\n" + (r["output"] or "(no output)"), False

    def _save_point(self, comment):
        last = next((s for s in reversed(self.trace.steps()) if s["kind"] in ("save_point", "restore") or (s["kind"] == "command" and s["purpose"] == "install")), None)
        if last and last["kind"] == "restore":
            return                      # nothing has been installed since we went back to it
        t0 = time.monotonic()
        self.memory.flush()
        self.save_id = self.checkpoint.save("before: " + comment)
        self.trace.add("save_point", id=self.save_id, seconds=round(time.monotonic() - t0, 2))

    def _do_restore_save_point(self, why):
        steps = self.trace.steps()
        if not self.save_id:
            return "There is no save point yet: nothing has been installed for this file.", True
        if sum(s["kind"] == "restore" for s in steps) >= self.limits.restores:
            return "You have gone back as often as allowed for one file. Go on from here.", True
        self.say("Going back to the save point. " + why)
        point = next(s["n"] for s in reversed(steps) if s["kind"] == "save_point")
        t0 = time.monotonic()
        # Written and flushed first: on a Sprite the next line stops this program.
        self.trace.add("restore", why=why, id=self.save_id, to_step=point)
        self.memory.flush()
        self.checkpoint.restore(self.save_id)
        self.trace.add("restored", id=self.save_id, seconds=round(time.monotonic() - t0, 2))
        raise Restarted

    def _do_look_at_file(self, path, offset=0, length=512, show="hex"):
        path = os.path.normpath(self.path if path == "$IN" else path.replace("$TOOLS", "/tools").replace("$OUT", OUT))
        if not path.startswith(("/case/", "/tools/")):
            return "Only files under /case or $TOOLS can be shown.", True
        offset, length = max(0, offset), max(1, min(length, 4096))
        data, size = self.machine.get(path, offset, length)
        self.trace.add("look_at_file", path=path, offset=offset, length=length)
        return f"{size} bytes in all\n" + (hexdump(data, offset) if show == "hex" else re.sub(r"[^\x09\x0a\x20-\x7e\u00a0-\uffff]", ".", data.decode("utf-8", "replace"))), False

    def _pictures(self, copy):
        return [self.machine.get(p)[0] for p in copy["previews"]]

    def _do_look_at_output(self, path):
        import base64
        path = os.path.normpath(path.replace("$OUT", OUT))
        if not path.startswith(CASE + "/"):
            return "Only files under /case can be opened here.", True
        t0 = time.monotonic()
        d = self.machine.check([path])
        if d.get("error"):
            return d["error"], True
        c = d["copies"][0]
        self.trace.add("look_at_output", path=path, facts=c["facts"], problems=c["problems"], seconds=round(time.monotonic() - t0, 2))
        text = json.dumps({"measured": c["facts"], "words": (c["words"] or {}).get("why"), "problems": c["problems"]}, ensure_ascii=False)
        if c.get("text"):
            text += "\nText in it:\n" + c["text"][:1200]
        pics = [] if c.get("type") == "text" else self._pictures(c)
        return [{"type": "text", "text": text}] + [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(p).decode()}} for p in pics], False

    # ---- handing in: the only way a job can end as "rescued" ----

    def _try_recipe(self, recipe):
        """Runs a recipe in an empty folder and judges what it made. Returns (copies, seen, problems)."""
        self.machine.clear(OUT)
        self.machine.clear(CASE + "/tmp")
        self.machine.put(CASE + "/recipe.sh", recipe.encode())
        if OFF_LIMITS.search(recipe):
            return [], [], ["the recipe names a place that is off limits"]
        r = self.machine.run(f"bash {CASE}/recipe.sh", "work", 600, self.env, keep=3000)
        self.trace.add("recipe", exit=r["exit"], seconds=r["seconds"], output=r["output"][-1000:], stopped=r["stopped"])
        files = self.machine.ls(OUT)
        if not files:
            return [], [], [f"the recipe left nothing in $OUT (exit code {r['exit']}). Its output ended with: {r['output'][-800:]}"]
        if len(files) > self.limits.copies:
            return [], [], [f"the recipe left {len(files)} files in $OUT. At most {self.limits.copies}: leave out scratch files, or put pages together"]
        big = [f["path"] for f in files if f["bytes"] > self.limits.copy]
        if big:
            return [], [], [f"larger than {self.limits.copy // 1_000_000} MB, too large to send back: {', '.join(big)}"]
        t0 = time.monotonic()
        d = self.machine.check([f["path"] for f in files])
        if d.get("error"):
            return [], [], [d["error"]]
        problems = [f"{os.path.basename(c['path'])}: {p}" for c in d["copies"] for p in c["problems"]]
        self.trace.add("check", ok=not problems, problems=problems, seconds=round(time.monotonic() - t0, 2),
                       copies=[{"name": os.path.basename(c["path"]), "type": c.get("type"), "bytes": c.get("bytes"), "facts": c["facts"], "words": c["words"]} for c in d["copies"]])
        if problems:
            return [], [], problems
        seen = []
        for c in sorted(d["copies"], key=lambda c: -c["bytes"])[:4]:
            eyes, facts = self.model.look(self.job, c, self._pictures(c))
            name = os.path.basename(c["path"])
            self.trace.add("look", name=name, sees=eyes["what_i_see"], verdict=eyes["verdict"], damage=eyes["damage"], seconds=facts["seconds"], dollars=facts["dollars"])
            seen.append({"name": name, **eyes})
            if eyes["verdict"] != "readable":
                problems.append(f"{name}: someone who looked at it says it is {eyes['verdict']}. They see: {eyes['what_i_see']} {eyes['damage']}")
        return ([], seen, problems) if problems else (d["copies"], seen, [])

    def _do_use_lesson(self, lesson, what_it_was):
        l = next((x for x in reversed(self.memory.read("lessons")) if x["id"] == lesson), None)
        if not l:
            return "There is no lesson with that id.", True
        self.say(f"I have seen this kind before: {l['kind']}.")
        self.trace.add("lesson", id=lesson, learnt_from=l["learnt_from"], why=f"I have seen this kind before: {l['kind']}.")
        copies, seen, problems = self._try_recipe(l["recipe"])
        if problems:
            return "The recipe did not give a good copy this time: " + "; ".join(problems)[:1500] + "\nThe recipe was:\n" + l["recipe"] \
                + "\nIt was learnt after these installs, which may be gone if this is a new computer:\n" + "\n".join(l["installs"])[:2000], True
        return self._rescued(copies, seen, {"what_it_was": what_it_was, "what_went_wrong": "", "not_perfect": "", "installed": "nothing new, the tools were already here"}), False

    def _do_finish(self, outcome, what_it_was, what_went_wrong, not_perfect, installed="", recipe="", kind="", how_to_tell=""):
        if outcome == "cannot_open":
            return self._end("cannot_open", why=what_went_wrong, what=what_it_was, installed=installed), False
        if not (recipe.strip() and kind.strip() and how_to_tell.strip()):
            return "copy_ready also needs recipe, kind and how_to_tell.", True
        copies, seen, problems = self._try_recipe(recipe)
        if problems:
            failed = sum(s["kind"] == "refused_copy" for s in self.trace.steps()) + 1
            self.trace.add("refused_copy", problems=problems)
            if failed >= self.limits.failed_checks:
                return self._end("cannot_open", what=what_it_was, installed=installed,
                                 why=f"I made a copy {failed} times and it did not pass my own check. The last reason: {problems[0][:400]}"), False
            return f"Not accepted ({failed} of {self.limits.failed_checks} tries used):\n- " + "\n- ".join(p[:900] for p in problems), True
        changed = self._not_the_draft(copies)
        if changed:
            return changed, True
        end = self._rescued(copies, seen, {"what_it_was": what_it_was, "what_went_wrong": what_went_wrong, "not_perfect": not_perfect, "installed": installed})
        steps = self.trace.steps()
        undone = {s["to_step"] for s in steps if s["kind"] == "restore"}
        installs = [s["command"] for s in steps if s["kind"] == "command" and s["purpose"] == "install" and s["exit"] == 0
                    and not any(p <= s["n"] < next(r["n"] for r in steps if r["kind"] == "restore" and r["to_step"] == p) for p in undone)]
        self.memory.append("lessons", {"id": self.job, "kind": kind[:120], "how_to_tell": how_to_tell[:600], "recipe": recipe, "installs": installs,
                                       "learnt_from": self.item.name, "at": time.time()})
        self.memory.flush()
        return end, False

    def _not_the_draft(self, copies):
        """The model writes its note about a draft it looked at, but the recipe makes the copy a person gets. If the two
        have a different number of pages, the note would describe something else. Said once, then the model decides."""
        steps = self.trace.steps()
        looked = next((s for s in reversed(steps) if s["kind"] == "look_at_output" and "pages" in s["facts"]), None)
        if not looked or any(s["kind"] == "not_the_draft" for s in steps):
            return None
        for c in copies:
            if c["facts"].get("pages", looked["facts"]["pages"]) != looked["facts"]["pages"]:
                self.trace.add("not_the_draft", draft=looked["facts"]["pages"], copy=c["facts"]["pages"])
                return (f"Your recipe made {os.path.basename(c['path'])} with {c['facts']['pages']} pages, but the last draft you looked at had {looked['facts']['pages']}. "
                        "The copy passed the checks. Either fix the recipe so it makes that draft, or keep it and hand in again with a note that is true of this copy.")
        return None

    # ---- endings ----

    def _rescued(self, copies, seen, words):
        names, stem = [], os.path.splitext(self.item.name)[0]
        if any(os.path.splitext(i.name)[0].lower() == stem.lower() for i in self.inbox.list() if i.id != self.item.id):
            stem = self.item.name       # SMITH.MOM and SMITH.DAD: the ending is what tells them apart, so the copy keeps it
        for c in copies:
            data, _ = self.machine.get(c["path"])
            own = os.path.basename(c["path"])
            name = stem + os.path.splitext(own)[1].lower() if len(copies) == 1 else own if own.lower().startswith(stem.lower()) else f"{stem} - {own}"
            names.append(self._add(name, data))
            self._keep("copies", names[-1], data)
        for c, name in list(zip(copies, names))[:4]:        # the picture goes by the name the person gets, which is where the page looks
            for p in c["previews"][:1]:
                self._keep("previews", name + ".png", self.machine.get(p)[0])
        return self._end("rescued", copies=names, seen=seen, what=words["what_it_was"], went_wrong=words["what_went_wrong"],
                         not_perfect=words["not_perfect"], installed=words["installed"])

    def _keep(self, kind, name, data):
        """For the page. A copy and its picture stay on this computer next to the trace."""
        folder = getattr(self.memory, "folder", None)
        if folder:
            os.makedirs(os.path.join(folder, kind), exist_ok=True)
            with open(os.path.join(folder, kind, f"{self.job}--{safe_name(name)}"), "wb") as f:
                f.write(data)

    def _add(self, name, data):
        new = self.inbox.put_beside(self.item, safe_name(name), data)
        self.memory.append("jobs", {"event": "added", "job": self.job, "file": new.id, "name": new.name})
        return new.name

    def _end(self, outcome, why="", what="", installed="", went_wrong="", not_perfect="", copies=(), seen=()):
        seconds = round(self.earlier + time.time() - self.began, 1)
        n = [self.item.name, ""]
        if what:
            n += ["What it was", what, ""]
        if outcome == "rescued":
            n += ["What I made", ", ".join(copies), ""]
            n += ["What I saw when I looked at it", seen[0]["what_i_see"], ""]
            flaws = " ".join(x for x in [not_perfect, seen[0]["damage"]] if x and x.strip())
            if flaws:
                n += ["What is not perfect", flaws, ""]
        elif outcome == "cannot_open":
            n += ["I could not open this", why, ""]
        else:
            n += ["Nothing to do", why, ""]
        if installed:
            n += ["What I installed", installed, ""]
        if went_wrong:
            n += ["What went wrong on the way", went_wrong, ""]
        n += ["How long it took", clock(seconds), "", "Your original file was not changed.", ""]
        note = "\n".join(n)
        if outcome != "already_opens":
            self._add(self.item.name + NOTE_END, note.encode("utf-8"))
        money = round(self.model.budget.spent(self.job), 4)
        end = {"event": "end", "job": self.job, "file": self.item.id, "name": self.item.name, "outcome": outcome, "seconds": seconds, "dollars": money,
               "copies": list(copies), "what_it_was": what, "why": why}
        self.trace.add("end", outcome=outcome, copies=list(copies), seconds=seconds, dollars=money, note=note)
        self.memory.append("jobs", end)
        self.memory.flush()
        try:
            self.machine.end_case()
        except (HandsError, MachineLost):
            pass
        self.say({"rescued": "Done: " + ", ".join(copies), "cannot_open": "I could not open this. " + why}.get(outcome, why))
        return end

    def _trace_web(self, r):
        for b in r.content:
            if b.type == "server_tool_use" and b.name in ("web_search", "web_fetch"):
                self.trace.add("web", tool=b.name, asked=(b.input or {}).get("query") or (b.input or {}).get("url") or "")
