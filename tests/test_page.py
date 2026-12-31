"""The public page: what it shows, and what it must not hand out."""
import http.client, json, os, threading, urllib.parse
from http.server import ThreadingHTTPServer

import pytest

from agent import page


@pytest.fixture
def get(tmp_path, monkeypatch):
    show = tmp_path / "show"
    (show / "copies").mkdir(parents=True)
    (tmp_path / "secret.txt").write_text("no")
    job = "LETTER-DOC-1234abcd"
    (show / "jobs.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"event": "start", "job": job, "file": "1", "name": "LETTER.DOC", "at": 5.0},
        {"event": "end", "job": job, "file": "1", "name": "LETTER.DOC", "outcome": "rescued", "seconds": 58.5, "dollars": 0.28, "copies": ["LETTER.pdf"], "what_it_was": "A letter.", "why": ""}]) + "\n")
    (show / f"trace-{job}.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"n": 1, "at": "x", "kind": "start", "name": "LETTER.DOC", "bytes": 6016, "at_s": 1}, {"n": 2, "at": "x", "kind": "bytes", "sha256": "0", "first": "1d 7d"},
        {"n": 3, "at": "x", "kind": "command", "why": "Reading.", "command": "ls", "purpose": "work", "exit": 0, "output": "y" * 900, "seconds": 0.1}]) + "\n{\"n\": 4, \"half")
    (show / "copies" / f"{job}--LETTER.pdf").write_bytes(b"%PDF-0123456789")
    (show / "copies" / f"{job}--evil.html").write_text("<script>alert(1)</script>")
    os.symlink(tmp_path / "secret.txt", show / "copies" / f"{job}--link.txt")
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "LETTER.DOC").write_bytes(b"\r\n  Dea\xf2 Mu\xed\x02  <b>\x00")
    monkeypatch.setattr(page, "SHOW", str(show))
    s = ThreadingHTTPServer(("127.0.0.1", 0), page.Page)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def ask(path, **headers):
        c = http.client.HTTPConnection(*s.server_address, timeout=5)
        c.request("GET", path, headers=headers)
        r = c.getresponse()
        return r.status, r.headers, r.read()
    ask.job = job
    yield ask
    s.shutdown()


def test_jobs_and_steps(get):
    j, = json.loads(get("/api/jobs")[2])["jobs"]
    assert (j["name"], j["state"], j["seconds"], j["first_bytes"], j["bytes"]) == ("LETTER.DOC", "done", 58.5, "1d 7d", 6016) and "dollars" not in j
    assert j["as_text"] == "Deaò Muí <b>"            # the old file as a laptop shows it today, with nothing that cannot be printed
    steps = json.loads(get(f"/api/jobs/{get.job}?after=1")[2])["steps"]
    assert [s["n"] for s in steps] == [2, 3] and len(steps[1]["output"]) == 400


def test_the_page_and_whether_the_run_is_a_recorded_one(get, monkeypatch):
    code, h, body = get("/")
    assert code == 200 and h["Content-Type"].startswith("text/html") and b"<button" in body
    d = json.loads(get("/api/jobs")[2])
    assert d["recorded"] is False
    monkeypatch.setattr(page, "SHOW", page.RECORDED)
    d = json.loads(get("/api/jobs")[2])
    assert d["recorded"] is True and all(os.path.isfile(os.path.join(page.RECORDED, "copies", f"{j['job']}--{c}")) for j in d["jobs"] for c in j["copies"])


def test_a_copy_and_a_part_of_it(get):
    assert get(f"/copies/{get.job}/LETTER.pdf")[2] == b"%PDF-0123456789"
    code, h, body = get(f"/copies/{get.job}/LETTER.pdf", Range="bytes=5-8")
    assert (code, body, h["Content-Range"]) == (206, b"0123", "bytes 5-8/15")


