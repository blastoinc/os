"""Verify the link command writer with a single byte in flight."""
from io import StringIO
from unittest.mock import patch

import hyperv_link as link


NOTICE = b"[  377.251478] clocksource: wd-tsc-wd read-back delay of 1432335ns, clock-skew test skipped!\r\n"
TOKEN = b"b" * 32
WAIT = [0.010, 0.020]


def measure(scenario):
    side, mode = divmod(scenario, 20)
    name = ("left", "right")[side]
    notes, delays = StringIO(), []
    line = {0: b" ", 1: b"~", 2: bytes(range(32, 127)), 3: b"x" * 2048}.get(mode, b"true")
    faults = (b"[other message]\r\n", b"\x1b", b"\0", b"\x7f", b"\xff", b"\n", b"!", b"")
    failure = ("bracket", "escape", "control", "control", "extended", "line", "echo", "closed",
               "send", "send", "send", "pipe", "pipe", "send")

    class Wire:
        sent = pending = b""
        flush_due = False
        reads = 0

        def write(self, key):
            assert len(key) == 1 and not self.pending and not self.flush_due and not delays
            if not self.sent and mode in (14, 15, 16, 17):
                if mode == 17:
                    raise OSError("do-not-log")
                return (0, None, 2)[mode - 14]
            if key == b"\n":
                assert self.sent == line
                if mode == 19:
                    return 0
            else:
                assert key == line[len(self.sent):len(self.sent) + 1]
                self.pending = key
                if len(self.sent) == 1:
                    if mode in (4, 5):
                        self.pending = NOTICE * (1 if mode == 4 else 16) + key
                    if 6 <= mode < 14:
                        self.pending = faults[mode - 6]
            self.sent += key
            self.flush_due = True
            return 1

        def flush(self):
            if mode == 18:
                raise OSError("do-not-log")
            assert delays == (WAIT if self.sent.endswith(b"\n") else [])
            self.flush_due = False

        def read(self, size):
            assert size == 1 and not delays and not self.flush_due and not self.sent.endswith(b"\n")
            self.reads += 1
            value, self.pending = self.pending[:1], self.pending[1:]
            return value

    wire = Wire()
    port = link.EchoPort(link.LinkPort(wire))
    console = link.TypedConsole(port, TOKEN, name, notes)
    console.phase = "KIND"
    with patch.object(link.time, "sleep", delays.append):
        try:
            console.send(line)
        except (OSError, ValueError):
            assert mode >= 6 and b"\n" not in wire.sent and not delays
            # Faults in the echo occur at key two. Other failures affect
            # the first write, its flush or the final line terminator.
            sent = 2 if mode < 14 else {18: 1, 19: len(line)}.get(mode, 0)
            assert wire.sent == line[:sent]
            status = notes.getvalue().encode()
            last = "KIND-" + failure[mode - 6]
            assert all(record in link.NOTES for record in status.splitlines())
            assert link.NOTES[status.splitlines()[-1]] == (name, last)
            hint = link.failure_hint(b"", status)
            assert name + " " + last in hint and b"do-not-log" not in status and b"other message" not in status
            return 0
    count = {4: 1, 5: 16}.get(mode, 0)
    assert mode < 6 and wire.sent == line + b"\n" and not wire.pending and not wire.flush_due
    assert delays == WAIT and port.clock_lines == count
    assert wire.reads == len(line) + len(NOTICE) * count and console.phase == "KIND-reply"
    return 1
