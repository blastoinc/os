"""Exercise the first Desktop installer commands with a fragmented serial stream."""
import io
from unittest.mock import call, patch

import hyperv_install as setup
from hyperv_install_fixture import PROMPT, TOKEN, Wire

COMMANDS = [
    b"stty -echo && printf '\\nHV_%s\\n' MUTED",
    b"export TERM=dumb && printf '\\nHV_%s\\n' PLAIN",
    b"printf '\\nHV_SILENT_%s\\n' " + TOKEN,
]


def conversation(n):
    prompt = PROMPT
    if n == 2:
        prompt = b"\x1b[?2004h" + prompt
    elif n == 3:
        prompt = b"blasto@vm-01.test:~$ "
    lines = [b"BLASTO_CONSOLE_READY", prompt, b"HV_MUTED", prompt, b"HV_PLAIN", prompt,
             b"HV_SILENT_" + TOKEN, prompt]
    if n == 4:
        lines.insert(2, COMMANDS[0])
    elif 5 <= n < 20:
        mode, stage = divmod(n - 5, 3)
        pos = 2 + stage * 2
        if mode == 0:
            lines[pos] = b"HV_STALE"
        elif mode == 1:
            del lines[pos]
        elif mode == 2:
            lines.insert(pos, lines[pos])
        elif mode == 3:
            del lines[pos:]
        else:
            lines.insert(pos, b"HV_FAILURE")
    elif n == 21:
        del lines[1:]
    elif n == 22:
        del lines[0]
    elif n == 23:
        lines[6] = b"HV_SILENT_" + b"f" * len(TOKEN)
    elif n == 24:
        lines[6] += b"0"
    elif n == 25:
        lines.insert(7, b"HV_FAILURE")
    elif n == 26:
        lines.pop()
    elif n == 27:
        del lines[2:6]
    elif 30 <= n <= 32:
        lines[2 + 2 * (n - 30)] = b"other " + lines[2 + 2 * (n - 30)]
    return b"\r\n".join(lines) + b"\r\n"


def measure(scenario):
    n = scenario
    if not 0 <= n <= 35:
        raise ValueError("Unknown login example.")
    wire = Wire("install", 0)
    wire.data = io.BytesIO(conversation(n))
    if n == 0:
        wire.read = lambda size: wire.data.read(min(1, size))
    elif n == 1:
        wire.read = wire.data.read
    elif 33 <= n <= 35:
        stop = sum(len(cmd) + 1 for cmd in COMMANDS[:n - 33])
        wire.write = lambda b: 0 if wire.sent.tell() == stop else wire.sent.write(b)
    progress = io.StringIO()
    guest = setup.InstallConsole(setup.SerialPort(wire, "install", progress), TOKEN)
    guest.desktop = n != 27
    guest.phase = "ready"
    with patch.object(setup.time, "sleep") as pause:
        try:
            if n == 20:
                guest.check(b"SILENT", b"other")
            else:
                guest.ready()
        except (OSError, ValueError):
            sent = wire.sent.getvalue()
            if n in (20, 21, 22):
                assert not sent
            if 5 <= n < 20 or 30 <= n <= 35:
                first = (n - (5 if n < 20 else 30)) % 3
                assert sent.splitlines() == COMMANDS[:first + int(n < 33)]
            return 0
    data = wire.sent.getvalue()
    log = progress.getvalue().encode()
    assert TOKEN not in log
    if n == 27:
        assert data.startswith(b"if stty -echo && export TERM=dumb;") and data.count(b"\n") == 1
        assert pause.call_args_list == [call(0.010)] * len(data)
    else:
        assert data.splitlines() == COMMANDS and all(len(line) < 80 for line in COMMANDS)
        if n == 28:
            assert pause.call_args_list == [call(5)] + [call(0.010), call(0.020)] * len(data)
        if n == 29:
            expected = [b"settle"]
            for name in (b"mute", b"term", b"silent"):
                expected.extend(name + suffix for suffix in (b"-send", b"-read", b"-prompt"))
            assert [line.split()[-1] for line in log.splitlines()][-10:] == expected
            assert setup.failure_hint(log + b"BLASTO_STEP install " + TOKEN) == \
                "Last installation step install silent-prompt"
    return 1
