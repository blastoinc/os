"""Refuse a Desktop restore command if a public check or private handoff failed."""
import io
from unittest.mock import patch

import hyperv_install as flow
from hyperv_setup_keys_fixture import NOTICE
from hyperv_setup_restore_fixture import (ANSWER, BACKUP, CANCEL, DISK, DONE, ENTRY, FINISH, HEADER,
                                          POINT, PROMPT, TOKEN, RestoreWire, checked, exchange)

LABELS = ((b"CANCELKEYS", b"WAITDISK", b"HOLDKEY", b"CANCELQUIET"),
          (b"CONFIRMKEYS", b"WAITAGAIN", b"VERIFYKEY", b"CONFIRMQUIET"))


class FaultWire(RestoreWire):
    def __init__(self, lines, batch, case, pending):
        super().__init__(lines, batch=4096)
        self.batch_index = batch
        self.case = case
        self.extra = pending
        self.notice = b""
        self.injected = False

    def write(self, data):
        if self.visible and len(self.typed) == self.batch_index and not self.line and not self.injected:
            self.injected = True
            if self.case >= 24:
                raise OSError("Broken pipe")
            if self.case == 1:
                self.notice = NOTICE
        return super().write(data)

    def read(self, size):
        if self.notice:
            assert size == 1
            byte, self.notice = self.notice[:1], self.notice[1:]
            return byte
        if self.pending and self.injected and 2 <= self.case <= 7:
            assert size == 1
            return b"" if self.case <= 4 else b"~"
        response = super().read(size)
        if self.data.tell() == self.extra:
            assert len(response) < size
            self.extra = -1
            return response + b"x"
        return response


def measure(scenario):
    second, case = divmod(scenario, 27)
    assert second in (0, 1)
    lines = [HEADER, ENTRY, PROMPT, *exchange(False, 0), CANCEL, PROMPT,
             *exchange(True, 0), BACKUP, FINISH, DONE, PROMPT]
    pending = batch = -1
    expected = "SYNC-prompt"
    if 8 <= case < 24:
        index, variant = divmod(case - 8, 4)
        label = LABELS[second][index]
        pos = lines.index(checked(label))
        if variant == 3:
            pending = len(b"\r\n".join(lines[:pos + 2]))
            expected = label.decode() + "-pending"
        else:
            # A correct response follows each failure or replay. Do not skip to it.
            lines.insert(pos, (b"HV_FAILURE", checked(LABELS[1 - second][index]), checked(label))[variant])
            expected = label.decode() + ("-reply", "-reply-order", "-prompt-order")[variant]
    elif case:
        part = 1 if case == 1 else case - 24 if case >= 24 else (case - 2) % 3
        batch = 4 * second + 1 + part
        if case != 1:
            expected = "setup-pipe" if case >= 24 else "setup-closed" if case <= 4 else "setup-echo"

    wire = FaultWire(lines, batch, case, pending)
    log = io.StringIO()
    port = flow.SerialPort(wire, "recover", log)
    session = flow.InstallConsole(port, TOKEN)
    session.desktop = True
    with patch.object(flow.time, "sleep"):
        try:
            flow.recover(session, POINT)
        except (OSError, ValueError):
            ok = False
        else:
            ok = True

    assert ok == (case < 2) and port.last == expected, (scenario, port.last)
    assert session.stream is port and wire.injected == (batch >= 0)
    sent = wire.sent.getvalue().splitlines()
    assert sum(b"blasto-install --restore" in s for s in sent) == (2 if ok else second)
    assert sent.count(b"") == (1 if ok else second) and sent.count(ANSWER) == int(ok)
    assert all(b"--restore" not in s and ANSWER not in s for s in wire.typed)
    report = log.getvalue().encode()
    assert report and all(line in flow.SIGNALS for line in report.splitlines())
    assert not any(s in report for s in (TOKEN, POINT, DISK, b"HV_FAILURE", b"/dev/"))
    return int(ok)
