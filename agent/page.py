"""The public page. It only reads what the agent wrote down: it holds no key and has no way to reach Box or Claude.

  GET /                          the page (agent/site/)
  GET /api/jobs                  every file it has worked on, newest first
  GET /api/jobs/JOB?after=N      the steps of one job, for showing it while it runs
  GET /copies/JOB/NAME, /previews/JOB/NAME      a finished copy, and its picture
"""
import calendar, functools, hashlib, json, mimetypes, os, re, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
# Away from the Sprite the page shows the run of December 31, 2026 that is kept in the repo, and says it is recorded:
# old files dropped in Box that the agent found and opened with nobody starting it (docs/PROOF.md, "The timer").
RECORDED = os.path.join(os.path.dirname(SITE), "..", "runs", "timer1", "memory")
SHOW = os.environ.get("CANT_OPEN_SHOW") or ("/opt/cant-open/show" if os.path.isdir("/opt/cant-open/show") else RECORDED)


LOOKS = os.environ.get("CANT_OPEN_LOOKS", "")      # set only on the Sprite (agent/serve_page.sh): the file the timer's look adds a line to every minute


def is_recorded():
    return os.path.realpath(SHOW) == os.path.realpath(RECORDED)


def by_a_person():
    """What a person added to the recorded run for this page: a plain name for each file and what Box's own preview said about it. A live log has none."""
    if not is_recorded():
        return {}
    with open(os.path.join(SHOW, "..", "page.json"), encoding="utf-8") as f:
        return json.load(f)


def last_look():
    """When the agent last looked in the Box folder, in seconds since 1970. Only the time leaves here: a line also holds the names of new files."""
    try:
        with open(LOOKS, "rb") as f:
            f.seek(max(0, os.path.getsize(LOOKS) - 4096))
            return json.loads(f.read().splitlines()[-1])["at"]
    except (OSError, IndexError, KeyError, ValueError):
        return None


# A copy is made from a stranger's file, so only these are ever shown as themselves. The rest is sent as plain text.
SAFE = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".mp4": "video/mp4", ".webm": "video/webm",
        ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".flac": "audio/flac"}
JOB = re.compile(r"[A-Za-z0-9._-]{1,120}")


def text_of(raw):
    """The start of an old file as a laptop shows it today: the same bytes read as plain text, with nothing that cannot be printed."""
    raw = raw[:4096].lstrip(b" \r\n\t")[:360]
    return " ".join("".join(c if c.isprintable() else " " for c in raw.decode("cp1252", "replace")).split())


def as_text(name, sha256=""):
    """That text for one job's old file, when the file sits beside the log, as it does in the recorded run.
    A file whose bytes are not the ones the agent wrote down for the job is not shown."""
    path = os.path.join(SHOW, "..", "in", os.path.basename(name or "-"))
    if not os.path.isfile(path) or os.path.islink(path):
        return ""
    with open(path, "rb") as f:
        raw = f.read(32 * 1024 * 1024)
    if len(sha256) == 64 and hashlib.sha256(raw).hexdigest() != sha256:
        return ""
    return text_of(raw)


def read(stream):
    try:
        with open(os.path.join(SHOW, stream + ".jsonl"), encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.endswith("\n")]        # a half-written last line waits for the next look
    except FileNotFoundError:
        return []


AGENT_WENT_ON = {"command", "web", "refused_copy", "restore", "save_point"}   # after a kept recipe, these mean it was not enough


def lesson_that_worked(steps, outcome):
    """The kept recipe this job tried last, and whether it made the copy a person gets.

    It did only when the job was rescued by that very recipe: it ran once, without an error, and the agent did
    nothing else afterwards. If it failed and the agent then found another way, or gave up, it gets no credit."""
    last = max((i for i, s in enumerate(steps) if s["kind"] == "lesson"), default=None)
    if last is None:
        return None, False
    after = steps[last + 1:]
    ran = [s for s in after if s["kind"] == "recipe"]
    return steps[last], outcome == "rescued" and len(ran) == 1 and not ran[0].get("exit") and not any(s["kind"] in AGENT_WENT_ON for s in after)


def in_box(names):
    """What Box itself said was in the folder after the recorded run, for one job: the old file, its copies and the note."""
    try:
        with open(os.path.join(SHOW, "..", "box.json"), encoding="utf-8") as f:
            there = {i["name"]: i["created_at"] for i in json.load(f)}
    except (OSError, ValueError):
        return []
    return [{"name": n, "at": there[n]} for n in names if n in there]


def jobs():
    out = {}
    for r in read("jobs"):
        j = out.setdefault(r["job"], {"job": r["job"], "state": "working"})
        if r["event"] == "start":
            j.update(name=r["name"], at=r["at"], first_at=j.get("first_at", r["at"]), by=r.get("by", ""), in_box_at=r.get("in_box_at", ""), tries=j.get("tries", 0) + 1, state="working")
        elif r["event"] == "end":
            j.update({k: r[k] for k in ("name", "outcome", "seconds", "copies", "what_it_was", "why")}, state="done")
    if is_recorded():       # the same log also holds two files from earlier that day, when a person started the agent
        out = {k: j for k, j in out.items() if j.get("by") == "timer"}
    lessons, added = {l["id"]: l for l in read("lessons")}, by_a_person()
    for j in out.values():
        t = read("trace-" + j["job"])
        first = next((s for s in t if s["kind"] == "bytes"), {})
        if is_recorded():
            j.update(added["files"].get(j.get("name"), {}), **({"first": True} if j.get("name") == added["first"] else {}))
            j["in_box"] = in_box([j.get("name"), *j.get("copies", []), f"{j.get('name')} - note.txt"])
            if j["tries"] > 1 and t and t[-1]["kind"] == "end":        # the log of that day counts from the first start, with the waits
                j["seconds"] = round(calendar.timegm(time.strptime(t[-1]["at"], "%Y-%m-%dT%H:%M:%SZ")) - j["at"])
        used, worked = lesson_that_worked(t, j.get("outcome"))
        j.update(first_bytes=first.get("first", ""), as_text=as_text(j.get("name"), first.get("sha256", "")) or first.get("text", ""), bytes=next((s["bytes"] for s in t if s["kind"] == "start"), None),
                 lesson=used["learnt_from"] if worked else None, tried_lesson=used["learnt_from"] if used and not worked and j["state"] == "done" else None,
                 kind=(lessons.get(used["id"] if worked else j["job"]) or {}).get("kind", ""))
    return sorted(out.values(), key=lambda j: -j.get("at", 0))


