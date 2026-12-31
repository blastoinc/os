"""Check the first offline listing and both quiet restore offers, using synthetic input only."""
import io
from unittest.mock import patch

import hyperv_install as flow
from hyperv_setup_restore_fixture import (ANSWER, BACKUP, CANCEL, DISK, DONE, ENTRY, FINISH,
                                          HEADER, POINT, PROMPT, TOKEN, RestoreWire, exchange)

LIST = b"blasto-install --checkpoints" + flow.FAIL


class ScanWire(RestoreWire):
    """Disrupt one echoed byte of the listing command, before its line feed."""

    def __init__(self, lines, size, case):
        super().__init__(lines, size)
        self.cut = -1
        self.closed = False
        self.injected = False
        if 4 <= case <= 9:
            self.cut = (1, len(LIST) // 2, len(LIST))[(case - 4) % 3]
            self.closed = case >= 7

    def read(self, size):
        if self.pending and len(self.typed) == 1 and len(self.line) == self.cut:
            assert size == 1 and self.line == LIST[:self.cut] and not self.injected
            self.injected = True
            return b"" if self.closed else b"~"
        return super().read(size)


def measure(scenario):
    batch, case = divmod(scenario, 32)
    assert batch in (0, 1)
    lines = [*exchange(False, 0), CANCEL, PROMPT, *exchange(True, 0), BACKUP, FINISH, DONE, PROMPT]
    i = lines.index(HEADER)
    assert lines[i:i + 3] == [HEADER, ENTRY, PROMPT]
    # Leave a complete valid listing behind the injected records. An earlier
    # unexpected line must end the test even when both fit in one read.
    if case == 1:
        lines[i + 2] = b"\x1b[?2004h" + PROMPT
    elif case == 2:
        lines = [ENTRY + b"+test.1~rc-2" if line == ENTRY else line for line in lines]
    elif case == 3:
        lines = [ENTRY + b"_x" if line == ENTRY else line for line in lines]
    elif 10 <= case < 19:
        lines.insert(i, (b"HV_FAILURE", PROMPT, b"> ", HEADER.replace(b"sda", b"sdb"),
                         HEADER.replace(b"sda", b"sda1"), HEADER[:-1], HEADER + b"0",
                         b"HV_ARMCONFIRM", b"unrelated output")[case - 10])
    elif 19 <= case < 26:
        lines.insert(i + 1, (PROMPT, b"> ", ENTRY[1:], POINT, POINT + b"  /boot/vmlinuz",
                             POINT + b"  1 extra", HEADER)[case - 19])
    elif 26 <= case < 30:
        lines.insert(i + 2, (ENTRY, HEADER, b"HV_FAILURE", b"> ")[case - 26])
    elif case == 30:
        lines = lines[:i + 1]
    elif case == 31:
        lines = lines[:i + 2] + [PROMPT[:-1]]

    wire = ScanWire(lines, (1, 4096)[batch], case)
    progress = io.StringIO()
    port = flow.SerialPort(wire, "recover", progress)
    session = flow.InstallConsole(port, TOKEN)
    session.desktop = True
    with patch.object(flow.time, "sleep"):
        try:
            flow.recover(session, POINT)
            ok = True
        except (OSError, ValueError):
            ok = False

    assert ok == (case < 4) and port is session.stream, (scenario, port.last)
    assert wire.injected == (4 <= case <= 9)
    sent = wire.sent.getvalue().splitlines()
    assert b"stty icanon echo" in sent[0] and b"CANCELKEYS " + TOKEN in sent[1]
    assert wire.typed[0] == sent[1]
    if wire.injected:
        assert wire.sent.getvalue().endswith(LIST[:wire.cut]) and len(wire.typed) == 1
        assert port.last == ("setup-closed" if wire.closed else "setup-echo")
    else:
        assert sent[2] == wire.typed[1] == LIST
    if ok:
        assert not wire.visible and not wire.pending and port.last == "SYNC-prompt"
        assert b"WAITDISK " + TOKEN in sent[3] and b"CANCELQUIET " + TOKEN in sent[5]
        assert b"CONFIRMQUIET " + TOKEN in sent[12] and sent[7] == b"" and sent[14] == ANSWER
    else:
        assert not any(b"WAITDISK" in line or b"--restore" in line or not line for line in sent)
        assert ANSWER not in sent
    assert all(b"--restore" not in cmd and ANSWER not in cmd for cmd in wire.typed)
    signals = progress.getvalue().encode()
    assert signals and all(s in flow.SIGNALS for s in signals.splitlines())
    assert not any(s in signals for s in (TOKEN, POINT, ANSWER, DISK, b"HV_FAILURE", b"/dev/", b"blasto-install"))
    return int(ok)
