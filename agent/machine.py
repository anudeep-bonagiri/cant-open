"""The agent's end of the line to the hands program (agent/hands.py).

The same few requests work whether the hands run next to the agent on a Sprite or on another
computer over ssh. The agent's keys and environment stay on this side of the line.
"""
import base64, json, os, select, subprocess, sys, threading, time


class MachineLost(Exception):
    """The line to the machine broke, or the machine restarted."""


class HandsError(Exception):
    """The machine is fine but refused or failed one request."""


class Machine:
    def __init__(self, argv):
        self.argv, self.p, self.buf, self.lock = argv, None, b"", threading.Lock()

    def connect(self):
        self.close()
        # Only what a program needs to start. No key can travel this way.
        env = {k: os.environ[k] for k in ("PATH", "HOME", "USER", "TMPDIR", "SSH_AUTH_SOCK") if k in os.environ}
        self.p = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        self.buf = b""
        return self.call("hello", wait=60)

    def close(self):
        if self.p:
            for step in (self.p.stdin.close, self.p.terminate):
                try:
                    step()
                except OSError:
                    pass
            try:
                self.p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
            self.p.stdout.close()
            self.p = None

    def call(self, op, wait=120, **args):
        with self.lock:
            if not self.p:
                raise MachineLost("not connected")
            try:
                self.p.stdin.write(json.dumps({"op": op, **args}).encode() + b"\n")
                self.p.stdin.flush()
                line = self._line(wait)
            except (BrokenPipeError, OSError) as e:
                raise MachineLost(str(e))
        r = json.loads(line)
        if not r.pop("ok"):
            raise HandsError(r["error"])
        return r

    def _line(self, wait):
        fd, end = self.p.stdout.fileno(), time.monotonic() + wait
        while b"\n" not in self.buf:
            left = end - time.monotonic()
            if left <= 0:
                raise MachineLost(f"no answer for {wait} seconds")
            if select.select([fd], [], [], left)[0]:
                b = os.read(fd, 1 << 20)
                if not b:
                    raise MachineLost("the line closed")
                self.buf += b
        line, self.buf = self.buf.split(b"\n", 1)
        return line

    # ---- the requests, by name ----

    def new_case(self):
        return self.call("new_case")

    def end_case(self):
        return self.call("end_case")

    def put(self, path, data: bytes):
        return self.call("put", path=path, data=base64.b64encode(data).decode(), wait=600)

    def get(self, path, offset=0, length=64 << 20):
        r = self.call("get", path=path, offset=offset, length=length, wait=600)
        return base64.b64decode(r["data"]), r["size"]

    def ls(self, path):
        return self.call("ls", path=path)["files"]

    def clear(self, path):
        return self.call("clear", path=path)

    def run(self, command, mode="work", timeout=120, env=None, keep=12000):
        return self.call("run", command=command, mode=mode, timeout=timeout, env=env or {}, keep=keep, wait=timeout + 120)

    def check(self, paths):
        return self.call("check", paths=paths, wait=400)


def on_this_computer(python=None, sudo=True):
    """The hands next to the agent, as on a Sprite. Needs root to change user and to install packages."""
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hands.py")
    return Machine((["sudo", "-n"] if sudo else []) + [python or sys.executable, "-I", "-u", here])
