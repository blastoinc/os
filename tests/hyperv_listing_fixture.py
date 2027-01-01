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
START = b"HV_ROWS_" + TOKEN
CLEAN = CRLF + START + CRLF + HEADER + CRLF + ENTRY + CRLF
STAMP = b"[   18.112788] "
CAPACITY = STAMP + b"loop1: detected capacity change from 0 to 50331648" + CRLF
SCAN = STAMP + b" loop1: p1 p2" + CRLF
DEVICE = (STAMP + b"BTRFS: device fsid " + DISK +
          b" devid 1 transid 41 /dev/loop1p2 (259:2) scanned by mount (768)" + CRLF)
MOUNT = STAMP + b"BTRFS info (device loop1p2): first mount of filesystem " + DISK + CRLF


class ListingWire(RestoreWire):
    def __init__(self, batch, case, body):
        sequence = [*exchange(False, 0), CANCEL, PROMPT, *exchange(True, 0), BACKUP, FINISH, DONE, PROMPT]
        super().__init__(sequence, batch)
        raw = self.data.getvalue()
        assert raw.count(PROMPT + CLEAN + PROMPT) == 1
        if body is None:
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
    before = CRLF + START + CRLF
    between = before + header
    last = header + record
    full = START + CRLF + last
    # Either terminal layer can add a carriage return to a clock notice.
    delay = CLOCK.removesuffix(CRLF) + DOUBLE
    skipped = SKIPPED.removesuffix(b"\n") + DOUBLE
    return (
        CLEAN,
        full,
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
        b"\r" + DOUBLE + full,
        before + HEADER + b"\r" + DOUBLE + record,
        between + ENTRY + b"\r" + DOUBLE,
        before + HEADER[:7] + b"\r" + HEADER[7:] + CRLF + record,
        between + ENTRY[:-2] + b"\r" + ENTRY[-2:] + CRLF,
        before + CLOCK.replace(b"CPU1", b"CPU-1") + last,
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
        CRLF + CAPACITY + full,
        CRLF + SCAN + full,
        CRLF + DEVICE + full,
        CRLF + DEVICE.replace(b"fsid " + DISK, b"label BLASTO_SYSTEM") + full,
        CRLF + MOUNT + full,
        CRLF + CAPACITY + SCAN + DEVICE + MOUNT + full,
        CRLF + CLOCK + CAPACITY + delay + SCAN + MOUNT + full,
        CRLF + MOUNT * 32 + full,
        CRLF + MOUNT * 33 + full,
        CRLF + b"unexpected" + CRLF + full,
        CRLF + START.replace(TOKEN, b"1" * 32) + CRLF + full,
        before + full,
        CRLF + last,
        CRLF + header + full,
        CRLF + record + full,
        CRLF + CRLF + full,
        CRLF + b"HV_ARMCONFIRM" + CRLF + full,
        CRLF + PROMPT + full,
        CRLF + b"> " + full,
        CRLF + b"HV_FAILURE" + CRLF + full,
        CRLF + MOUNT.replace(b"info", b"warning") + full,
        CRLF + MOUNT.replace(b"info", b"error") + full,
        CRLF + DEVICE.replace(b"loop1p2", b"loop1p1") + full,
        CRLF + CAPACITY[:-2] + b"x" + CRLF + full,
        CRLF + MOUNT[:-2] + b" " + HEADER + CRLF + full,
        CRLF + MOUNT[:-2] + b" " + POINT + CRLF + full,
        CRLF + MOUNT[:-2] + b" failed" + CRLF + full,
        CRLF + SCAN[:-2] + b" p3" + CRLF + full,
        before + MOUNT + last,
        between + CAPACITY + record,
        before + last + MOUNT,
        CRLF + MOUNT[:-2] + b"x" * 257 + CRLF + full,
        CRLF + DEVICE.replace(b"fsid " + DISK, b"label BLASTO-SYSTEM") + full,
    )


def trial(case, size, body=None):
    wire = ListingWire(size, case, body)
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
    assert not any(s in events for s in (TOKEN, POINT, DISK, ANSWER, b"clocksource", b"HV_", b"/dev/", b"BTRFS", b"loop1", b"state E", b"crc32c", b"unmount"))
    sent = wire.sent.getvalue().splitlines()
    assert sent[2] == setup.listing_command(TOKEN)
    assert all(b"--restore" not in cmd and ANSWER not in cmd for cmd in wire.typed)
    if passed:
        assert port.last == "SYNC-prompt" and not wire.visible and not wire.pending
        assert sent[7] == b"" and sent[14] == ANSWER and len(sent) == 15
    else:
        assert not any(not line or b"WAITDISK" in line or b"--restore" in line for line in sent)
        assert ANSWER not in sent
    return int(passed), port.last


def capture(case):
    # Exercise the public command itself. Replace only its final two arguments
    # with a harmless data producer. Do not run an installer or use sudo.
    import shlex
    import subprocess
    import sys

    line = setup.listing_command(TOKEN)
    assert line.endswith(setup.FAIL) and b"\n" not in line
    args = shlex.split(line.removesuffix(setup.FAIL).decode("ascii"))
    assert args[:3] == ["python3", "-IS", "-c"]
    assert args[4:] == [TOKEN.decode(), "blasto-install", "--checkpoints"]
    valid = HEADER + b"\n" + ENTRY + b"\n"
    data, rc = ((valid, 0), (b"x" * 4095 + b"\n", 0), (valid + ENTRY + b"\n", 0),
                (MOUNT + valid, 0), (b"", 0), (valid, 1), (valid[:-1], 0),
                (b"x" * 4096 + b"\n", 0))[case]
    producer = "import sys;sys.stdout.buffer.write(" + repr(data) + ");sys.exit(" + str(rc) + ")"
    cmd = [sys.executable, *args[1:5], sys.executable, "-IS", "-c", producer]
    result = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    assert not result.stderr
    if case < 4:
        # Extra records and notices produced by the command remain visible to
        # the strict row parser. They cannot become preamble notices.
        assert result.returncode == 0 and result.stdout == START + b"\n" + data
    else:
        assert result.returncode == 1 and not result.stdout
    return int(result.returncode == 0)


