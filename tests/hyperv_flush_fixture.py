"""Check that Core installation never needs more input after the password repeat."""
from io import BytesIO, StringIO
from unittest.mock import patch

import hyperv_install as setup
from hyperv_install_fixture import PASS, POINT, PROMPT, TOKEN, Wire


def install(n):
    case = {17: 18, 18: 19, 19: 20, 20: 16, 21: 14}.get(n, 0)
    wire, status = Wire("install", case), StringIO()
    transcript = wire.data.getvalue()
    ack = b"HV_SYNC_" + TOKEN
    tail = ack + b"\r\n" + PROMPT + b"\r\n"
    assert transcript.endswith(tail)
    replies = {
        2: ack + b"\n" + PROMPT,
        3: ack + b"\r\n\x1b[?2004hblasto@lab:~$ ",
        4: b"HV_FAILURE\r\n" + tail,
        5: PROMPT + b"\r\n" + tail,
        6: b"HV_SYNC_" + b"a" * 32 + b"\r\n" + tail,
        7: b"HV_SYNC_\r\n" + PROMPT,
        8: ack + b" extra\r\n" + PROMPT,
        9: ack[:-1] + b"\r\n" + PROMPT,
        10: ack + b"\r",
        11: ack + b"\r\n",
        12: ack + b"\r\nblasto@blasto:~# ",
        13: ack + b"\r\nguest@lab:~$ ",
        14: ack + b"\r\nHV_FAILURE\r\n" + PROMPT,
        15: b"prefix " + tail,
        16: b"printf 'HV_%s_%s' SYNC " + TOKEN + b"\r\n" + PROMPT,
    }
    wire.data = BytesIO(transcript[:-len(tail)] + replies.get(n, tail))
    if n == 1:
        wire.read = lambda count: wire.data.read(1)
    if n == 22:
        wire.read = wire.data.read

    def write(chunk):
        assert not wire.sent.getvalue().endswith((PASS + b"\n") * 2)
        return wire.sent.write(chunk)

    wire.write = write
    session = setup.InstallConsole(setup.SerialPort(wire, "install", status), TOKEN)
    with patch.object(setup.time, "sleep", lambda delay: None):
        try:
            assert setup.trial(session, "install", PASS, None) == POINT
        finally:
            commands = wire.sent.getvalue().splitlines()
            first = b"blasto-install" + setup.FAIL
            second = b"blasto-install && sync && printf '\\nHV_%s_%s\\n' SYNC " + TOKEN + setup.FAIL
            assert commands.count(first) == 1 and commands[commands.index(first) + 1] == b""
            assert sum(b"sync" in line for line in commands) == int(n != 21)
            if n in (20, 21):
                assert PASS not in commands and not any(b"INSTALL " in cmd for cmd in commands)
                assert commands.count(second) == int(n == 20)
            else:
                assert commands[-4:] == [second, b"INSTALL sda 456789ab", PASS, PASS]
            events = status.getvalue().encode()
            assert all(s not in events for s in (PASS, POINT, TOKEN, b"456789ab", b"blasto@"))
            if n not in (17, 18, 19, 20, 21):
                expected = "SYNC-reply" if 4 <= n <= 10 or n in (15, 16) else "SYNC-prompt"
                assert setup.failure_hint(events) == "Last installation step install " + expected


def measure(scenario):
    if not 0 <= scenario <= 22:
        raise AssertionError("Unknown Core installer flush case")
    try:
        install(scenario)
    except ValueError:
        return 0
    return 1
