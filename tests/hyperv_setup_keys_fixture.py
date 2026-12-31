"""Keep private responses behind both verified Desktop terminal transitions."""
import io
from unittest.mock import patch

import hyperv_install as flow
import hyperv_setup as setup
from hyperv_setup_fixture import ANSWER, PASS, POINT, PROMPT, TOKEN, checked, transcript

NOTICE = b"[   12.123456] clocksource: timekeeping watchdog on CPU1: tsc wd-wd read-back delay of 245ns\r\n"
STALE = b"HV_OLD_not-for-output"
FAULTS = {
    1: NOTICE, 2: NOTICE * 16, 3: b"x", 4: b"", 5: b"\r", 6: b"\x1b", 7: b"\x00", 8: b"\xff",
    9: b"[other]\r\n", 10: NOTICE * 17, 11: b"[  1.000000] clocksource: tsc marked unstable\n",
    14: b"x", 27: b"",
}


def measure(scenario):
    second, case = divmod(scenario, 28)
    assert second in (0, 1)
    wire = transcript("install", 0)
    report = b"RECHECK" if second else b"PREVIEW"
    data = wire.data.getvalue()
    start = data.index(b"HV_ARMGUI")
    opening, closing = (b"REKEYS", b"REPRIVATE") if second else (b"KEYS", b"PRIVATE")
    first = data.index(b"HV_ARMRETRY") if second else start
    before, active = data[start:first], data[first:]
    if case in range(15, 25):
        label = opening if case <= 17 else report if case <= 20 else closing
        token = checked(label)
        line = {15: STALE, 16: PROMPT, 17: token, 18: STALE, 19: b"HV_FAILURE",
                20: PROMPT, 21: b"HV_FAILURE", 22: STALE, 23: PROMPT, 24: token}[case]
        active = active.replace(token, line + b"\r\n" + token, 1)
    wire.data = io.BytesIO(before + active)
    extra = -1
    if case in (25, 26):
        tag = checked(closing if case == 25 else opening)
        extra = len(before) + active.index(PROMPT, active.index(tag)) + len(PROMPT)

    class Transport:
        batch = 0
        injected = False
        fault = None

        def write(self, byte):
            assert len(byte) == 1
            line = wire.line
            if byte == b"\n" and b"stty icanon echo" in line:
                self.batch += 1
            if wire.visible and self.batch == second + 1 and not self.injected:
                switch = line.startswith(b"if stty -echo ")
                if ((case == 14 and switch and byte == b"o") or
                        (case == 27 and switch and line.endswith(b"; f") and byte == b"i") or
                        (case in range(1, 14) and not line)):
                    self.injected = True
                    if case == 12:
                        return 0
                    if case == 13:
                        raise BrokenPipeError()
                    assert byte != b"x"
                    self.fault = io.BytesIO(FAULTS[case])
            return wire.write(byte)

        def read(self, count):
            if self.fault is not None:
                assert count == 1
                value = self.fault.read(1)
                if not value:
                    self.fault = None
                    if case in (1, 2):
                        return wire.read(count)
                return value
            result = wire.read(count)
            if wire.data.tell() == extra and not self.injected:
                assert count > 1
                self.injected = True
                result += STALE
            return result

        def flush(self):
            wire.flush()

    pipe, progress = Transport(), io.StringIO()
    port = flow.SerialPort(pipe, "install", progress)
    client = flow.InstallConsole(port, TOKEN)
    client.desktop = True
    try:
        with patch.object(flow.time, "sleep", lambda duration: None):
            assert setup.install(client, PASS, flow.KEY) == POINT
        ok = True
    except (OSError, ValueError):
        ok = False
    assert client.stream is port
    sent = wire.sent.getvalue().splitlines()
    assert all(PASS not in line and ANSWER not in line and line != b"cancel" for line in wire.typed)
    assert sent.count(PASS) == (2 if ok else second)
    assert sent.count(b"cancel") == (1 if ok else second)
    assert sent.count(ANSWER) == int(ok)
    if ok:
        assert not wire.visible and not wire.pending and port.last == "SYNC-prompt"
        for label in (b" PRIVATE ", b" REPRIVATE "):
            assert sum(label + TOKEN in line for line in wire.typed) == 1
    else:
        expected = ("", "", "", "setup-echo", "setup-closed", "setup-line", "setup-escape", "setup-control",
                    "setup-extended", "setup-bracket", "setup-bracket", "setup-bracket", "setup-send", "setup-pipe",
                    "setup-echo", "KEYS-reply-order", "KEYS-reply-order", "KEYS-prompt-order",
                    "REPORT-reply-order", "REPORT-reply", "REPORT-reply-order", "PRIVATE-reply",
                    "PRIVATE-reply-order", "PRIVATE-reply-order", "PRIVATE-prompt-order", "PRIVATE-pending",
                    "KEYS-pending", "setup-closed")[case]
        expected = expected.replace("KEYS", opening.decode()).replace("PRIVATE", closing.decode())
        assert expected and port.last == expected.replace("REPORT", report.decode()), (scenario, port.last)
    if case not in range(15, 25):
        assert pipe.injected == bool(case)
    log = progress.getvalue().encode()
    assert log and all(line in flow.SIGNALS for line in log.splitlines())
    assert all(value not in log for value in (TOKEN, STALE, PASS, POINT, ANSWER, b"HV_FAILURE"))
    return int(ok)
