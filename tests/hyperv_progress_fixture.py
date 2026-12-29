"""Test the serial relay in memory. Never touch a host VM or a guest disk."""
from contextlib import nullcontext, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_console as console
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

    session = console.Console(Stream(), TOKEN)
    session.stream = setup.SerialPort(session, "install", status)
    with patch.object(setup.time, "sleep") as pause:
        try:
            session.send(line)
        finally:
            assert not status.getvalue()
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
    session = SimpleNamespace(phase="login", stream=SimpleNamespace(read=lambda size: data))
    port = setup.SerialPort(session, "installed", status)
    for _ in range(2):
        assert port.read(128) == data
    if not data:
        assert status.getvalue().splitlines() == ["BLASTO_STEP installed login"]
        return 0
    session.phase = "private" if n == 32 else "STATE"
    assert port.read(128) == data
    assert status.getvalue().splitlines() == ["BLASTO_STEP installed login", "BLASTO_STEP installed serial",
                                              "BLASTO_STEP installed " + ("guest" if n == 32 else "STATE")]
    return 1


def sessions(n):
    sequence = iter(PHASES)

    def connect(name):
        assert name == GUEST
        if n == 35:
            raise ValueError("Disconnected")
        return nullcontext(Wire(next(sequence), 6 if n == 34 else 0))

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
            if n in (34, 35):
                assert not results.getvalue()
                assert setup.failure_hint(raw) == "Last installation step install " + ("DISK" if n == 34 else "connect")
    assert results.getvalue().splitlines() == ["verified " + step for step in PHASES]
    for step in PHASES:
        group = [entry.split()[2] for entry in status.getvalue().splitlines() if entry.split()[1] == step]
        assert group[0] == "connect" and group[-1] == "ack" and group.count("serial") == 1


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


def measure(scenario):
    try:
        if scenario <= 18:
            return hint(scenario)
        if scenario <= 29:
            relay(scenario)
        elif scenario <= 32:
            return receive(scenario)
        elif scenario <= 35 or scenario == 41:
            sessions(scenario)
        elif scenario <= 40:
            host(scenario)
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
