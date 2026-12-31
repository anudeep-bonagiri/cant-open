#!/usr/bin/env python3
"""The hands: a small program that runs on the machine where strange files are opened.

It takes one JSON request per line on stdin and answers with one JSON line on stdout.
It holds no key, knows nothing about the model, and uses only Python's standard library,
so it can be started over ssh, or next to the agent on the same Sprite.

Two ways to run a command, and they never mix:
  install   root, internet on. The strange file is not on the disk while this runs.
  work      a plain user, internet off. The strange file is there, the tools are read-only.
"""
import argparse, base64, ctypes, io, json, os, platform, resource, select, shutil, signal, struct, subprocess, sys, tarfile, time

CASE = "/case"
TOOLS = "/tools"
READER_UID = 61000
MB = 1024 * 1024
CASE_LIMIT = 1500 * MB
LINUX = sys.platform.startswith("linux")


# ---- cutting the internet for one process, without needing root or namespaces ----

def _bpf(code, k, jt=0, jf=0):
    return struct.pack("HBBI", code, jt, jf, k)


def no_internet():
    """A seccomp filter: this process and its children can open local sockets only."""
    LD, JEQ, JGE, RET = 0x20, 0x15, 0x35, 0x06
    ALLOW, KILL, DENY = 0x7FFF0000, 0x80000000, 0x00050000 | 13
    arch, sock, x32 = {"x86_64": (0xC000003E, 41, True), "aarch64": (0xC00000B7, 198, False)}[platform.machine()]
    prog = [
        _bpf(LD, 4), _bpf(JEQ, arch, 1, 0), _bpf(RET, KILL),
        _bpf(LD, 0),
        _bpf(JGE, 0xFFFFFFFE, 0, 1), _bpf(RET, ALLOW),  # -1 and -2 are no call at all; proot uses them to skip one
        _bpf(JGE, 0x40000000 if x32 else 0xFFFFFFFF, 0, 1), _bpf(RET, KILL),    # the other way to number calls on x86
        _bpf(JEQ, 425, 0, 1), _bpf(RET, DENY),          # io_uring can open sockets too
        _bpf(JEQ, sock, 1, 0), _bpf(RET, ALLOW),
        _bpf(LD, 16), _bpf(JEQ, 1, 1, 0), _bpf(RET, DENY),  # 1 is AF_UNIX
        _bpf(RET, ALLOW),
    ]
    raw = b"".join(prog)
    buf = ctypes.create_string_buffer(raw, len(raw))
    fprog = ctypes.create_string_buffer(struct.pack("HxxxxxxP", len(prog), ctypes.addressof(buf)), 16)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(22, 2, ctypes.byref(fprog), 0, 0):
        raise OSError(ctypes.get_errno(), "could not cut the internet for this command")


def hide_the_host():
    """Gives this process its own empty network, and empty folders where the machine keeps its control sockets.

    A Sprite answers on /.sprite/api.sock, which every user may open, and that socket leads to the connectors.
    Cutting the internet does not cover it, because it is a local socket. Needs root. Stops the command if it fails.
    """
    libc = ctypes.CDLL(None, use_errno=True)
    NEWNS, NEWIPC, NEWNET, REC, PRIVATE = 0x00020000, 0x08000000, 0x40000000, 0x4000, 0x40000
    if libc.unshare(NEWNS | NEWIPC | NEWNET) or libc.mount(b"none", b"/", None, ctypes.c_ulong(REC | PRIVATE), None):
        raise OSError(ctypes.get_errno(), "could not separate this command from the machine")
    for d in ("/.sprite", "/.fly", "/run"):
        if os.path.isdir(d) and libc.mount(b"tmpfs", d.encode(), b"tmpfs", ctypes.c_ulong(0), b"size=1m,mode=755"):
            raise OSError(ctypes.get_errno(), "could not hide " + d)


