"""Exercise readback, bounded replacement and byte-for-byte reassembly."""
import base64
import io
import subprocess

from hyperv_console_fixture import Serial, TOKEN
from hyperv_input import BLOCKS, InputConsole, program, window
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
    window(InputConsole(wire, TOKEN, None))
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


def trial(case):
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
    guest = InputConsole(wire, TOKEN, log)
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
    assert 0 <= scenario <= 35
    try:
        trial(scenario)
    except ValueError:
        return 0
    return 1
