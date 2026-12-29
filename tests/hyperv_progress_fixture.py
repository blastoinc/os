"""Test the serial relay in memory. Never touch a host VM or a guest disk."""
from contextlib import nullcontext, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_exchange as exchange
import hyperv_install as setup
import hyperv_local_live as live
from hyperv_install_fixture import DISK, GUEST, PASS, PHASES, POINT, TOKEN, Wire


def hint(n):
    known = [b"install connect", b"install checkpoint", b"installed OWNER", b"unchanged STATE",
             b"recover match", b"restored ack"]
    expected = known[n] if n < len(known) else known[-1]
    prefix = b"BLASTO_STEP "
    line = prefix + expected
    data = {
        6: prefix + known[0] + b"\r\nprivate\r\n" + line + b"\r\n",
        7: b"", 8: b"BLASTO_STEP other ack", 9: b"BLASTO_STEP install extra",
        10: line + b" ", 11: b"prefix " + line, 12: line + b"::error::private",
        13: prefix + TOKEN, 14: b"\033[32m" + line, 15: line.lower(),
        16: b"\xff" + line, 17: b"verified install", 18: line + b"\n" + prefix + b"private",
    }.get(n, line)
    message = setup.failure_hint(data)
    if message == "No installation step received":
        return 0
    assert message == "Last installation step " + expected.decode()
    return 1


def relay(n):
    writes = []
    sizes = {19: 0, 20: 7, 21: 8, 22: 2048, 28: 2049}
    line = b"a\nb" if n == 29 else b"x" * sizes.get(n, 32)
    status = StringIO()

    class Stream:
        def write(self, chunk):
            assert 0 < len(chunk) <= 8
            part = chunk[:3] if n == 23 else chunk
            writes.append(part)
            return {24: 0, 25: None, 26: 9, 27: -1}.get(n, len(part))

        def flush(self):
            writes.append(b"")

    session = setup.InstallConsole(setup.SerialPort(Stream(), "install", status), TOKEN)
    with patch.object(setup.time, "sleep") as pause:
        try:
            session.send(line)
        finally:
            assert status.getvalue().splitlines() == ["BLASTO_STEP install login"]
            if n in (28, 29):
                assert not writes
            if n in (24, 25, 26, 27):
                assert len(writes) == 1
        assert writes[-1] == b"" and b"".join(writes) == line + b"\n"
        assert pause.call_count == len(writes) - 1
        assert all(0 < args[0] < 0.1 for args, _ in pause.call_args_list)


def receive(n):
    data = b"" if n == 31 else PASS
    status = StringIO()
    port = setup.SerialPort(SimpleNamespace(read=lambda size: data), "installed", status)
    port.enter("login")
    for _ in range(2):
        assert port.read(128) == data
    if not data:
        assert status.getvalue().splitlines() == ["BLASTO_STEP installed login"]
        return 0
    port.enter("private" if n == 32 else "STATE")
    assert port.read(128) == data
    assert status.getvalue().splitlines() == ["BLASTO_STEP installed login", "BLASTO_STEP installed serial",
                                              "BLASTO_STEP installed login",
                                              "BLASTO_STEP installed " + ("guest" if n == 32 else "STATE")]
    return 1


# A whole boot can arrive in a single read of up to 4096 bytes. These
# scenarios differ from the short-read fixtures in their delivery only.
BUFFERED = {
    44: (6, "install DISK"), 45: (13, "install confirmation"), 46: (18, "install checkpoint"),
    47: (20, "install finish"), 48: (15, "install NOCHANGE"), 49: (23, "installed OWNER"),
    50: (31, "restored STATE"), 51: (24, "recover match"), 52: (0, None),
}


class Buffered(Wire):
    def read(self, count):
        return self.data.read(count)


def sessions(n):
    sequence = iter(PHASES)
    case, failure = BUFFERED.get(n, (6, "install DISK") if n == 34 else (0, None))
    if n == 35:
        failure = "install connect"
    wire = Buffered if n in BUFFERED else Wire

    def connect(name):
        assert name == GUEST
        if n == 35:
            raise ValueError("Disconnected")
        return nullcontext(wire(next(sequence), case))

    inputs = StringIO("".join(phase + "\n" for phase in PHASES))
    results, status = StringIO(), StringIO()
    with patch.object(setup, "connect", connect), patch.object(setup.time, "sleep"), \
            patch.object(setup.secrets, "token_hex", side_effect=lambda k: ("d" if k == 24 else "c") * (2 * k)):
        try:
            setup.drive(GUEST, inputs, results, status=status)
        finally:
            raw = status.getvalue().encode()
            assert all(line in setup.SIGNALS for line in raw.splitlines())
            assert all(value not in raw for value in (TOKEN, PASS, DISK, POINT, b"INSTALL sda"))
            if failure:
                completed = PHASES[:PHASES.index(failure.split()[0])]
                assert results.getvalue().splitlines() == ["verified " + step for step in completed]
                assert setup.failure_hint(raw) == "Last installation step " + failure
    assert not failure and results.getvalue().splitlines() == ["verified " + step for step in PHASES]
    for step in PHASES:
        group = [entry.split()[2] for entry in status.getvalue().splitlines() if entry.split()[1] == step]
        assert group[0] == "connect" and group[-1] == "ack" and group.count("serial") == 1
        assert all(label in group for label in ("prompt", "SILENT", "quiet-reply", "PLATFORM", "DISK", "DRIVER", "SYNC"))
    if n == 52:
        for step in ("target", "instructions", "confirmation", "checkpoint", "finish"):
            assert "BLASTO_STEP install " + step in status.getvalue().splitlines()