class Hands:
    def __init__(self, root="/", proot=None, snapshots=None, checker=None):
        self.root = os.path.realpath(root)
        self.proot = proot          # test rig only: gives commands a /proc when the root is a folder
        self.snapshots = snapshots  # test rig only: where local save points are kept
        self.checker = checker or ["/opt/cant-open/venv/bin/python", "/opt/cant-open/agent/check.py"]
        if LINUX:                   # leftovers of a command become our children, so we can end them
            ctypes.CDLL(None).prctl(36, 1, 0, 0, 0)

    def real(self, path):
        """The place on the real disk for a path as the commands see it. Refuses to leave the root."""
        p = os.path.normpath(os.path.join(self.root, path.lstrip("/")))
        inside = os.path.realpath(os.path.dirname(p))
        top = self.root if not os.path.normpath(path).startswith(CASE + "/") else self.root.rstrip("/") + CASE
        if inside != top and not inside.startswith(top.rstrip("/") + "/"):
            raise ValueError("that path leads outside")   # for example a link a hostile file left behind
        return os.path.join(inside, os.path.basename(p))

    # ---- requests ----

    def hello(self):
        name = ""
        try:
            name = [l.split("=", 1)[1].strip().strip('"') for l in open(self.real("/etc/os-release")) if l.startswith("PRETTY_NAME")][0]
        except Exception:
            pass
        return {"os": name, "machine": platform.machine(), "cpus": os.cpu_count(), "root": os.getuid() == 0,
                "case": os.path.isdir(self.real(CASE))}

    def new_case(self):
        self._drop_case()
        for d in ("", "/in", "/out", "/tmp"):
            os.makedirs(self.real(CASE + d), exist_ok=True)
        os.makedirs(self.real(TOOLS), exist_ok=True)
        for d in ("/out", "/tmp"):      # only these two can be written to by the plain user
            os.chown(self.real(CASE + d), READER_UID, READER_UID)
        return {}

    def end_case(self):
        self._drop_case()
        return {}

    def put(self, path, data):
        p = self.real(path)
        with open(p, "wb") as f:
            f.write(base64.b64decode(data))
        os.chmod(p, 0o444)
        return {"bytes": os.path.getsize(p)}

    def get(self, path, offset=0, length=64 * MB):
        p = self.real(path)
        if os.path.islink(p) or not os.path.isfile(p):
            raise ValueError("not a plain file: " + path)
        with open(p, "rb") as f:
            f.seek(offset)
            data = f.read(min(length, 64 * MB))
        return {"size": os.path.getsize(p), "data": base64.b64encode(data).decode()}

    def ls(self, path):
        top, out = self.real(path), []
        for d, dirs, files in os.walk(top):
            for f in sorted(files):
                p = os.path.join(d, f)
                if not os.path.islink(p):
                    out.append({"path": os.path.join(path, os.path.relpath(p, top)), "bytes": os.path.getsize(p)})
                if len(out) >= 500:
                    return {"files": out}
        return {"files": out}

    def clear(self, path):
        """Empties a folder inside the case. Nothing outside the case can be named here."""
        if not os.path.normpath(path).startswith(CASE + "/") or os.path.normpath(path) == CASE + "/in":
            raise ValueError("only a folder of the case can be emptied")
        p = self.real(path)
        shutil.rmtree(p, ignore_errors=True)
        os.makedirs(p)
        os.chown(p, READER_UID, READER_UID)
        return {}

    def run(self, command, mode="work", timeout=120, env=None, keep=12000):
        if mode not in ("work", "install"):
            raise ValueError("mode is work or install")
        held = self._hide_case() if mode == "install" else None
        try:
            r = self._run(["/bin/bash", "-c", command], mode, min(int(timeout), 900), env or {}, keep)
        finally:
            if held is not None:
                self._show_case(held)
        if mode == "work":
            used = sum(f.stat(follow_symlinks=False).st_size for f in self._scan(self.real(CASE)))
            if used > CASE_LIMIT:
                self.clear(CASE + "/out"), self.clear(CASE + "/tmp")
                r["output"] += f"\n[the work folder grew past {CASE_LIMIT // MB} MB, so its output was emptied]"
                r["exit"] = r["exit"] or 1
        return r

    def check(self, paths, timeout=180):
        """Runs our own checker on finished copies, as the plain user with the internet off."""
        r = self._run(self.checker + paths, "work", timeout, {}, 4 * MB, use_proot=False)
        lines = [l for l in r["output"].splitlines() if l.startswith('{"check"')]
        if not lines:
            return {"error": f"the checker did not finish (exit {r['exit']}): {r['output'][-600:]}"}
        return json.loads(lines[-1])

    # ---- local save points: a test stand-in for Sprite checkpoints ----

    SKIP = ["--exclude=/dev", "--exclude=/proc", "--exclude=/sys", "--exclude=/case", "--exclude=/opt/cant-open"]

    def snapshot(self, id):
        if not self.snapshots:
            raise ValueError("local save points are switched off")
        dst, args = os.path.join(self.snapshots, id), []
        last = os.path.join(self.snapshots, "last")
        shutil.rmtree(dst, ignore_errors=True)
        if os.path.exists(last):
            args = ["--link-dest=" + os.path.realpath(last)]
        held = self._hide_case()
        try:
            subprocess.run(["rsync", "-a", *args, *self.SKIP, self.root + "/", dst + "/"], check=True, capture_output=True)
        finally:
            self._show_case(held)
        if os.path.islink(last):
            os.unlink(last)
        os.symlink(dst, last)
        return {"id": id}

    def restore(self, id):
        src = os.path.join(self.snapshots or "", id)
        if not self.snapshots or not os.path.isdir(src):
            raise ValueError("no such save point")
        self._drop_case()           # a real restore wipes it too
        subprocess.run(["rsync", "-a", "--delete", *self.SKIP, src + "/", self.root + "/"], check=True, capture_output=True)
        return {"id": id}

    # ---- how a command is really run ----

    def _scan(self, top):
        for e in os.scandir(top):
            if e.is_dir(follow_symlinks=False):
                yield from self._scan(e.path)
            else:
                yield e

    def _drop_case(self):
        shutil.rmtree(self.real(CASE), ignore_errors=True)

    def _hide_case(self):
        """Takes the case folder off the disk and keeps it in memory."""
        p = self.real(CASE)
        if not os.path.isdir(p):
            return b""
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as t:
            t.add(p, arcname="case", filter=lambda m: m if m.isfile() or m.isdir() else None)
        shutil.rmtree(p)
        return buf.getvalue()

    def _show_case(self, held):
        self._drop_case()
        if held:
            with tarfile.open(fileobj=io.BytesIO(held)) as t:
                t.extractall(self.root, filter=lambda m, d: m, numeric_owner=True)

    def _run(self, argv, mode, timeout, env, keep, use_proot=True):
        base = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:" + TOOLS + "/bin", "LANG": "C.UTF-8",
                "LC_ALL": "C.UTF-8", "TOOLS": TOOLS, "MAKEFLAGS": f"-j{os.cpu_count() or 1}"}
        if mode == "install":
            base.update(HOME="/root", DEBIAN_FRONTEND="noninteractive")
            home = TOOLS
        else:
            base.update(HOME=CASE + "/tmp", TMPDIR=CASE + "/tmp", IN=CASE + "/in", OUT=CASE + "/out")
            home = CASE + "/tmp"
        base.update(env)            # only what the agent's own code passes: IN and OUT
        proot = self.proot if use_proot else None
        if proot:
            argv = [proot, "-r", self.root, "-b", "/proc", "-b", "/sys", "-w", home, *argv]
        root = self.root

        def child():
            if root != "/" and not proot:
                os.chroot(root)
            os.chdir(home if not proot else "/")
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            if mode == "work":
                if LINUX and root == "/":       # on the test rig the root is a folder with no control sockets in it
                    hide_the_host()
                resource.setrlimit(resource.RLIMIT_FSIZE, (1000 * MB, 1000 * MB))
                resource.setrlimit(resource.RLIMIT_CPU, (timeout * 4, timeout * 4 + 5))
                resource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))
                resource.setrlimit(resource.RLIMIT_NPROC, (512, 512))
                os.setgroups([])
                os.setresgid(READER_UID, READER_UID, READER_UID)
                os.setresuid(READER_UID, READER_UID, READER_UID)
                no_internet()
            os.umask(0o022)

        t0 = time.monotonic()
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             env=base, start_new_session=True, preexec_fn=child)
        head, tail, total, why = bytearray(), bytearray(), 0, None
        fd, half = p.stdout.fileno(), keep // 2
        while True:
            left = timeout - (time.monotonic() - t0)
            if left <= 0:
                why = f"stopped after {timeout} seconds"
                break
            ready, _, _ = select.select([fd], [], [], min(left, 0.5))
            if ready:
                b = os.read(fd, 65536)
                if not b:
                    break
                total += len(b)
                room = half - len(head)
                if room > 0:
                    head += b[:room]
                    b = b[room:]
                tail = (tail + b)[-half:]
            elif p.poll() is not None:
                break               # the command ended but something it started still holds the pipe
        if why:
            self._kill(p.pid)
        try:
            code = p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._kill(p.pid)
            code = p.wait()
        p.stdout.close()
        self._end_leftovers()
        cut = total - len(head) - len(tail)
        text = head.decode("utf-8", "replace") + (f"\n[... {cut} bytes left out ...]\n" if cut > 0 else "") + tail.decode("utf-8", "replace")
        return {"exit": code, "seconds": round(time.monotonic() - t0, 2), "output": text, "output_bytes": total, "stopped": why}

    @staticmethod
    def _kill(pid):
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    @staticmethod
    def _end_leftovers():
        """Ends anything a command left running, by pid, so nothing from an install is alive when the file is back."""
        if not LINUX:
            return
        me = os.getpid()
        for _ in range(50):
            kids = []
            for d in os.listdir("/proc"):
                if d.isdigit():
                    try:
                        if int(open(f"/proc/{d}/stat").read().rsplit(")", 1)[1].split()[1]) == me:
                            kids.append(int(d))
                    except (OSError, IndexError):
                        pass
            if not kids:
                return
            for k in kids:
                try:
                    os.kill(k, signal.SIGKILL)
                    os.waitpid(k, 0)
                except (ProcessLookupError, ChildProcessError):
                    pass


OPS = {"hello", "new_case", "end_case", "put", "get", "ls", "clear", "run", "check", "snapshot", "restore"}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--root", default="/")
    a.add_argument("--proot")
    a.add_argument("--snapshots")
    a = a.parse_args()
    if a.snapshots:
        os.makedirs(a.snapshots, exist_ok=True)
    os.environ.clear()              # nothing the caller had in its environment can reach a command
    os.environ["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    h = Hands(a.root, a.proot, a.snapshots)
    for line in sys.stdin:
        try:
            q = json.loads(line)
            op = q.pop("op")
            if op not in OPS:
                raise ValueError("unknown request")
            r = {"ok": True, **getattr(h, op)(**q)}
        except Exception as e:
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
