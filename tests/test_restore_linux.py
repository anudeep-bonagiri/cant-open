"""One job from start to end on a real Linux machine with a real save point and restore, and a scripted stand-in for
the model, so it costs nothing. Skipped without CANT_OPEN_MACHINE, like the other machine tests."""
import os, shlex

import pytest

from agent.checkpoint import LocalFolderCheckpoint
from agent.inbox import LocalFolderInbox
from agent.machine import Machine
from agent.memory import LocalFolderMemory
from agent.worker import Worker
from tests.test_worker import GOOD, ODD, Script, finish, run

pytestmark = pytest.mark.skipif(not os.environ.get("CANT_OPEN_MACHINE"), reason="set CANT_OPEN_MACHINE to test on a real Linux machine")


def test_a_broken_install_is_taken_back_and_the_job_goes_on(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "letter.old").write_bytes(ODD)
    m, mem = Machine(shlex.split(os.environ["CANT_OPEN_MACHINE"])), LocalFolderMemory(str(tmp_path / "memory"))
    m.connect()
    calls = [run("echo good > /tools/good", "install"), run("rm -f /usr/bin/od; echo bad > /tools/bad", "install"), run("ls /tools /usr/bin/od"),
             ("restore_save_point", {"why": "The install removed a program."}), run("ls /tools /usr/bin/od"),
             finish(f'echo "{GOOD}" > "$OUT/copy.txt"')]
    end, = Worker(m, LocalFolderCheckpoint(m), LocalFolderInbox(str(tmp_path / "in")), mem, Script(mem, calls)).once()
    m.close()
    seen = [s for s in mem.read(f"trace-{end['job']}") if s["kind"] == "command" and s["purpose"] == "work"]
    assert "bad" in seen[0]["output"] and seen[0]["exit"] != 0                          # broken
    assert "good" in seen[1]["output"] and "bad" not in seen[1]["output"] and seen[1]["exit"] == 0      # and whole again
    assert end["outcome"] == "rescued" and (tmp_path / "in" / "letter.txt").read_text().startswith("dear family")
