"""Exercise readback, bounded replacement and byte-for-byte reassembly."""
import base64
import io
import subprocess
from unittest.mock import patch

from hyperv_console import PacedPort

from hyperv_console_fixture import Serial, TOKEN
from hyperv_input import BLOCKS, InputConsole, failure_hint, program, window
from hyperv_input_fixture import copies


PROMPT = b"blasto@desktop:~$ "


def replace_slot(rows, slot, count, *, empty=False):
    # Keep the original body only in the last response.
    old = rows[slot * 2]
    head, data = old.split(b":")
    replies = []
    for attempt in range(count + 1):
        key = head.replace(b"0_" + TOKEN, b"%d_" % attempt + TOKEN)
        body = data if attempt == count else (b"" if empty else data[1:])
        replies.extend((key + b":" + body, PROMPT))
    rows[2 * slot:2 * slot + 2] = replies


def actual_entry():
    data = base64.b64encode(program())
    rows = []
    for i in range(0, len(data), 640):
        label = BLOCKS[i // 640]
        slot_rows = copies(label, data[i:i + 640], PROMPT)
        if i == 0:
            replace_slot(slot_rows, 4, 1)
        rows.extend(slot_rows + [b"HV_" + label + b"_" + TOKEN, PROMPT])
    rows.extend((b"HV_SOURCE_" + TOKEN, PROMPT))
    wire = Serial(28)
    wire.inbox = io.BytesIO(b"\r\n".join(rows))
    window(InputConsole(wire, TOKEN, None, slot_wait=lambda seconds: None))
    # One extra write to the same slot. Drop the first byte on the first
    # attempt, then verify the exact bytes that would have gone to Python.
    lines = wire.sent.splitlines()
    assert lines[4] == lines[5].replace(b"PARTA41", b"PARTA40")
    first, rest = lines[4].split(b"=", 1)
    lines[4] = first + b"=" + rest[1:]
    assert lines[-1].startswith(b'printf "%s" "$blasto_gtk" | base64 -d | timeout ')
    lines[-1] = lines[-1].split(b" | timeout ")[0]
    assert all(b"python3" not in line for line in lines)
    r = subprocess.run(["bash", "--norc"], input=b"\n".join(lines), env={"PATH": "/usr/bin:/bin"},
                       capture_output=True, check=True, timeout=10)
    assert r.stdout.split(b"\nHV_SOURCE_" + TOKEN + b"\n")[-1] == program()
    assert b"HV_FAILURE" not in r.stdout and not r.stderr


def serial_clock(case):
    # Model a UART that refuses a byte while its receive register is busy.
    # Keep both the underlying PacedPort and the input worker on the path.
    data = b"Ab/c+02p" * (16 if case == 36 else 17 if case == 37 else 80 if case == 38 else 1)
    label = b"PARTB"
    rows = copies(label, data, PROMPT)
    if case in (39, 48):
        replace_slot(rows, 0, 3 if case == 48 else 1)
    if case == 44:
        rows[0] = rows[0].replace(TOKEN, b"1"*32)
    if case == 45:
        rows[0] += b"!"
    if case == 46:
        rows.pop(1)
    if case == 47:
        rows.insert(1, rows[0])
    if case == 49:
        rows.insert(0, PROMPT)
    if case == 50:
        rows[0] = rows[0].replace(b"PARTB00", b"PARTB01")
    now = 0
    writes = []
    pauses = []

    def regular(seconds):
        nonlocal now
        assert seconds == 0.010
        now += 10

    def slot(seconds):
        nonlocal now
        assert seconds == 0.020
        pauses.append(now)
        now += 20

    class Register(Serial):
        def write(self, raw):
            assert len(raw) == 1
            if case == 40 and now == 60:
                raise OSError("private port details")
            if case == 41 and now == 30:
                return 0
            if writes and case != 51:
                assert now - writes[-1] >= 30
            writes.append(now)
            return super().write(raw)

        def flush(self):
            if case == 42:
                raise OSError("private flush")
            super().flush()

        def read(self, count):
            if case == 43:
                raise OSError("private reply")
            return super().read(count)

    wire = Register(28)
    wire.inbox = io.BytesIO(b"\r\n".join(rows) + b"\r\n")
    log = io.StringIO()
    guest = InputConsole(PacedPort(wire), TOKEN, log, slot_wait=slot)
    with patch("hyperv_console.time.sleep", regular):
        if case == 51:
            guest.send(b"true")
            assert wire.sent == b"true\n" and not pauses and now == 50
            return
        try:
            result = guest.copy_block(label, b"blasto_gtk+=" + data)
        except (OSError, ValueError):
            hint = failure_hint(log.getvalue().encode())
            reason = {40: "write", 41: "write", 42: "write", 43: "reply", 44: "tag",
                      45: "value", 46: "prompt", 47: "prompt", 48: "damaged",
                      49: "tag", 50: "tag"}[case]
            assert hint == "Last virtual input step slot-" + reason, (case, hint)
            assert all(key not in log.getvalue() for key in ("private", TOKEN.decode(), data.decode()))
            assert b"blasto_gtk" not in wire.sent
            assert len(wire.sent.splitlines()) == (3 if case == 48 else 1)
            raise ValueError("Refused an incomplete transfer") from None
    count = (len(data) + 127) // 128
    assert result == b"blasto_gtk+=" + b"".join(b"$blasto_p%d" % i for i in range(count))
    assert len(wire.sent.splitlines()) == count + (case == 39)
    assert len(wire.sent) == len(writes) == len(pauses)
    assert writes == list(range(0, len(wire.sent)*30, 30))
    assert pauses == [i + 10 for i in writes]
    assert now == len(wire.sent)*30


def trial(case):
    if case >= 36:
        return serial_clock(case)
    if case == 35:
        return actual_entry()
    label = b"PARTB" if case in (1, 23, 28) else b"VMA"
    data = b"Ab/c+02p" * (80 if label == b"PARTB" else 48)
    if case == 2:
        data = b"AQ=="
    rows = copies(label, data, PROMPT)
    prefix = b"blasto_gtk+=" if label == b"PARTB" else b"blasto_gtk="
    if case in (3, 4, 5, 6, 13, 28, 34):
        replace_slot(rows, 2 if case == 28 else 0, {4: 2, 5: 3, 34: 3}.get(case, 1), empty=case == 6)
        if case == 13:
            rows[2] = rows[2].replace(b"VMA01", b"VMA00")
    elif case in (7, 8):
        rows[0] = rows[0][:-1] + (b"!" if case == 7 else b"QQ")
    elif 9 <= case <= 12:
        rows[0] = rows[0].replace(b"VMA00_" + TOKEN, (b"VMA00_" + b"1"*32, b"VMB00_" + TOKEN,
                                  b"VMA10_" + TOKEN, b"VMA01_" + TOKEN)[case - 9])
    elif case == 14:
        rows.insert(1, rows[0])
    elif case == 15:
        rows.pop(1)
    elif case == 16:
        rows.pop(0)
    elif case == 17:
        rows = []
    elif 18 <= case <= 20:
        rows.insert(1, (b"HV_FAILURE", b"Kernel panic", b"UEFI Interactive Shell")[case - 18])
    elif 21 <= case <= 24:
        data = (b"", data + b"AAAA", data + b"AAAA", b"abc; echo unsafe")[case - 21]
    elif case == 25:
        prefix = b"blasto_gtk+="
    elif case == 26:
        label = b"VMB"
    elif case == 27:
        label = b"UNLISTED"
    elif case == 29:
        rows[1] = b"\x1b[?2004h" + PROMPT
    elif case == 30:
        rows[0] = b"printf HV_%s_%s:%s VMA00 " + TOKEN + b" " + data[:128]
    elif case == 32:
        rows[2] = rows[0]
    elif case == 33:
        rows.insert(0, b"HV_VMA00_" + TOKEN[:-1])
    wire = Serial(38 if case == 31 else 28)
    wire.inbox = io.BytesIO((b"\n" if case == 29 else b"\r\n").join(rows))
    log = io.StringIO()
    guest = InputConsole(wire, TOKEN, log, slot_wait=lambda seconds: None)
    if case == 34:
        try:
            guest.check(label, prefix + data)
        except ValueError:
            assert len(wire.sent.splitlines()) == 3
            assert b"blasto_gtk" not in wire.sent and b"sha256sum" not in wire.sent
            return
        raise AssertionError("Damaged data was accepted")
    try:
        result = guest.copy_block(label, prefix + data)
    finally:
        if 21 <= case <= 27 or case == 31:
            assert not wire.sent
        assert TOKEN not in log.getvalue().encode() and "Ab/c" not in log.getvalue()
    count = (len(data) + 127) // 128
    attempts = 2 if case == 4 else int(case in (3, 6, 28))
    assert log.getvalue().count("slot-retry") == attempts
    assert result == prefix + b"".join(b"$blasto_p%d" % i for i in range(count))
    assert len(wire.sent.splitlines()) == count + attempts
    assert all(len(line) <= 230 for line in wire.sent.splitlines())


def measure(scenario):
    assert 0 <= scenario <= 51
    try:
        trial(scenario)
    except ValueError:
        return 0
    return 1
