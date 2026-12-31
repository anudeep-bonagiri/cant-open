"""The rules of the machine, tested on a real one. Needs CANT_OPEN_MACHINE, the command that starts the hands
there (over ssh in our runs, see tests/lab). Skipped without it, because macOS cannot enforce these rules."""
import os, shlex

import pytest

from agent.machine import HandsError, Machine

ARGV = os.environ.get("CANT_OPEN_MACHINE")
pytestmark = pytest.mark.skipif(not ARGV, reason="set CANT_OPEN_MACHINE to test on a real Linux machine")


@pytest.fixture(scope="module")
def m():
    os.environ["ANTHROPIC_API_KEY_TEST"] = "sk-not-a-real-key"
    m = Machine(shlex.split(ARGV))
    print(m.connect())
    yield m
    m.close()


@pytest.fixture
def case(m):
    m.new_case()
    m.put("/case/in/letter.ws", b"dear family")
    yield m
    m.end_case()


ENV = {"IN": "/case/in/letter.ws", "OUT": "/case/out"}


def test_it_is_ubuntu_26_04(m):
    assert "26.04" in m.call("hello")["os"]


def test_work_can_read_the_file_and_write_a_copy(case):
    assert case.run('cat "$IN" > "$OUT/copy.txt"; id -u', "work", 20, ENV)["output"].strip() == "61000"
    assert case.get("/case/out/copy.txt")[0] == b"dear family"


def test_work_has_no_internet(case):
    r = case.run("perl -MSocket -e 'socket(S, PF_INET, SOCK_STREAM, 0) or die \"no: $!\"'", "work", 20, ENV)
    assert r["exit"] != 0 and "Permission denied" in r["output"]
    r = case.run("perl -MSocket -e 'socket(S, PF_INET6, SOCK_DGRAM, 0) or die \"no: $!\"'", "work", 20, ENV)
    assert r["exit"] != 0 and "Permission denied" in r["output"]
    assert case.run("exec 3<>/dev/tcp/1.1.1.1/80", "work", 20, ENV)["exit"] != 0


def test_work_cannot_reach_the_machines_own_sockets(case):
    """On a Sprite, /.sprite/api.sock leads to the connectors, and any user may open it. Found on the first real run."""
    r = case.run("curl -sS -m 5 --unix-socket /.sprite/api.sock http://sprite.internal/v1/gateway/list", "work", 20, ENV)
    assert r["exit"] != 0
    r = case.run("find / -path /proc -prune -o -type s -perm -o+w -print 2>/dev/null; ls -A /.sprite /.fly /run 2>/dev/null | grep -v ':$' | grep .", "work", 60, ENV)
    assert r["output"].strip() == ""


def test_install_has_internet_but_not_the_file(case):
    r = case.run("id -u; exec 3<>/dev/tcp/archive.ubuntu.com/80 && echo online; ls /case 2>&1", "install", 30, ENV)
    assert r["output"].splitlines()[:2] == ["0", "online"] and "No such file" in r["output"]
    assert case.get("/case/in/letter.ws")[0] == b"dear family"      # and it is back afterwards


def test_work_cannot_change_the_file_the_tools_or_the_system(case):
    r = case.run('echo x > "$IN"; rm -f "$IN"; mv /case/in /case/gone; for f in /tools/x /etc/x /usr/bin/x; do touch $f; done; echo end', "work", 20, ENV)
    assert r["output"].count("Permission denied") >= 6
    assert case.get("/case/in/letter.ws")[0] == b"dear family"


def test_no_secret_reaches_a_command(case):
    for mode in ("work", "install"):
        out = case.run("env; cat /proc/self/environ 2>/dev/null | tr '\\0' '\\n'", mode, 20, ENV)["output"]
        assert "KEY" not in out and "sk-" not in out


def test_time_limit_and_leftovers(case):
    r = case.run("sleep 30", "work", 2, ENV)
    assert r["stopped"] and r["seconds"] < 6
    case.run("setsid nohup sleep 7777 >/dev/null 2>&1 & disown; echo hi", "install", 20, ENV)
    assert "7777" not in case.run("cat /proc/[0-9]*/cmdline | tr '\\0' ' '", "work", 20, ENV)["output"].replace("tr", "")


def test_output_is_cut_not_endless(case):
    r = case.run("yes | head -c 5000000", "work", 20, ENV, keep=2000)
    assert len(r["output"]) < 2200 and r["output_bytes"] == 5000000


def test_a_link_left_behind_cannot_be_used_to_read_other_files(case):
    case.run('ln -s /etc/shadow "$OUT/a.txt"; ln -s /etc "$OUT/d"; echo ok > "$OUT/b.txt"', "work", 20, ENV)
    assert [f["path"] for f in case.ls("/case/out")] == ["/case/out/b.txt"]
    for p in ("/case/out/a.txt", "/case/out/d/shadow"):
        with pytest.raises(HandsError):
            case.get(p)


@pytest.mark.skipif("--snapshots" not in (ARGV or ""), reason="local save points are only for the test rig; a Sprite has its own")
def test_save_point_and_restore(m):
    m.new_case()
    m.call("snapshot", id="t1", wait=300)
    m.run("echo broken > /tools/x; echo broken >> /etc/motd2; rm -f /usr/bin/od", "install", 20, ENV)
    assert m.run("ls /tools/x", "work", 20, ENV)["exit"] == 0
    m.call("restore", id="t1", wait=300)
    m.new_case()
    r = m.run("ls /tools/x /etc/motd2; ls /usr/bin/od", "work", 20, ENV)
    assert r["output"].count("No such file") == 2 and "/usr/bin/od" in r["output"].splitlines()
