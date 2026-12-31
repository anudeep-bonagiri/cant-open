"""What must outlive the machine's disk: the job log, the trace, the lessons and the money spent.

Restoring a Sprite checkpoint wipes everything written since that checkpoint and restarts the Sprite.
So these records go through this interface, and flush() is always called before a restore.
"""
import json, os, re, threading, time


class Memory:
    """Named lists of records. Only ever added to."""

    def append(self, stream: str, record: dict) -> None:
        raise NotImplementedError

    def read(self, stream: str) -> list:
        raise NotImplementedError

    def flush(self) -> None:
        """Returns only when every record is stored somewhere a restore cannot reach."""
        raise NotImplementedError


def _safe(stream):
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", stream):
        raise ValueError("bad name for a list: " + stream)
    return stream


class LocalFolderMemory(Memory):
    """FOR TESTS. A folder on the computer the agent's own loop runs on, which is not the test machine."""

    def __init__(self, folder):
        self.folder, self.lock = folder, threading.Lock()
        os.makedirs(folder, exist_ok=True)

    def _path(self, stream):
        return os.path.join(self.folder, _safe(stream) + ".jsonl")

    def append(self, stream, record):
        with self.lock, open(self._path(stream), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read(self, stream):
        try:
            with open(self._path(stream), encoding="utf-8") as f:
                return [json.loads(l) for l in f if l.strip()]
        except FileNotFoundError:
            return []

    def flush(self):
        pass


class BoxMemory(Memory):
    """First run against Box on 2026-12-31: two jobs, their traces, lessons and spend (docs/PROOF.md).

    Each list is one .jsonl file in a folder of its own in Box. Records are kept in memory and on flush()
    each changed list is uploaded as a new version of its file. The Box connector page says comments are not
    among the things it forwards, so the log is a file and not a comment.
    """

    def __init__(self, box, folder_id, folder=None):
        """folder is a copy on this computer that the page reads, so it can show a job while it runs. Box stays the
        real one: a restore wipes the copy, and the next start writes it again from Box as lists are read."""
        self.box, self.folder_id, self.folder = box, folder_id, folder
        if folder:
            os.makedirs(folder, exist_ok=True)
        self.ids = {i["name"]: i["id"] for i in box.list_folder(folder_id) if i["type"] == "file"}
        self.data, self.dirty = {}, set()

    def _load(self, stream):
        name = _safe(stream) + ".jsonl"
        if stream not in self.data:
            raw = self.box.download(self.ids[name]) if name in self.ids else b""
            self.data[stream] = [json.loads(l) for l in raw.decode("utf-8").splitlines() if l.strip()]
            self._mirror(stream, "w", self.data[stream])
        return self.data[stream]

    def _mirror(self, stream, mode, records):
        if self.folder:
            with open(os.path.join(self.folder, _safe(stream) + ".jsonl"), mode, encoding="utf-8") as f:
                f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in records)

    def append(self, stream, record):
        self._load(stream).append(record)
        self._mirror(stream, "a", [record])
        self.dirty.add(stream)

    def read(self, stream):
        return list(self._load(stream))

    def flush(self):
        for stream in sorted(self.dirty):
            name = stream + ".jsonl"
            raw = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in self.data[stream]).encode()
            if name in self.ids:
                self.box.upload_version(self.ids[name], name, raw)
            else:
                self.ids[name] = self.box.upload(self.folder_id, name, raw)["id"]
            self.dirty.discard(stream)


class Trace:
    """Every step of one job, in order, with the command, its exit code and the seconds it took."""

    def __init__(self, memory, job):
        self.memory, self.job, self.stream = memory, job, "trace-" + job
        self.n = max((r["n"] for r in memory.read(self.stream)), default=0)

    def add(self, kind, **facts):
        self.n += 1
        r = {"n": self.n, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": kind, **facts}
        self.memory.append(self.stream, r)
        return r

    def steps(self):
        return self.memory.read(self.stream)