def test_a_strangers_page_is_shown_as_text(get):
    code, h, _ = get(f"/copies/{get.job}/evil.html")
    assert code == 200 and h["Content-Type"].startswith("text/plain") and h["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("path", ["/copies/{j}/..%2f..%2f..%2fsecret.txt", "/copies/{j}/link.txt", "/copies/..%2f/secret.txt", "/%2e%2e/%2e%2e/page.py", "/..%2fpage.py", "/api/jobs/..%2f..%2fsecret", "/api/nope"])
def test_nothing_outside_the_folder(get, path):
    assert get(path.format(j=get.job))[0] == 404


@pytest.mark.parametrize("path", ["/no-such-page", "/a/b/c", "/copies/nope/x.pdf", "/previews/{j}/missing.png"])
def test_a_wrong_address_is_a_page_with_a_way_home(get, path):
    code, h, body = get(path.format(j=get.job))
    assert code == 404 and h["Content-Type"].startswith("text/html") and b'<a href="/">' in body


def test_a_wrong_data_address_answers_with_data(get):
    code, h, body = get("/api/nope")
    assert code == 404 and json.loads(body) == {"error": "not here"}
    code, h, body = get("/api/nope", Accept="text/html,application/xhtml+xml")            # someone typed it into a browser
    assert code == 404 and h["Content-Type"].startswith("text/html") and b'<a href="/">' in body


@pytest.mark.parametrize("after, outcome, worked", [
    ([("recipe", 0), ("check", None), ("look", None)], "rescued", True),
    ([("recipe", 1), ("command", 0), ("recipe", 0)], "rescued", False),      # the kept recipe failed, another tool did it
    ([("recipe", 0), ("command", 0), ("recipe", 0)], "rescued", False),      # it ran, its copy was not good enough
    ([("recipe", 1), ("recipe", 0)], "rescued", False),                      # a new recipe straight after the failed one
    ([("recipe", 1)], "cannot_open", False),
    ([("recipe", 0)], "cannot_open", False),
    ([], "rescued", False)])
def test_a_kept_recipe_gets_credit_only_when_it_made_the_copy(after, outcome, worked):
    steps = [{"kind": "start"}, {"kind": "lesson", "id": "a", "learnt_from": "FIRST.DOC"}] + [{"kind": k, **({} if e is None else {"exit": e})} for k, e in after]
    used, ok = page.lesson_that_worked(steps, outcome)
    assert (used["learnt_from"], ok) == ("FIRST.DOC", worked)


def test_only_the_last_kept_recipe_counts():
    steps = [{"kind": "lesson", "learnt_from": "A"}, {"kind": "recipe", "exit": 1}, {"kind": "lesson", "learnt_from": "B"}, {"kind": "recipe", "exit": 0}]
    assert page.lesson_that_worked(steps, "rescued") == (steps[2], True)
    assert page.lesson_that_worked([{"kind": "command"}], "rescued") == (None, False)


def test_the_recorded_page_shows_only_files_the_timer_brought_in(get, monkeypatch):
    monkeypatch.setattr(page, "SHOW", page.RECORDED)
    rows = page.read("jobs")
    by_hand = {r["job"] for r in rows if r["event"] == "start" and r.get("by") != "timer"}
    shown = json.loads(get("/api/jobs")[2])["jobs"]
    assert by_hand and shown and not by_hand & {j["job"] for j in shown}
    assert all(j["by"] == "timer" and j["in_box_at"] and j["as_text"] is not None for j in shown)
    assert {j["job"] for j in shown} == {r["job"] for r in rows if r["event"] == "start"} - by_hand


def test_the_exported_page_gives_the_same_answers(get, tmp_path, monkeypatch):
    from scripts.export_page import export
    monkeypatch.setattr(page, "SHOW", page.RECORDED)
    out = tmp_path / "out"
    rows = export(str(out), "https://example.test/x/")
    assert rows and json.loads((out / "api/jobs.json").read_text()) == json.loads(get("/api/jobs")[2])
    for j in rows:
        assert json.loads((out / f"api/jobs/{j['job']}.json").read_text()) == json.loads(get(f"/api/jobs/{j['job']}")[2])
        for path in [f"copies/{j['job']}/{c}" for c in j["copies"]] + [f"previews/{j['job']}/{c}.png" for c in j["copies"]]:
            assert (out / path).read_bytes() == get("/" + path)[2]
    assert '<a href="https://example.test/x/">' in (out / "404.html").read_text() and 'content="noindex"' in (out / "index.html").read_text()


def test_the_export_never_reads_a_live_folder(get, tmp_path):
    from scripts.export_page import export
    assert "LETTER.DOC" not in [j["name"] for j in export(str(tmp_path / "out"))]            # SHOW was the made-up live folder


def test_an_odd_number_in_the_address_is_answered(get):
    for n in ("\u00b2", "-1", "", "9" * 400, "x"):
        code, _, body = get(f"/api/jobs/{get.job}?after={urllib.parse.quote(n)}")
        assert code == 200 and "steps" in json.loads(body)


def test_a_recorded_run_answers_only_for_the_files_it_lists(get, monkeypatch):
    monkeypatch.setattr(page, "SHOW", page.RECORDED)
    listed = {j["job"] for j in json.loads(get("/api/jobs")[2])["jobs"]}
    others = {r["job"] for r in page.read("jobs")} - listed
    assert others and all(get(f"/api/jobs/{j}")[0] == 404 for j in others) and all(get(f"/api/jobs/{j}")[0] == 200 for j in listed)
    assert get("/copies/NAMEADD-DOC-201b8f46/NAMEADD.pdf")[0] == 404 and get("/copies/XMAIL-DOC-a190de1c/XMAIL.pdf")[0] == 200


def test_the_time_of_a_job_that_was_started_again(get, monkeypatch):
    """PS.MR.SUN: two starts that broke off, then one that took 66 seconds. The time shown is that start's."""
    monkeypatch.setattr(page, "SHOW", page.RECORDED)
    j = next(j for j in json.loads(get("/api/jobs")[2])["jobs"] if j["name"] == "PS.MR.SUN")
    assert (j["tries"], j["seconds"]) == (3, 66) and [b["name"] for b in j["in_box"]] == ["PS.MR.SUN", "PS.MR.png", "PS.MR.SUN - note.txt"]


def test_the_plain_names_are_only_on_the_recorded_run(get, monkeypatch):
    assert not {"title", "box_said", "first"} & set(json.loads(get("/api/jobs")[2])["jobs"][0])
    monkeypatch.setattr(page, "SHOW", page.RECORDED)
    shown = json.loads(get("/api/jobs")[2])["jobs"]
    assert {j["name"] for j in shown} == set(page.by_a_person()["files"]) and all(j["title"] and j["box_said"].startswith("This preview didn't load") for j in shown)
    assert [j["name"] for j in shown if j.get("first")] == ["PS.MR.SUN"]


def test_a_clearer_still_replaces_only_its_own_picture(get, monkeypatch):
    assert get(f"/previews/{get.job}/a11v.1092530.mp4.png")[0] == 404
    monkeypatch.setattr(page, "SHOW", page.RECORDED)
    still, = os.listdir(os.path.join(page.RECORDED, "..", "posters"))
    job, name = still.split("--", 1)
    with open(os.path.join(page.RECORDED, "..", "posters", still), "rb") as f:
        assert get(f"/previews/{job}/{name}")[2] == f.read()
    with open(os.path.join(page.RECORDED, "previews", "XMAIL-DOC-a190de1c--XMAIL.pdf.png"), "rb") as f:
        assert get("/previews/XMAIL-DOC-a190de1c/XMAIL.pdf.png")[2] == f.read()
