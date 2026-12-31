"""Exercise strict Hyper-V recovery rows with a synthetic serial link."""
import io
from unittest.mock import patch

import hyperv_install as setup
from hyperv_setup_restore_fixture import (ANSWER, BACKUP, CANCEL, DISK, DONE, ENTRY, FINISH,
                                          HEADER, POINT, PROMPT, TOKEN, RestoreWire, exchange)

CRLF = b"\r\n"
DOUBLE = b"\r\r\n"
CLOCK = (b"[   32.420001] clocksource: timekeeping watchdog on CPU1: "
         b"hyperv_clocksource_tsc_page wd-wd read-back delay of 140000ns\r\n")
SKIPPED = b"[   32.420002] clocksource: wd-tsc-wd read-back delay of 140000ns, clock-skew test skipped!\n"
CLEAN = CRLF + HEADER + CRLF + ENTRY + CRLF


class ListingWire(RestoreWire):
    def __init__(self, batch, case):
        sequence = [*exchange(False, 0), CANCEL, PROMPT, *exchange(True, 0), BACKUP, FINISH, DONE, PROMPT]
        super().__init__(sequence, batch)
        raw = self.data.getvalue()
        assert raw.count(PROMPT + CLEAN + PROMPT) == 1
        body = variants()[case]
        self.data = io.BytesIO(raw.replace(PROMPT + CLEAN + PROMPT, PROMPT + body + PROMPT))
        # A notice during echo and the subsequent listing share one allowance.
        self.notice = io.BytesIO(CLOCK if case in (9, 12) else b"")

    def read(self, size):
        if self.pending and len(self.typed) == 1 and len(self.line) == 1:
            assert size == 1
            if byte := self.notice.read(1):
                return byte
        return super().read(size)


def variants():
    header = HEADER + CRLF
    record = ENTRY + CRLF
    between = CRLF + header
    before = CRLF
    last = header + record
    # Either terminal layer can add a carriage return to a clock notice.
    delay = CLOCK.removesuffix(CRLF) + DOUBLE
    skipped = SKIPPED.removesuffix(b"\n") + DOUBLE
    return (
        CLEAN,
        last,
        CLEAN.replace(CRLF, b"\n"),
        CLEAN.replace(CRLF, DOUBLE),
        before + HEADER + DOUBLE + record,
        between + ENTRY + DOUBLE,
        CLOCK + CLEAN,
        before + SKIPPED + last,
        between + CLOCK + record,
        before + CLOCK * 15 + last,
        between + SKIPPED * 16 + record,
        before + delay * 8 + header + skipped * 8 + record,
        before + CLOCK * 16 + last,
        before + delay * 8 + header + skipped * 9 + record,
        before + CRLF + last,
        between + CRLF + record,
        before + b"\r" + DOUBLE + last,
        before + HEADER + b"\r" + DOUBLE + record,
        between + ENTRY + b"\r" + DOUBLE,
        before + HEADER[:7] + b"\r" + HEADER[7:] + CRLF + record,
        between + ENTRY[:-2] + b"\r" + ENTRY[-2:] + CRLF,
        CLOCK.replace(b"CPU1", b"CPU-1") + last,
        between + SKIPPED.replace(b"skipped!", b"failed!") + record,
        before + CLOCK[:-2] + last,
        before + CLOCK + b"HV_FAILURE\n" + last,
        before + CLOCK + b"> " + last,
        before + CLOCK + PROMPT + last,
        before + CLOCK + header.replace(b"sda", b"sdb") + last,
        between + SKIPPED + header + record,
        between + CLOCK + record + record,
        before + b"x" * 257 + last,
        before + b"x" * 65537 + CRLF + last,
    )


def trial(case, size):
    wire = ListingWire(size, case)
    trace = io.StringIO()
    port = setup.SerialPort(wire, "recover", trace)
    session = setup.InstallConsole(port, TOKEN)
    session.desktop = True
    with patch.object(setup.time, "sleep"):
        try:
            setup.recover(session, POINT)
            passed = True
        except (OSError, ValueError):
            passed = False
    assert session.stream is port and not wire.notice.read()
    events = trace.getvalue().encode()
    assert events and all(s in setup.SIGNALS for s in events.splitlines())
    assert not any(s in events for s in (TOKEN, POINT, DISK, ANSWER, b"clocksource", b"HV_", b"/dev/"))
    sent = wire.sent.getvalue().splitlines()
    assert sent[2] == b"blasto-install --checkpoints" + setup.FAIL
    assert all(b"--restore" not in cmd and ANSWER not in cmd for cmd in wire.typed)
    if passed:
        assert port.last == "SYNC-prompt" and not wire.visible and not wire.pending
        assert sent[7] == b"" and sent[14] == ANSWER and len(sent) == 15
    else:
        assert not any(not line or b"WAITDISK" in line or b"--restore" in line for line in sent)
        assert ANSWER not in sent
    return int(passed), port.last


def measure(scenario):
    batch, case = divmod(scenario, 32)
    assert batch in (0, 1) and len(variants()) == 32
    passed, last = trial(case, (1, 4096)[batch])
    assert passed == (case < 12)
    if case in (12, 13):
        assert last == "listing-clock"
    elif case in (14, 21, 23, 27):
        assert last == "listing-disk"
    elif case in (15, 22, 28):
        assert last == "listing-entry"
    elif case == 24:
        assert last == "listing-read"
    elif case == 29:
        assert last == "match-prompt"
    elif not passed:
        assert last == "listing-format"
    return passed
