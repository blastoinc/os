"""Exercise the Desktop disk checks with a synthetic serial stream."""
import hashlib
import io
from unittest.mock import call, patch

import hyperv_install as setup
from hyperv_install_fixture import PROMPT, TOKEN, Wire
import hyperv_setup as gui

BASE = [4, 0, 2048, 1, 0, 0, 0, 0, 0, 20, 7, 0, 0, 0, 0, 0, 0]


def transcript(label, tag, case):
    values = BASE.copy()
    if case == 1:
        values[0] = 2**64 - 1
        values[15:] = [7, 11]
    if 2 <= case <= 9:
        values[(4, 5, 6, 7, 11, 12, 13, 14)[case - 2]] = 1
    raw = b"  " + b"  ".join(str(value).encode("ascii") for value in values)
    raw = {
        10: raw.rsplit(b" ", 1)[0], 11: raw + b" 0", 12: b"-" + raw.lstrip(),
        13: raw.replace(b"0", b"+0", 1), 14: raw.replace(b"4", b"18446744073709551616", 1),
        15: raw.replace(b"0", b"0.0", 1), 16: raw.replace(b"0", b"0x0", 1), 17: b"",
        18: raw.replace(b"0", b"0\x00", 1),
    }.get(case, raw)
    digest = hashlib.sha256(raw + b"\n").hexdigest().encode("ascii")
    if case == 19:
        # Dropping the leading digit of a ten must not authorize a zero.
        change = raw.split()
        change[4] = b"10"
        raw = b" ".join(change)
        digest = hashlib.sha256(raw + b"\n").hexdigest().encode("ascii")
        change[4] = b"0"
        raw = b" ".join(change)
    token = b"0" * 32 if case == 20 else TOKEN
    name = (b"AFTERIO" if tag == b"BEFOREIO" else b"BEFOREIO") if case == 21 else tag
    first = b"HV_" + label + b"_" + TOKEN
    if case == 22:
        first = b"HV_FAILURE"
    second = b"HV_" + name + b"_" + token + b" " + digest + b" " + raw
    lines = [first, PROMPT, second, PROMPT]
    if case == 23:
        lines[2] = b"HV_FAILURE"
    elif case == 24:
        lines.insert(2, PROMPT)
    elif case == 25:
        lines.insert(3, second)
    elif case == 26:
        lines.pop()
    elif case == 27:
        lines[2] = second.split(b" ", 1)[0]
    elif case == 28:
        lines[2] = b"echo " + second
    elif case == 29:
        lines.pop(1)
    return b"\r\n".join(lines) + (b"" if lines[-1] == PROMPT else b"\r\n")


def measure(scenario):
    if not 0 <= scenario < 60:
        raise AssertionError("Unknown disk check")
    after, case = divmod(scenario, 30)
    label, tag = (b"NOCHANGE", b"AFTERIO") if after else (b"BLANK", b"BEFOREIO")
    wire, progress = Wire("install", 0), io.StringIO()
    wire.data = io.BytesIO(transcript(label, tag, case))
    if case == 0:
        wire.read = lambda size: wire.data.read(1)
    elif case == 1:
        wire.read = wire.data.read
    session = setup.InstallConsole(setup.SerialPort(wire, "install", progress), TOKEN)
    session.desktop = True
    with patch.object(setup.time, "sleep") as pause:
        try:
            gui.check_disk(session, label)
        except ValueError:
            report = progress.getvalue().encode()
            assert TOKEN not in report and b"/dev/" not in report
            if 2 <= case <= 19:
                suffix = ("writes" if case <= 5 else "discards" if case <= 9 else
                          "format" if case <= 18 else "checksum")
                assert setup.failure_hint(report) == "Last installation step install " + tag.decode() + "-" + suffix
            if case == 22:
                assert b"/sys/block/" not in wire.sent.getvalue()
            return 0
    first, second = wire.sent.getvalue().splitlines()
    assert b"layout=$(lsblk -nrpo NAME /dev/sda)" in first and b'test "$layout" = /dev/sda' in first
    assert b"cat /sys/block/sda/stat" in second and b"sha256sum" in second
    assert tag + b" " + TOKEN in second and wire.data.read() == b""
    assert pause.call_args_list.count(call(0.020)) == len(first) + len(second) + 2
    assert session.stream.last == tag.decode() + "-prompt"
    return 1
