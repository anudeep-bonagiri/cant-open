"""The Box and Sprite code against a small server written from their docs. This catches our own slips.
It is NOT proof that either works against the real service: that has never been run."""
import http.server, json, re, threading, urllib.error

import pytest

from agent.checkpoint import SpriteCheckpoint
from agent.inbox import Box, BoxInbox
from agent.memory import BoxMemory


class FakeBox(http.server.BaseHTTPRequestHandler):
    files, log = {}, []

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
        b = re.search("boundary=(.+)", self.headers["Content-Type"])[1].encode()
        parts = body.split(b"--" + b)[1:-1]
        names = [re.search(rb'name="(\w+)"', p)[1] for p in parts]
        if names != [b"attributes", b"file"]:
            return self._send(400, b'{"code":"metadata_after_file_contents"}')
        a, data = json.loads(parts[0].split(b"\r\n\r\n", 1)[1]), parts[1].split(b"\r\n\r\n", 1)[1][:-2]
        if m := re.fullmatch(r"/gw/api/2\.0/files/(\d+)/content", self.path):
            self.files[m[1]]["data"] = data
            i = m[1]
        elif self.path == "/gw/api/2.0/files/content":
            if any(f["name"].lower() == a["name"].lower() and f["parent"] == a["parent"]["id"] for f in self.files.values()):
                return self._send(409, b'{"code":"item_name_in_use"}')
            i = str(100 + len(self.files))
            self.files[i] = {"name": a["name"], "parent": a["parent"]["id"], "data": data}
        else:
            return self._send(404)
        self._send(201, json.dumps({"entries": [{"id": i, "name": self.files[i]["name"]}]}).encode())


@pytest.fixture
def box():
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
