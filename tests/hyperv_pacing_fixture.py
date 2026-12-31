"""Measure virtual serial spacing and reject a short or failed write without replay."""
from io import StringIO
from unittest.mock import patch

import hyperv_install as flow
from hyperv_setup_fixture import TOKEN

PHASES = (
    ("install", "ARMGUI", 100), ("install", "ARMRETRY", 100),
    ("recover", "ARMCANCEL", 100), ("recover", "ARMCONFIRM", 100),
    ("recover", "restore-cancel", 100), ("recover", "restore-confirm", 100),
    ("recover", "restore-cancel-challenge", 100), ("recover", "restore-confirm-challenge", 100),
    ("install", "mute-send", 30), ("install", "GUIHASH", 30),
    ("install", "password", 10), ("install", "installer", 10),
    ("recover", "restore", 10), ("recover", "challenge", 10),
)


class Wire:
    def __init__(self, fault):
        self.now = 0
        self.fault = fault
        self.sent = []
        self.flushed = False

    def delay(self, seconds):
        assert seconds > 0 and seconds * 1000 == int(seconds * 1000)
        self.now += int(seconds * 1000)

    def write(self, data):
        assert len(data) == 1 and not self.flushed
        self.sent.append((self.now, data))
        if len(self.sent) == 2:
            if self.fault == 1:
                return 0
            if self.fault == 2:
                raise BrokenPipeError("simulated disconnect")
        return 1

    def flush(self):
        assert not self.flushed
        self.flushed = True


def measure(scenario):
    i, fault = divmod(scenario, 4)
    boot, phase, ms = PHASES[i]
    log, wire = StringIO(), Wire(fault)
    port = flow.SerialPort(wire, boot, log)
    session = flow.InstallConsole(port, TOKEN)
    session.desktop = i < 12
    session.phase = phase
    command = b"" if fault == 3 else b"sample"
    with patch.object(flow.time, "sleep", wire.delay):
        try:
            session.send(command)
        except ValueError as error:
            assert fault == 1 and str(error) == "Short serial write"
        except BrokenPipeError:
            assert fault == 2
        else:
            assert fault in (0, 3)
    complete = fault in (0, 3)
    data = command + b"\n" if complete else command[:2]
    assert wire.sent == [(n * ms, bytes([b])) for n, b in enumerate(data)]
    assert wire.now == (len(data) if complete else 1) * ms
    assert wire.flushed == complete
    step = phase + "-send" if i < 4 else phase
    assert log.getvalue() == "BLASTO_STEP " + boot + " " + step + "\n"
    return ms if wire.flushed else 0
