"""The public page. It only reads what the agent wrote down: it holds no key and has no way to reach Box or Claude.

  GET /                          the page (agent/site/)
  GET /api/jobs                  every file it has worked on, newest first
  GET /api/jobs/JOB?after=N      the steps of one job, for showing it while it runs
  GET /copies/JOB/NAME, /previews/JOB/NAME      a finished copy, and its picture
"""
import json, mimetypes, os, re, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
# Away from the Sprite there is nothing live to show, so the page shows the run of December 31, 2026 that is kept in the repo, and says so.
RECORDED = os.path.join(os.path.dirname(SITE), "..", "runs", "sprite1", "try", "memory")
# The same day two of those files also went through Box. The page may say so only while that log is here.
BOX_RUN = os.path.join(os.path.dirname(SITE), "..", "runs", "box1", "memory", "jobs.jsonl")
SHOW = os.environ.get("CANT_OPEN_SHOW") or ("/opt/cant-open/show" if os.path.isdir("/opt/cant-open/show") else RECORDED)
# A copy is made from a stranger's file, so only these are ever shown as themselves. The rest is sent as plain text.
SAFE = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".mp4": "video/mp4", ".webm": "video/webm",
        ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".flac": "audio/flac"}
JOB = re.compile(r"[A-Za-z0-9._-]{1,120}")


def as_text(name):
    """The start of the old file as a laptop shows it today: the same bytes read as plain text. Only when the old file sits beside the log, as it does in the recorded run."""
    path = os.path.join(SHOW, "..", "in", os.path.basename(name or "-"))
    if os.path.islink(path) or not os.path.isfile(path):
        return ""
    with open(path, "rb") as f:
        raw = f.read(4096).lstrip(b" \r\n\t")[:360]
    return " ".join("".join(c if c.isprintable() else " " for c in raw.decode("cp1252", "replace")).split())


def also_box():
    """Names in the recorded run that the agent also opened from Box, read from the Box run's own log."""
    try:
        with open(BOX_RUN, encoding="utf-8") as f:
            rows = [json.loads(l) for l in f if l.endswith("\n")]
    except FileNotFoundError:
        return []
    return sorted({r["name"] for r in rows if r.get("event") == "end" and r.get("outcome") == "rescued"})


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


def jobs():
    out = {}
    for r in read("jobs"):
        j = out.setdefault(r["job"], {"job": r["job"], "state": "working"})
        if r["event"] == "start":
            j.update(name=r["name"], at=r["at"], state="working")
        elif r["event"] == "end":
            j.update({k: r[k] for k in ("name", "outcome", "seconds", "copies", "what_it_was", "why")}, state="done")
    lessons = {l["id"]: l for l in read("lessons")}
    for j in out.values():
        t = read("trace-" + j["job"])
        first = next((s for s in t if s["kind"] == "bytes"), {})
        used, worked = lesson_that_worked(t, j.get("outcome"))
        j.update(first_bytes=first.get("first", ""), as_text=as_text(j.get("name")), bytes=next((s["bytes"] for s in t if s["kind"] == "start"), None),
                 lesson=used["learnt_from"] if worked else None, tried_lesson=used["learnt_from"] if used and not worked and j["state"] == "done" else None,
                 kind=(lessons.get(used["id"] if worked else j["job"]) or {}).get("kind", ""))
    return sorted(out.values(), key=lambda j: -j.get("at", 0))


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

    def file(self, folder, name, stranger):
        """One plain file directly inside one folder. A name with a slash never gets here as a path."""
        path = os.path.join(folder, os.path.basename(name))
        if name != os.path.basename(name) or name.startswith(".") or os.path.islink(path) or not os.path.isfile(path):
            return self.send(404, {"error": "not here"})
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
                recorded = os.path.realpath(SHOW) == os.path.realpath(RECORDED)
                return self.send(200, {"jobs": jobs(), "recorded": recorded, "also_box": also_box() if recorded else []})
            if parts[:2] == ["api", "jobs"] and len(parts) == 3 and JOB.fullmatch(parts[2]):
                after = urllib.parse.parse_qs(u.query).get("after", ["0"])[0]
                steps = [step(s) for s in read("trace-" + parts[2]) if s["n"] > (int(after) if after.isdigit() else 0)]
                return self.send(200, {"steps": steps})
            if parts[0] in ("copies", "previews") and len(parts) == 3 and JOB.fullmatch(parts[1]):
                return self.file(os.path.join(SHOW, parts[0]), f"{parts[1]}--{parts[2]}", True) if "/" not in parts[2] else self.send(404, {"error": "not here"})
            if len(parts) == 1 and os.path.isfile(os.path.join(SITE, parts[0])):
                return self.file(SITE, parts[0], False)
            if len(parts) == 1:           # a wrong address gets a page with a way home, not raw data
                with open(os.path.join(SITE, "404.html"), "rb") as f:
                    return self.send(404, f.read(), "text/html; charset=utf-8")
            self.send(404, {"error": "not here"})
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_HEAD = do_GET


def main():
    port = int(os.environ.get("PORT", "8080"))
    print(f"the page is on port {port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Page).serve_forever()
