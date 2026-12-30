"""Check the private pair's serial transport without starting a VM or opening a socket."""
from contextlib import redirect_stdout
import hashlib
from io import BytesIO, StringIO
from pathlib import Path
import subprocess
from unittest.mock import patch

from hyperv_console_fixture import TOKEN
import hyperv_link as link
import hyperv_local_live as live

STEPS = [b"PAIR" + bytes([ch]) for ch in b"ABCDEF"] + [b"UNPACK", b"DIGEST"]
PROMPT = b"\r\nblasto@lab:~$ "
SECRET = b"fe80::42 /private console output " + TOKEN


def transport(n):
    # Exercise the guest shell with the exact assignments. Substitute a
    # read-only argument and input recorder for all interpreter launches.
    commands = []
    link.stage(type("Recorder", (), {"check": lambda _, name, text: commands.append((name, text))})())
    assert [name for name, _ in commands] == STEPS
    lines = [text for _, text in commands]
    digest = hashlib.sha256(link.program()).hexdigest().encode()
    assert digest in lines[-1]
    if 2 <= n < 8:
        i = n - 2
        pos = lines[i].index(b"=") + 17
        sub = b"A" if lines[i][pos:pos+1] != b"A" else b"B"
        lines[i] = lines[i][:pos] + sub + lines[i][pos+1:]
    if n == 8:
        lines[5] = lines[5][:-8]
    if n == 9:
        lines[1], lines[2] = lines[2], lines[1]
    if n == 10:
        lines.insert(2, lines[1])
    if n == 11:
        lines[2] = lines[2].replace(b"+=", b"=")
    if n == 12:
        lines[-1] = lines[-1].replace(b'"$pair_code"', b'"$pair_code "')
    if n == 13:
        lines[:-2] = [cmd for _, cmd in link.blocks(link.program() + b"# changed\n")]
    if n == 14:
        lines[-1] = lines[-1].replace(digest, b"0" * 64)
    if n == 15:
        lines.append(b"pair_code=replace")
    lines = [b"if " + line + b"; then :; else exit 1; fi" for line in lines]
    prologue = [b"set -eu", b"timeout() { printf '%s|' \"$@\"; sha256sum; }"]
    calls = []
    for mode in ("address", "listen", "dial"):
        args = () if mode == "address" else ("fe80::1", "fe80::2")
        session = link.Console(BytesIO(), TOKEN)
        link.execute(session, mode, TOKEN, *args)
        calls.append(session.stream.getvalue())
    if n != 1:
        calls = [b"printf ready"]
    result = subprocess.run(["bash", "--noprofile", "--norc", "-s"],
                            input=b"\n".join(prologue + lines + calls) + b"\n",
                            capture_output=True, env={"PATH": "/usr/bin:/bin"}, timeout=6)
    if result.returncode:
        assert not result.stdout
        return 0
    if n == 1:
        expected = [b"185|python3|-I|-|hv_netvsc|" + mode + b"|" + TOKEN + b"|" + addresses + digest + b"  -"
                    for mode, addresses in ((b"address", b"||"), (b"listen", b"fe80::1|fe80::2|"),
                                            (b"dial", b"fe80::1|fe80::2|"))]
        assert result.stdout.splitlines() == expected
    else:
        assert result.stdout == b"ready"
    return 1


def acknowledgements(n):
    if n == 30:
        list(link.blocks(bytes(range(256)) * 5))
        return
    if n == 31:
        with patch.object(link.gzip, "compress", return_value=b"A" * 1921):
            list(link.blocks(b"test"))
        return
    rows = [b"\r\nHV_" + label + b"_" + TOKEN + PROMPT for label in STEPS]
    if 17 <= n <= 24:
        rows.pop(n - 17)
    if n == 25:
        rows[3] = b"\r\nHV_FAILURE" + PROMPT
    if n == 26:
        rows[-1] = rows[-2]
    if n == 27:
        rows[0] = rows[0].replace(TOKEN, b"a" * 32)
    if n == 28:
        rows[-1] = rows[-1].removesuffix(PROMPT) + b"\n"
    if n == 29:
        rows[3] = PROMPT + rows[3].removesuffix(PROMPT) + b"\r\nHV_FAILURE"
    wire = BytesIO(b"".join(rows))
    sent = BytesIO()
    wire.write = sent.write
    status = StringIO()
    try:
        link.stage(link.LinkConsole(wire, TOKEN, "left", status))
    finally:
        assert b"python3" not in sent.getvalue()
        assert all(line.encode() in link.NOTES for line in status.getvalue().splitlines())
    assert all(b" " + label + b" " + TOKEN in sent.getvalue() for label in STEPS)


def hints(n):
    status = StringIO()
    if n < 36:
        side, stage = (("peer", "login"), ("right", "prompt\n"), ("left", "fe80::42"),
                       ("left", "D" * 512))[n-32]
        try:
            link.notice(status, side, stage)
        finally:
            assert not status.getvalue()
    elif n < 42:
        link.notice(status, "left", "login")
        link.notice(status, "right", "prompt")
        link.notice(status, "left", "DIGEST-reply")
        item = b"BLASTO_PAIR_left listen"
        noise = (item, item + SECRET, SECRET + item, b"BLASTO_PAIR_unknown login",
                 b"BLASTO_PAIR_left " + SECRET, item + b" ")[n-36]
        err = status.getvalue().encode() + noise + b"\n"
        expect = "listen" if n == 36 else "DIGEST-reply"
        assert link.failure_hint(SECRET, err) == f"Last private link steps left {expect} and right prompt"
    elif n <= 49:
        progress = ([], [*link.CLEANUP], [], [link.CLEANUP[0]], [*link.CLEANUP[:2]],
                    [*link.CLEANUP], [*link.CLEANUP], [link.CLEANUP[2]])[n-42]
        lines = live.LINK_RESULTS[:1 if n == 42 else 2 if n == 43 else 3] + progress
        if n == 48:
            lines.append(live.LINK_RESULTS[3])
        expected = ("steps left unknown and right unknown", "step exchanges verified",
                    "step shutdown", "step guests removed", "step switch empty",
                    "step removal requested", "step switch removed")[n-42] if n < 49 else None
        hint = link.failure_hint(b"\r\n".join([*lines, SECRET]), SECRET)
        assert hint == ("Last private link " + expected if expected else "Unknown private link cleanup order")
    else:
        result = subprocess.CompletedProcess([], int(n != 50), b"\n".join(live.LINK_RESULTS[:4 if n == 52 else 5]),
                                             SECRET + b"\nBLASTO_PAIR_right dial-data\n")
        with patch.object(subprocess, "run", return_value=result), redirect_stdout(status):
            try:
                live.power(Path("blasto-local-12345678"), live.LINK)
            finally:
                out = status.getvalue()
                assert SECRET.decode() not in out and ("Last private link step" in out) == bool(result.returncode)


def port(n):
    sink = BytesIO()
    port = link.LinkPort(sink)
    if n == 54:
        sink.write = lambda _: 0
    if n == 55:
        sink.write = lambda _: 2
    with patch.object(link.time, "sleep") as wait:
        assert port.write(b"abc") == 1
        assert sink.getvalue() == b"a"
        assert [call.args for call in wait.call_args_list] == [(0.010,), (0.020,)]


def measure(scenario):
    if scenario < 16:
        return transport(scenario)
    try:
        if scenario < 32:
            acknowledgements(scenario)
        elif scenario < 53:
            hints(scenario)
        else:
            port(scenario)
    except ValueError:
        return 0
    return 1
