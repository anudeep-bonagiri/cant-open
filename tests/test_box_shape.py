"""The Box and Sprite code against a small server written from their docs. This catches our own slips.
It is NOT proof that either works against the real service: that has never been run."""
import http.server, json, os, re, threading, urllib.error

import pytest

from agent.box_setup import setup
from agent.checkpoint import SpriteCheckpoint
from agent.inbox import Box, BoxInbox
from agent.memory import BoxMemory
from agent.worker import Worker
from tests.test_worker import GOOD, ODD, FolderMachine, Points, Script, finish


class FakeBox(http.server.BaseHTTPRequestHandler):
    files, folders, up = {}, {}, "/upload/api/2.0"     # what follows /upload is our guess: see Box in agent/inbox.py

    def _send(self, code, body=b"", **headers):
        self.send_response(code)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass

    def do_GET(self):
        assert "Authorization" not in self.headers          # the gateway adds the credential, we never do
        if m := re.fullmatch(r"/gw/2\.0/folders/(\d+)/items\?fields=id,type,name,size&limit=1000&offset=(\d+)", self.path):
            e = [{"type": "file", "id": i, "name": f["name"], "size": len(f["data"])} for i, f in self.files.items() if f["parent"] == m[1]]
            at = int(m[2])
            return self._send(200, json.dumps({"total_count": len(e), "entries": e[at:at + 2]}).encode())       # small pages on purpose
        if m := re.fullmatch(r"/gw/2\.0/files/(\d+)/content", self.path):
            return self._send(302, Location=f"/dl/{m[1]}")  # as Box does
        if m := re.fullmatch(r"/dl/(\d+)", self.path):
            return self._send(200, self.files[m[1]]["data"])
        self._send(404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/gw/2.0/folders":
            a = json.loads(body)
            for i, f in self.folders.items():
                if f == (a["parent"]["id"], a["name"]):
                    return self._send(409, json.dumps({"code": "item_name_in_use", "context_info": {"conflicts": [{"type": "folder", "id": i}]}}).encode())
            i = str(500 + len(self.folders))
            self.folders[i] = (a["parent"]["id"], a["name"])
            return self._send(201, json.dumps({"type": "folder", "id": i}).encode())
        if not self.path.startswith("/gw" + self.up + "/"):
            return self._send(404)
        b = re.search("boundary=(.+)", self.headers["Content-Type"])[1].encode()
        parts = body.split(b"--" + b)[1:-1]
        names = [re.search(rb'name="(\w+)"', p)[1] for p in parts]
        if names != [b"attributes", b"file"]:
            return self._send(400, b'{"code":"metadata_after_file_contents"}')
        a, data = json.loads(parts[0].split(b"\r\n\r\n", 1)[1]), parts[1].split(b"\r\n\r\n", 1)[1][:-2]
        if m := re.fullmatch(r"/files/(\d+)/content", self.path[len("/gw" + self.up):]):
            self.files[m[1]]["data"] = data
            i = m[1]
        elif self.path == "/gw" + self.up + "/files/content":
            if any(f["name"].lower() == a["name"].lower() and f["parent"] == a["parent"]["id"] for f in self.files.values()):
                return self._send(409, b'{"code":"item_name_in_use"}')
            i = str(100 + len(self.files))
            self.files[i] = {"name": a["name"], "parent": a["parent"]["id"], "data": data}
        else:
            return self._send(404)
        self._send(201, json.dumps({"entries": [{"id": i, "name": self.files[i]["name"]}]}).encode())


@pytest.fixture
def box():
    FakeBox.folders, FakeBox.up = {}, "/upload/api/2.0"
    FakeBox.files = {"1": {"name": "letter.ws", "parent": "7", "data": bytes(range(256))}, "2": {"name": "a.pdf", "parent": "7", "data": b"x"}, "3": {"name": "b", "parent": "7", "data": b"y"}}
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeBox)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield Box(f"http://127.0.0.1:{s.server_port}/gw")
    s.shutdown(), s.server_close()


def test_list_download_and_upload_beside(box):
    inbox = BoxInbox(box, "7")
    items = inbox.list()
    assert [i.name for i in items] == ["letter.ws", "a.pdf", "b"] and inbox.fetch(items[0]) == bytes(range(256))
    new = inbox.put_beside(items[0], "A.pdf", b"%PDF \r\n--x\r\n")           # the name is taken, in another case
    assert new.name == "A (2).pdf" and FakeBox.files[new.id]["data"] == b"%PDF \r\n--x\r\n" and FakeBox.files["2"]["data"] == b"x"


