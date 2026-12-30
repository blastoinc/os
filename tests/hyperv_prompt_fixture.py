"""Check delayed shell prompts separately from each named guest reply."""
import io
from unittest.mock import patch

import hyperv_console as hv

NONCE = b"d7" * 16
STEPS = (b"SILENT", b"PLATFORM", b"OPTICAL", b"DISKLESS", b"LIVE", b"SESSION", b"REPORT", b"WINDOW")
PROMPT = b"blasto@lab-1:~$ "


class Channel:
    """Release exactly one reply after its full command, then wait for a read."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.limit = (4096, 1, 7)[scenario % 3]
        self.sent = bytearray()
        self.count = self.pauses = self.completed = 0
        self.enqueue(b"BLASTO_CONSOLE_READY")

    def enqueue(self, tag):
        index = self.completed
        prompt = PROMPT
        if self.scenario % 2:
            prompt = b"\x1b[?2004h" + prompt
        if self.scenario == 4:
            prompt = b"blasto@" + b"a" * 64 + b":~$ "
        if self.scenario == 5:
            prompt = b"blasto@a:~$ "
        if self.scenario == 6 + index:
            prompt = b""
        if self.scenario == 15 + index:
            prompt = prompt[:-1]
        if self.scenario == 24 + index:
            prompt = b"guest@lab-1:~$ "
        if self.scenario == 33 + index:
            prompt = b"HV_FAILURE\r\n" + prompt
        if index == 0 and 42 <= self.scenario <= 46:
            prompt = (b"blasto@lab-1:~# ", b"blasto@lab-1:/tmp$ ", b"blasto@:~$ ",
                      b"blasto@" + b"a" * 65 + b":~$ ", b"prefix " + PROMPT)[self.scenario - 42]
        if 47 <= self.scenario <= 54 and self.scenario == 46 + index:
            tag = tag.replace(NONCE, b"0" * 32)
        self.queue = io.BytesIO(b"\r\n" + tag + b"\r\n" + prompt)

    def read(self, size):
        return self.queue.read(min(size, self.limit))

    def write(self, packet):
        assert self.queue.tell() == len(self.queue.getvalue()), "Wrote before the shell prompt"
        assert len(packet) == 1 and self.count == self.pauses
        if self.scenario == 55:
            return 0
        if self.scenario == 56:
            return 2
        if self.scenario == 57:
            return None
        self.count += 1
        self.sent.extend(packet)
        return 1

    def pause(self, delay):
        assert delay == 0.010 and self.pauses + 1 == self.count
        self.pauses += 1

    def flush(self):
        label = STEPS[self.completed]
        assert self.sent.count(b"\n") == 1 and self.sent.endswith(b"; fi\n")
        assert b" " + label + b" " + NONCE in self.sent and self.count == self.pauses
        self.sent.clear()
        self.completed += 1
        self.enqueue(b"HV_" + label + b"_" + NONCE)


def measure(scenario):
    if not 0 <= scenario <= 57:
        raise AssertionError("Unknown live prompt case")
    stream = Channel(scenario)
    desktop = scenario not in (0, 1)
    console = hv.Console(hv.PacedPort(stream), NONCE)
    try:
        with patch.object(hv.time, "sleep", stream.pause):
            hv.probe(console, desktop=desktop)
    except ValueError:
        return 0
    assert stream.completed == (8 if desktop else 5)
    assert not stream.sent and stream.pauses == stream.count and stream.count > 0
    assert not console.buffer and not stream.read(1)
    return 1
