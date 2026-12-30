"""Exercise the diskless test's byte acknowledgements without a real terminal."""
from io import StringIO

import hyperv_link as link
from hyperv_console_fixture import TOKEN

PROMPT = b"\r\nblasto@lab:~$ "
BANNER = b"BLASTO_CONSOLE_READY" + PROMPT
SECRET = b"untrusted input"
SETUP = b"set +o emacs && set +o vi && set +H && stty icanon echo"


class Terminal:
    def __init__(self, case):
        self.case, self.pending = case, BANNER
        self.lines, self.line = [], b""
        self.mid_echo = self.flush_due = False

    def read(self, size):
        assert not self.flush_due
        if self.mid_echo:
            assert size == 1 and len(self.line) > 0 and len(self.pending) == 1
            self.mid_echo = False
        data, self.pending = self.pending[:size], self.pending[size:]
        return data

    def flush(self):
        self.flush_due = False

    def write(self, data):
        assert not self.mid_echo and not self.pending
        if len(self.lines) == 2:
            assert len(data) == 1
            if self.case == "short":
                return 0
            if self.case == "absent":
                return None
            self.flush_due = True
        if data[:1] != b"\n":
            self.line += data[:1]
            if len(self.lines) == 2:
                self.mid_echo = True
                self.pending = data[:1]
            return 1
        self.lines.append(self.line)
        self.line = b""
        tag = [b"SILENT", b"TYPING", b"REPORT"][len(self.lines) - 1]
        self.pending = b"\r\nHV_" + tag + b"_" + TOKEN + PROMPT
        if tag == b"TYPING":
            assert self.lines[-1].startswith(b"if " + SETUP + b"; then ")
            if self.case == "no-setup":
                self.pending = PROMPT
            if self.case == "bad-setup":
                self.pending = b"HV_FAILURE" + PROMPT
            if self.case == "wrong-setup":
                self.pending = self.pending.replace(TOKEN, b"0" * 32)
            if self.case == "no-prompt":
                self.pending = self.pending.removesuffix(PROMPT) + b"\n"
            if self.case == "stale":
                self.pending += SECRET
        if tag == b"REPORT":
            if self.case == "no-reply":
                self.pending = PROMPT
            if self.case == "failure":
                self.pending = b"HV_FAILURE" + PROMPT
            if self.case == "wrong-reply":
                self.pending = self.pending.replace(TOKEN, b"0" * 32)
            if self.case == "no-final":
                self.pending = self.pending.removesuffix(PROMPT) + b"\n"
        return 1


class Disturbance(Terminal):
    def __init__(self, case, index):
        super().__init__(case)
        self.index = index
        self.disturbed = False

    def read(self, size):
        disturb = self.mid_echo and len(self.line) == self.index
        data = super().read(size)
        if disturb:
            self.disturbed = True
            if self.case == "missing":
                return b""
            if self.case == "excess":
                return data + SECRET
            if self.case == "substitute":
                return bytes([data[0] ^ 1])
            if self.case == "return":
                return b"\r"
        return data


def measure(scenario):
    if not 0 <= scenario < 40:
        raise AssertionError("Unknown private echo case")
    if scenario < 25:
        group, variant = divmod(scenario, 5)
        case = ("exact", "missing", "substitute", "excess", "return")[variant]
        wire = Disturbance(case, (1, 2, 50, 320, 600)[group])
    else:
        case = ("plain", "long", "short", "absent", "no-setup", "bad-setup", "wrong-setup", "no-prompt",
                "stale", "no-reply", "failure", "wrong-reply", "no-final", "control", "too-long")[scenario - 25]
        wire = Terminal(case)
    log = StringIO()
    console = link.TypedConsole(wire, TOKEN, "right", log)
    text = b"true " + bytes(range(32, 127)) * 7
    if case == "plain":
        text = b"true"
    if case == "long":
        text = b"true " + b"a" * 1850
    if case == "control":
        text = b"true\ntrue"
    if case == "too-long":
        text = b"a" * 2048
    try:
        console.ready()
        assert isinstance(console.stream, link.EchoPort)
        console.check(b"REPORT", text)
    except ValueError as error:
        assert SECRET.decode() not in str(error)
        if scenario < 25:
            assert wire.disturbed and len(wire.line) == wire.index
        if case not in ("no-reply", "failure", "wrong-reply", "no-final"):
            assert len(wire.lines) == 2  # No unverified line ending.
        return 0
    finally:
        assert all(line.encode() in link.NOTES for line in log.getvalue().splitlines())
    assert not wire.pending and not wire.mid_echo and not wire.line and not console.buffer
    assert len(wire.lines) == 3 and wire.lines[2].startswith(b"if " + text + b"; then ")
    assert all(tag in log.getvalue() for tag in ("TYPING-reply", "TYPING-prompt", "REPORT-reply", "REPORT-prompt"))
    if scenario < 25:
        assert wire.disturbed
    return 1
