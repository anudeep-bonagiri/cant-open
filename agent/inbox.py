"""Where files come in and copies go out.

There is no way here to delete, rename or overwrite anything: the interface does not have one.
"""
import json, os, uuid, urllib.error, urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    size: int
    added: str = ""      # when it was put there, in the service's own words


class Inbox:
    def list(self) -> list[Item]:
        raise NotImplementedError

    def fetch(self, item: Item) -> bytes:
        raise NotImplementedError

    def put_beside(self, item: Item, name: str, data: bytes) -> Item:
        """Adds a new file next to the original. If the name is taken, a number is added."""
        raise NotImplementedError


def numbered(name, n):
    stem, ext = os.path.splitext(name)
    return name if n == 1 else f"{stem} ({n}){ext}"


class LocalFolderInbox(Inbox):
    """FOR TESTS. A plain folder standing in for a Box folder."""

    def __init__(self, folder):
        self.folder = os.path.realpath(folder)

    def list(self):
        return [Item(e.name, e.name, e.stat().st_size) for e in sorted(os.scandir(self.folder), key=lambda e: e.name)
                if e.is_file(follow_symlinks=False) and not e.name.startswith(".")]

    def fetch(self, item):
        with open(os.path.join(self.folder, os.path.basename(item.id)), "rb") as f:
            return f.read()

    def put_beside(self, item, name, data):
        name = os.path.basename(name.replace("\\", "/")) or "copy"
        for n in range(1, 1000):
            p = os.path.join(self.folder, numbered(name, n))
            try:
                with open(p, "xb") as f:        # x: fails if the name exists, so nothing is ever replaced
                    f.write(data)
                return Item(os.path.basename(p), os.path.basename(p), len(data))
            except FileExistsError:
                continue
        raise RuntimeError("no free name for " + name)


class Box:
    """The few Box calls we need, through a Sprites connector, so no Box key is on the Sprite.

    base_url is what `sprite-env connectors find box` prints as connector.gateway_base_url. First run against Box
    on 2026-12-31. What that run showed: the Box API (https://developer.box.com/reference/) is under /2.0, and
    uploads go to /upload/files/content, as the connection's own usage notes on the Sprite say
    (`curl 'http://sprite.internal/v1/gateway/list?provider=box'`). /upload/2.0 and /upload/api/2.0 answer
    403 "endpoint is not supported by the Box connector".

    The same notes: uploads up to 50 MiB, no chunked uploads, downloads up to 64 MiB per response, no deletion.
    Sprites 2 also limits a connector request to 32 MB (https://docs.fly.io/sprites/sprites-2/overview.md), so
    that is the limit used.
    """
    MAX_UPLOAD = 31 * 1000 * 1000

    def __init__(self, base_url, api="/2.0", upload_api="/upload"):
        self.base, self.api, self.upload_api = base_url.rstrip("/"), api, upload_api or "/upload"

    def _call(self, method, path, body=None, headers=None, timeout=120):
        q = urllib.request.Request(self.base + path, body, headers or {}, method=method)
        with urllib.request.urlopen(q, timeout=timeout) as r:     # follows Box's 302 to the download address
            return r.read()

    def list_folder(self, folder_id):
        out, offset = [], 0
        while True:
            d = json.loads(self._call("GET", f"{self.api}/folders/{int(folder_id)}/items?fields=id,type,name,size,created_at&limit=1000&offset={offset}"))
            out += d["entries"]
            offset += len(d["entries"])
            if not d["entries"] or offset >= d.get("total_count", 0):
                return out

    def download(self, file_id):
        return self._call("GET", f"{self.api}/files/{int(file_id)}/content", timeout=600)

    def _upload(self, path, attributes, name, data):
        if len(data) > self.MAX_UPLOAD:
            raise ValueError(f"{name} is {len(data) / 1e6:.0f} MB and the connector carries at most 32 MB in one request")
        b = "cantopen" + uuid.uuid4().hex
        name = name.replace('"', "'").replace("\r", " ").replace("\n", " ")
        body = (f'--{b}\r\nContent-Disposition: form-data; name="attributes"\r\n\r\n{json.dumps(attributes)}\r\n'     # must come first
                f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode() \
            + data + f"\r\n--{b}--\r\n".encode()
        return json.loads(self._call("POST", self.upload_api + path, body, {"Content-Type": "multipart/form-data; boundary=" + b}, 600))["entries"][0]

    def upload(self, folder_id, name, data):
        return self._upload("/files/content", {"name": name, "parent": {"id": str(folder_id)}}, name, data)

    def make_folder(self, parent_id, name):
        """The id of a folder with this name in the parent. If it is already there, that one's id."""
        try:
            return json.loads(self._call("POST", self.api + "/folders", json.dumps({"name": name, "parent": {"id": str(parent_id)}}).encode(),
                                         {"Content-Type": "application/json"}))["id"]
        except urllib.error.HTTPError as e:
            if e.code != 409:
                raise
            c = json.loads(e.read())["context_info"]["conflicts"]
            return (c[0] if isinstance(c, list) else c)["id"]

    def upload_version(self, file_id, name, data):
        """Only for the agent's own log files. Never called for a file from the inbox."""
        return self._upload(f"/files/{int(file_id)}/content", {"name": name}, name, data)


class BoxInbox(Inbox):
    """One Box folder. First run against Box on 2026-12-31 (docs/PROOF.md). Box is not asked to call us: a timer on the Sprite looks every minute (scripts/timer.sh)."""

    def __init__(self, box, folder_id):
        self.box, self.folder_id = box, folder_id

    def list(self):
        return [Item(i["id"], i["name"], i.get("size") or 0, i.get("created_at") or "") for i in self.box.list_folder(self.folder_id) if i["type"] == "file"]

    def fetch(self, item):
        return self.box.download(item.id)

    def put_beside(self, item, name, data):
        for n in range(1, 1000):
            try:
                r = self.box.upload(self.folder_id, numbered(name, n), data)
                return Item(r["id"], r["name"], len(data))
            except urllib.error.HTTPError as e:
                if e.code != 409:               # 409 is Box's answer when the name is taken
                    raise
        raise RuntimeError("no free name for " + name)