def early(n):
    status = StringIO()

    def reject(data):
        assert setup.failure_hint(status.getvalue().encode()) == "Last installation step install DISK"
        raise ValueError("Stopped on the first write")

    port = setup.SerialPort(SimpleNamespace(write=reject), "install", status)
    session = setup.InstallConsole(port, TOKEN)
    if n == 53:
        session.check(b"DISK", b"true")
    if n == 54:
        session.phase = "repeat"
        session.buffer = b"Repeat the local password: "
        session.expect(rb"Repeat the local password: ")
        assert status.getvalue().splitlines() == ["BLASTO_STEP install repeat"]
    if n == 55:
        session.phase = "ready"
        port.stream = SimpleNamespace(read=lambda size: b"HV_FAILURE")
        try:
            session.expect(b"BLASTO_CONSOLE_READY")
        finally:
            assert setup.failure_hint(status.getvalue().encode()) == "Last installation step install ready"


def host(n):
    trial = live.MEDIA if n == 38 else live.INSTALL
    err = b"private\nBLASTO_STEP install repeat\r\n" + PASS
    out = []
    if n == 37:
        for i in (1, 2):
            out.extend(f"Verified Core {step} and guest shutdown in 1234 ms.".encode() for step in PHASES)
            out.extend([b"Verified the disposable VHDX after recovery.", b"Removed the temporary Core VM.",
                        b"Verified the unchanged Core ISO.", f"Removed the temporary files for guest {i}.".encode()])
    result = subprocess.CompletedProcess([], 0 if n in (37, 39) else 1, b"\n".join(out),
                                         b"private" if n == 40 else err)
    with patch.object(subprocess, "run", return_value=result), redirect_stdout(StringIO()) as printed:
        try:
            live.power(Path("/unused"), trial)
        except ValueError:
            if n == 39:
                raise
            assert n != 37
        else:
            assert n == 37
    lines = printed.getvalue().splitlines()
    if n == 37:
        assert lines == [line.decode() for line in out]
    elif n == 38:
        assert not lines
    else:
        expected = "No installation step received" if n == 40 else "Last installation step install repeat"
        assert lines == [expected]


def startup(n):
    banner = b"BLASTO_CONSOLE_READY\r\n"
    prompt = b"blasto@blasto:~$ "
    terminal = b"\x1b[?2004h" + prompt
    expected = {58: "prompt", 59: "prompt", 60: "prompt", 61: "prompt",
                62: "SILENT", 63: "quiet-reply"}
    delayed = {56: prompt, 57: terminal, 58: b"", 59: b"guest@blasto:~$ ",
               60: b"blasto@blasto:~# ", 61: b"HV_FAILURE\r\n" + terminal}.get(n, prompt)
    remaining = bytearray(banner + delayed)
    status, sent = StringIO(), bytearray()
    flushed = False

    class Stream:
        def read(self, size):
            limit = min(size, 1 if n == 57 else len(banner))
            part = bytes(remaining[:limit])
            del remaining[:limit]
            return part

        def write(self, chunk):
            assert not remaining and n not in (58, 59, 60, 61)
            assert status.getvalue().endswith("BLASTO_STEP install SILENT\n")
            if n == 62:
                return 0
            assert 0 < len(chunk) <= 8
            sent.extend(chunk)
            return len(chunk)

        def flush(self):
            nonlocal flushed
            assert not flushed and sent.count(b"\n") == 1 and sent.endswith(b"\n")
            assert b"stty -echo && export TERM=dumb" in sent and TOKEN in sent
            flushed = True
            remaining.extend(b"\r\nHV_SILENT_" + (b"a" * 32 if n == 63 else TOKEN) + b"\r\n")

    session = setup.InstallConsole(setup.SerialPort(Stream(), "install", status), TOKEN)
    session.phase = "ready"
    with patch.object(setup.time, "sleep") as pauses:
        try:
            session.ready()
        finally:
            raw = status.getvalue().encode()
            assert TOKEN not in raw and b"blasto@" not in raw
            assert setup.failure_hint(raw) == "Last installation step install " + expected.get(n, "quiet-reply")
            if n in (58, 59, 60, 61, 62):
                assert not sent and not flushed
    assert n in (56, 57) and flushed and not remaining
    assert pauses.call_count == (len(sent) + 7) // 8
    assert all(0.02 <= args[0] < 0.1 for args, _ in pauses.call_args_list)


def measure(scenario):
    try:
        if 56 <= scenario <= 63:
            startup(scenario)
            return 1
        if scenario <= 18:
            return hint(scenario)
        if scenario <= 29:
            relay(scenario)
        elif scenario <= 32:
            return receive(scenario)
        elif scenario <= 35 or scenario == 41 or scenario in BUFFERED:
            sessions(scenario)
        elif scenario <= 40:
            host(scenario)
        elif 53 <= scenario <= 55:
            early(scenario)
        else:
            stream = StringIO()
            try:
                setup.notify(stream, "guest" if scenario == 43 else "install",
                             "private" if scenario == 42 else "login")
            finally:
                assert not stream.getvalue()
    except ValueError:
        return 0
    return 1
