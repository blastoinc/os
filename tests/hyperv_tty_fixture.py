"""Require a separate, correctly ordered response before each owner keyboard entry."""
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

import hyperv_install as flow
from hyperv_install_fixture import PASS, PROMPT, TOKEN
import hyperv_session as owner
from hyperv_start_fixture import Stream

LABELS = (b"TTYNAME", b"TTYPASS")
TEXT = (b"blasto login:", b"Password:")
KEYS = (b"blasto", PASS)


def response(i, case):
    ok = b"HV_" + LABELS[i] + b"_" + TOKEN + b"\r\n"
    full = ok + PROMPT
    other = ok.replace(LABELS[i], LABELS[1 - i])
    wrong = ok.replace(TOKEN, b"a" * 32)
    return (
        full, full, ok + b"\x1b[?2004h" + PROMPT, full.replace(b"\r\n", b"\n"),
        b"Starting\r\n" + full, b"\r\n" + full,
        other + full, wrong + full, ok.replace(LABELS[i], b"PROMPT") + full,
        ok.replace(TOKEN, TOKEN[:-1]) + full, ok[:-2] + b"x\n" + full,
        PROMPT + b"\r\n" + full, b"> " + full, b"HV_FAILURE\r\n" + full,
        b"Kernel panic\n" + full, b"UEFI Interactive Shell\n" + full,
        ok + full, ok + other + PROMPT, ok + wrong + PROMPT,
        ok + b"> " + PROMPT, ok + b"HV_FAILURE\r\n" + PROMPT,
        b"", ok, ok[:-2], full[:-1], full, full, full,
        full + b"pending", full + PROMPT, full + other, full + b"HV_FAILURE\n",
    )[case]


def replay(scenario, *, split=False, broken_query=False):
    subject, fault = divmod(scenario, 32)
    boot = owner.PHASES[scenario % 3]
    streams, keys, log = [], [], StringIO()
    for i in range(2):
        case = fault if i == subject else 0
        streams.append(Stream({25: 1, 26: 2}.get(case, 0), response(i, 0 if broken_query else case),
                              split or case in (1, 5, 6, 7, 12, 16, 19, 23, 24)))

    checks = []

    def handle(fd):
        assert fd == 9
        return 17

    def peek(value):
        assert value == 17
        i = len(keys)
        line = streams[i]
        checks.append((i, line.flushed))
        # A future reply normally becomes available only after the command.
        # Case 27 also tries it already waiting in the pipe before any write.
        if broken_query and i == subject and line.flushed == (fault == 28):
            raise OSError("simulated pipe error")
        if not line.flushed and not (i == subject and fault == 27 and split):
            return 0, 0
        return len(line.incoming.getvalue()) - line.incoming.tell(), 0

    platform = {"msvcrt": SimpleNamespace(get_osfhandle=handle),
                "_winapi": SimpleNamespace(PeekNamedPipe=peek)}

    class Port:
        def fileno(self):
            return 9

        def read(self, size):
            return streams[len(keys)].read(size)

        def write(self, data):
            return streams[len(keys)].write(data)

        def flush(self):
            streams[len(keys)].flush()

    def delay(seconds):
        streams[len(keys)].delay(seconds)

    def keyboard(value):
        i = len(keys)
        assert value == KEYS[i] and not session.buffer
        assert streams[i].flushed and not streams[i].incoming.read()
        keys.append(value)
        if fault == 27 and subject == len(keys) and not split:
            session.buffer = b"unexpected"

    session = flow.InstallConsole(flow.SerialPort(Port(), boot, log), TOKEN)
    session.desktop = True
    if fault == 27 and not subject and not split:
        session.buffer = b"unexpected"
    with patch.dict("sys.modules", platform), patch.object(flow.time, "sleep", delay):
        try:
            owner.sign_in(session, PASS, keyboard)
        except BrokenPipeError:
            assert fault == 26
        except ValueError as error:
            if fault in (13, 14, 15, 20):
                assert str(error) == "Guest check failed."
            elif 21 <= fault <= 24:
                assert str(error) == "Guest disconnected."
            elif fault == 25:
                assert str(error) == "Short serial write"
            elif fault >= 27:
                assert str(error) == "Unexpected data at the keyboard check."
            else:
                assert str(error) == "Unexpected Desktop setup response."
        else:
            assert fault < 6
    assert tuple(keys) == KEYS[:2 if fault < 6 else subject]
    if fault < 6:
        assert checks == [(0, False), (0, True), (1, False), (1, True)]
    if split:
        assert checks[-1] == (subject, fault != 27)
        if not broken_query:
            line = streams[subject].incoming
            assert line.tell() < len(line.getvalue())
    for i, stream in enumerate(streams):
        expected = (b"if " + owner.PROMPT % (TEXT[i], TEXT[i]) + b"; then printf '\\nHV_%s_%s\\n' " +
                    LABELS[i] + b" " + TOKEN + b"; else printf '\\nHV_%s\\n' FAILURE; fi\n")
        if i > subject and fault >= 6 or i == subject and fault == 27:
            assert not stream.sent and not stream.flushed
            continue
        broken = i == subject and fault in (25, 26)
        sent = expected[:2] if broken else expected
        assert stream.sent == [(k * 100, bytes([byte])) for k, byte in enumerate(sent)]
        assert stream.flushed == (not broken) and stream.now == (1 if broken else len(sent)) * 100
        assert sent.count(PASS) == 0
    labels = log.getvalue().splitlines()
    assert labels and all(line.startswith("BLASTO_STEP " + boot + " ") and
                          line.split()[-1] in flow.STEPS for line in labels)
    assert not any(s in log.getvalue() for s in (PASS.decode(), TOKEN.decode(), "unexpected", "blasto login:"))
    tag = LABELS[subject].decode()
    if 6 <= fault <= 12:
        assert labels[-1].endswith(tag + "-reply-order")
    if 16 <= fault <= 19:
        assert labels[-1].endswith(tag + "-prompt-order")
    if fault >= 27:
        assert labels[-1].endswith(tag + "-pending")
    return int(len(keys) == 2)


def measure(scenario):
    result = replay(scenario)
    fault = scenario % 32
    if fault >= 27:
        assert replay(scenario, split=True) == result
    if fault in (27, 28):
        assert replay(scenario, split=True, broken_query=True) == result
    return result