def test_a_file_too_large_for_the_connector_is_refused_before_sending(box):
    with pytest.raises(ValueError, match="32 MB"):
        box.upload("7", "big.mp4", b"0" * (Box.MAX_UPLOAD + 1))


def test_memory_is_there_after_the_disk_is_gone(box):
    m = BoxMemory(box, "9")
    m.append("jobs", {"event": "start", "file": "1"}), m.flush()
    m.append("jobs", {"event": "end", "file": "1"}), m.append("lessons", {"id": "é"}), m.flush()
    again = BoxMemory(box, "9")
    assert [r["event"] for r in again.read("jobs")] == ["start", "end"] and again.read("lessons") == [{"id": "é"}] and again.read("spend") == []
    assert sum(f["name"] == "jobs.jsonl" for f in FakeBox.files.values()) == 1


def test_reading_the_id_of_a_save_point():
    f = SpriteCheckpoint.find_id
    assert f('{"type":"info"}\n{"type":"complete","id":"v3"}\n') == "v3" and f("Created checkpoint v12\n") == "v12" and f("done") is None


@pytest.mark.parametrize("up", Box.UPLOAD_PATHS)
def test_the_upload_address_is_found_on_the_first_upload_and_kept(box, up):
    FakeBox.up = up
    assert box.upload("7", "new.txt", b"hello")["name"] == "new.txt" and box.upload_api == up
    with pytest.raises(urllib.error.HTTPError, match="409"):
        box.upload("7", "new.txt", b"again")
    again = Box(box.base)
    with pytest.raises(urllib.error.HTTPError, match="409"):          # a taken name is an answer from Box too
        again.upload("7", "new.txt", b"again")
    assert again.upload_api == up


def test_an_upload_address_that_is_given_is_the_only_one_tried(box):
    with pytest.raises(urllib.error.HTTPError, match="404"):
        Box(box.base, upload_api="/api/2.0").upload("7", "new.txt", b"hello")


def test_setting_up_twice_makes_two_folders_once_and_adds_no_file_twice(box, tmp_path):
    (tmp_path / "OLD.DOC").write_bytes(ODD)
    first = setup(box, [str(tmp_path / "OLD.DOC")])
    assert first == {"BOX_INBOX_FOLDER": "500", "BOX_LOG_FOLDER": "501", "BOX_API": "/2.0", "BOX_UPLOAD_API": "/upload/api/2.0"}
    again = setup(Box(box.base), [str(tmp_path / "OLD.DOC")])
    assert (again["BOX_INBOX_FOLDER"], again["BOX_LOG_FOLDER"]) == ("500", "501") and len(FakeBox.folders) == 2
    assert [f["data"] for f in FakeBox.files.values() if f["parent"] == "500"] == [ODD]


def test_a_whole_job_leaves_in_box_what_checks_core_looks_for(box, tmp_path):
    """The same names checks/core.sh reads: the original, its copy and its note in one folder, jobs.jsonl and the trace in the other."""
    FakeBox.files = {"1": {"name": "letter.old", "parent": "7", "data": ODD}}
    m, mem = FolderMachine(tmp_path / "machine"), BoxMemory(box, "9", str(tmp_path / "show"))
    w = Worker(m, Points(m), BoxInbox(box, "7"), mem, Script(mem, [finish(f'echo "{GOOD}" > "$OUT/x.txt"')]))
    end, = w.once()
    files = {i["name"]: i for i in box.list_folder("7")}
    logs = {i["name"]: i["id"] for i in box.list_folder("9")}
    assert end["outcome"] == "rescued" and sorted(files) == ["letter.old", "letter.old - note.txt", "letter.txt"]
    last = [r for r in map(json.loads, box.download(logs["jobs.jsonl"]).decode().splitlines()) if r["event"] == "end"][-1]
    assert last["name"] == "letter.old" and last["copies"] == ["letter.txt"] and f"trace-{last['job']}.jsonl" in logs
    assert box.download(files["letter.old"]["id"]) == ODD and GOOD in box.download(files["letter.txt"]["id"]).decode()
    assert len(box.download(files["letter.old - note.txt"]["id"]).split()) >= 8
    assert set(logs) <= set(os.listdir(tmp_path / "show"))           # the page's copy on the disk holds every list that is in Box
    assert Worker(m, Points(m), BoxInbox(box, "7"), BoxMemory(box, "9"), None).pending() == []      # a fresh start does nothing twice