def picked(folder, name):
    """The folder a copy or its picture is in. For the recorded run a clearer still of a video may have been picked by hand."""
    posters = os.path.join(SHOW, "..", "posters")
    return posters if folder == "previews" and is_recorded() and os.path.isfile(os.path.join(posters, os.path.basename(name))) else os.path.join(SHOW, folder)


@functools.lru_cache(1)
def recorded_jobs():
    return frozenset(j["job"] for j in jobs())


def may_show(job):
    """The log of the recorded run also holds two files that are not on the page. Their addresses are not answered either."""
    return bool(JOB.fullmatch(job)) and (not is_recorded() or job in recorded_jobs())


def step(s):
    """What the page shows of a step: everything the agent said and did, without long outputs."""
    keep = {k: s[k] for k in ("n", "at", "kind", "seconds", "why", "command", "purpose", "exit", "tool", "asked", "ok", "problems", "name", "sees",
                              "verdict", "damage", "outcome", "copies", "note", "draft", "copy", "learnt_from") if k in s}
    if s.get("output"):
        keep["output"] = s["output"][-400:]
    if s["kind"] == "check":
        keep.pop("copies", None)
    return keep


class Page(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "cant-open", "", "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json; charset=utf-8", extra=None):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                     "Cache-Control": "no-cache", **(extra or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def not_here(self):
        """A wrong address gets a page with a way home. Under /api a program gets data, and a person's browser still gets the page."""
        if self.path.startswith("/api/") and "text/html" not in self.headers.get("Accept", ""):
            return self.send(404, {"error": "not here"})
        with open(os.path.join(SITE, "404.html"), "rb") as f:
            self.send(404, f.read(), "text/html; charset=utf-8")

    def file(self, folder, name, stranger):
        """One plain file directly inside one folder. A name with a slash never gets here as a path."""
        path = os.path.join(folder, os.path.basename(name))
        if name != os.path.basename(name) or name.startswith(".") or os.path.islink(path) or not os.path.isfile(path):
            return self.not_here()
        ext = os.path.splitext(name)[1].lower()
        if stranger:
            kind, extra = SAFE.get(ext, "text/plain; charset=utf-8"), {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; media-src 'self'; img-src 'self'"}
        else:
            kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
            kind, extra = kind + ("; charset=utf-8" if kind.startswith("text/") else ""), {"Cache-Control": "max-age=300"}
        size, code = os.path.getsize(path), 200
        lo, hi = 0, size - 1
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and any(m.groups()) and size:              # Safari plays no video without this
            lo, hi = (int(m[1]), min(int(m[2] or hi), hi)) if m[1] else (max(0, size - int(m[2])), hi)
            if lo > hi:
                return self.send(416, {"error": "out of range"}, extra={"Content-Range": f"bytes */{size}"})
            code, extra["Content-Range"] = 206, f"bytes {lo}-{hi}/{size}"
        with open(path, "rb") as f:
            f.seek(lo)
            self.send(code, f.read(hi - lo + 1), kind, {"Accept-Ranges": "bytes", **extra})

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        parts = [urllib.parse.unquote(p) for p in u.path.split("/")[1:]]
        try:
            if parts in ([""], ["index.html"]):
                return self.file(SITE, "index.html", False)
            if parts == ["api", "jobs"]:
                look = last_look() if LOOKS else None
                return self.send(200, {"jobs": jobs(), "recorded": is_recorded(), **({"seconds_since_look": max(0, round(time.time() - look))} if look else {})})
            if parts[:2] == ["api", "jobs"] and len(parts) == 3 and may_show(parts[2]):
                after = urllib.parse.parse_qs(u.query).get("after", ["0"])[0]
                steps = [step(s) for s in read("trace-" + parts[2]) if s["n"] > (int(after) if re.fullmatch(r"[0-9]{1,9}", after) else 0)]
                return self.send(200, {"steps": steps})
            if parts[0] in ("copies", "previews") and len(parts) == 3 and may_show(parts[1]):
                if "/" in parts[2]:
                    return self.not_here()
                return self.file(picked(parts[0], f"{parts[1]}--{parts[2]}"), f"{parts[1]}--{parts[2]}", True)
            if len(parts) == 1 and os.path.isfile(os.path.join(SITE, parts[0])):
                return self.file(SITE, parts[0], False)
            self.not_here()
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_HEAD = do_GET


def main():
    # On your own computer only this computer can open it. On the Sprite, PORT is set and Fly's front door has to reach it.
    host, port = ("0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"), int(os.environ.get("PORT", "8080"))
    print(f"the page is on http://{host}:{port}", flush=True)
    ThreadingHTTPServer((host, port), Page).serve_forever()
