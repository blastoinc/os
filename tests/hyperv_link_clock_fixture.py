"""Model a clocksource diagnostic between an input byte and its terminal echo."""
from io import StringIO

import hyperv_link as link


STAMP = b"[  377.251478] clocksource: "
FIRST = STAMP + b"timekeeping watchdog on CPU0: hpet wd-wd read-back delay of 1532842ns\r\n"
SECOND = STAMP + b"wd-tsc-wd read-back delay of 1432335ns, clock-skew test skipped!\r\n"
TOKEN = b"f" * 32


def transcript(case):
    # Vary both forms independently. The two lines can straddle a key echo.
    samples = (
        b"", FIRST, SECOND, FIRST + SECOND, FIRST.replace(b"\r", b""),
        FIRST.replace(b"hpet", b"acpi_pm"), SECOND.replace(b"tsc", b"hyperv_clocksource_tsc_page"),
        SECOND.replace(b"tsc", b"hyperv_clocksource_msr"), SECOND.replace(b"tsc", b"kvm-clock"),
        FIRST + SECOND, FIRST, FIRST.replace(b"CPU0", b"CPUx"),
        FIRST.replace(b"1532842", b"-1"), SECOND.replace(b"skipped!", b"failed!"),
        FIRST.replace(b"hpet", b"unknown"), FIRST.replace(b".251478", b".2"),
        b"[" + b"x" * 190 + b"\n", FIRST.rstrip(), FIRST + b"HV_FAILURE\n",
        STAMP + b"Marking clocksource 'tsc' as unstable\n", FIRST, SECOND, FIRST + SECOND, FIRST,
    )
    limit = 8 if case == 9 else 17 if case == 10 else 1

    class Wire:
        sent = b""
        pending = b""

        def write(self, data):
            assert (not self.pending or case == 22) and len(data) == 1
            self.sent += data
            if data == b"\n":
                if case != 23:
                    self.pending = b"\r\nHV_KIND_" + TOKEN + b"\r\nblasto@test:~$ "
                return 1
            if len(self.sent) <= limit:
                self.pending = samples[case]
                if case == 20:
                    return 1
                if case == 21:
                    data = b"x"
                if case == 22:
                    data += data
            self.pending += data
            return 1

        def flush(self):
            pass

        def read(self, size):
            data, self.pending = self.pending[:size], self.pending[size:]
            return data

    wire, notes = Wire(), StringIO()
    port = link.EchoPort(wire)
    console = link.TypedConsole(port, TOKEN, "left", notes)
    try:
        console.check(b"KIND", b"true")
    except ValueError:
        assert case >= 10
        if case == 23:
            assert wire.sent.endswith(b"\n") and console.phase == "KIND-reply"
        else:
            assert b"\n" not in wire.sent and len(wire.sent) == {10: 17, 22: 2}.get(case, 1)
        return 0
    finally:
        assert all(line in link.NOTES for line in notes.getvalue().encode().splitlines())
        assert b"clocksource" not in notes.getvalue().encode()
    assert not wire.pending and wire.sent.count(b"\n") == 1
    assert port.clock_lines == {0: 0, 3: 2, 9: 16}.get(case, 1)
    return 1


def fault(index):
    side, mode = divmod(index, 8)
    end = ("pending", "closed", "line", "line", "echo", "pipe", "send", "echo")[mode]
    secret = b"do-not-log-guest-data"

    class Wire:
        sent = b""

        def write(self, data):
            if mode == 5:
                raise OSError(secret.decode())
            if mode == 6:
                return 0
            self.sent += data
            return len(data)

        def flush(self):
            pass

        def read(self, size):
            assert size == 1
            return {1: b"", 2: b"\r", 3: b"\n", 4: b"!", 7: secret}[mode]

    wire, status = Wire(), StringIO()
    session = link.TypedConsole(link.EchoPort(wire), b"a" * 32, ("left", "right")[side], status)
    if mode == 0:
        session.buffer = secret
    try:
        session.check(b"KIND", b"true")
    except (OSError, ValueError):
        assert wire.sent == (b"" if mode in (0, 5, 6) else b"i")
        notes = status.getvalue().encode()
        assert secret not in notes and all(line in link.NOTES for line in notes.splitlines())
        hint = link.failure_hint(secret, notes + b"BLASTO_PAIR_left KIND-" + secret)
        names = ["unknown", "unknown"]
        names[side] = "KIND-" + end
        assert hint == f"Last private link steps left {names[0]} and right {names[1]}"
        return 0
    raise AssertionError("Unverified line sent")


def measure(scenario):
    if scenario < 24:
        return transcript(scenario)
    return fault(scenario - 24)