def measure(scenario):
    batch, case = divmod(scenario, 32)
    assert batch in (0, 1)
    return check(case, (1, 4096)[batch])


def check(case, size):
    assert len(variants()) == 65
    passed, last = trial(case, size)
    assert passed == (case < 12 or 32 <= case < 40), (case, last)
    if case == 40:
        assert last == "listing-limit"
    elif case in (41, 42, 44, 45, 46, 47, 48):
        assert last == "listing-start"
    elif case in range(52, 60) or case == 64:
        assert last == "listing-notice"
    elif case in (12, 13):
        assert last == "listing-clock"
    elif case in (14, 21, 23, 27, 43, 60):
        assert last == "listing-disk"
    elif case in (15, 22, 28, 61):
        assert last == "listing-entry"
    elif case in (24, 51):
        assert last == "listing-read"
    elif case in (29, 62):
        assert last == "match-prompt"
    elif not passed:
        assert last == "listing-format"
    return passed


def rescue_trial(scenario):
    # Use synthetic IDs throughout. The eight lines in the second case
    # follow the observed read-only sequence including optional discard.
    device = DEVICE.replace(b"fsid " + DISK, b"label BLASTO_SYSTEM")
    info = STAMP + b"BTRFS info (device loop1p2"
    checksum = info + b"): using crc32c (crc32c-intel) checksum algorithm" + CRLF
    state = info + b" state E): "
    replay = state + b"disabling log replay at mount time" + CRLF
    discard = state + b"turning on async discard" + CRLF
    tree = state + b"enabling free space tree" + CRLF
    close = state + b"last unmount of filesystem " + DISK + CRLF
    rows = (SCAN, device, MOUNT, checksum, replay, discard, tree, close)
    group = b"".join(rows)
    other = b"00000000-1111-2222-3333-444444444444"
    assert DISK != other

    def change(row, value):
        assert group.count(row) == 1 and row != value
        return group.replace(row, value)

    cases = {
        41: (change(device, DEVICE).replace(discard, b""),),
        42: (group.replace(b"crc32c-intel", b"crc32c-arm64-hw"),),
        43: (CAPACITY + group,),
        44: (change(discard, b""),),
        45: (change(discard, CLOCK + discard + SKIPPED),),
        46: (group.replace(CRLF, b"\n"),),
        47: (group.replace(CRLF, DOUBLE),),
        48: tuple(group.replace(b"loop1", loop) for loop in (b"loop0", b"loop9999")),
        49: (group.replace(b"crc32c-intel", b"crc32c-generic"),),
        50: (CLOCK * 8 + group + SKIPPED * 8,),
        51: tuple(group.replace(b"state E", b"state " + s) for s in (b"M", b"EA", b"ES", b"EE")) +
            tuple(group.replace(b"BTRFS info", b"BTRFS " + s) for s in (b"error", b"warning")),
        52: (group.replace(DISK, other),),
        53: tuple(change(row, b"") for row in rows if row != discard),
        54: (replay, tree, close, discard),
        55: (change(replay, discard + replay), change(tree, tree + tree), change(tree, tree + replay),
             change(tree, tree + discard), group.replace(discard + tree, tree + discard)),
        56: tuple(change(row, row.replace(b"loop1", b"loop2")) for row in rows) +
            (CAPACITY.replace(b"loop1", b"loop2") + group,),
        57: (change(close, close.replace(DISK, other)),),
        58: (change(device, DEVICE.replace(DISK, other)),),
        59: (group + SCAN, group * 2, MOUNT + group),
        60: tuple(change(tree, tree[:-2] + b" " + s + CRLF)
                  for s in (b"failed", b"warning", START, POINT, HEADER, b"> ", b"extra")) +
            (group.replace(b"enabling free space tree", b"ignoring data csums"),),
        61: (group.replace(b"crc32c-intel", b"other"), group.replace(b"using crc32c", b"using other")),
        62: (CLOCK * 16 + group + SKIPPED,),
        63: (replay, tree, close),
    }
    rejected = {51: "listing-notice", 52: "listing-volume", 60: "listing-notice",
                62: "listing-clock", 63: "listing-disk"}
    readings = set()
    for sample in cases[scenario]:
        body = CLEAN.replace(HEADER, sample + HEADER) if scenario == 63 else CRLF + sample + CLEAN[len(CRLF):]
        for size in (1, 4096):
            readings.add(trial(0, size, body))
    assert len(readings) == 1, (scenario, readings)
    value, stage = readings.pop()
    if not value:
        assert stage == rejected.get(scenario, "listing-rescue"), (scenario, stage)
    return value


def boundary(scenario):
    if 41 <= scenario <= 63:
        return rescue_trial(scenario)
    if 33 <= scenario < 41:
        return capture(scenario - 33)
    assert 0 <= scenario < 33
    one, batch = (check(32 + scenario, size) for size in (1, 4096))
    assert one == batch
    return one
