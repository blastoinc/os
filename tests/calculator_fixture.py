"""Exercise offline Calculator checks without starting a guest or opening a display."""
from hashlib import sha256
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

import calculator_disc as disc
import calculator_guest as guest

NONCE = "b" * 32


def media(directory, case):
    folder = directory / ("test,extra" if case == 25 else "test")
    folder.mkdir()
    path = folder / "calculator.iso"
    original = b"verified content"
    expected = sha256(original).hexdigest()
    data = {12: original + b"!", 13: original[:-1], 14: b"X" + original[1:],
            17: b"changed", 24: b""}.get(case, original)
    path.write_bytes(data)
    if case in (15, 23):
        other = path.rename(folder / "other")
        path.symlink_to(other)
    if case == 22:
        (folder / "other").hardlink_to(path)
    if case <= 15:
        return disc.checked(path, len(original), expected) == original
    args = disc.attach(folder, expected, profile="core" if case == 18 else "desktop", live=case == 20,
                       network=["-nic", "user" if case == 19 else "none"], other=case == 21)
    return (args == ["-drive", f"if=none,format=raw,readonly=on,id=calculator,file={path}",
                     "-device", "virtio-blk-pci,addr=0x7,drive=calculator,serial=BLASTO-CALC"])


def shortcut(home, case):
    desktop = home / "Desktop"
    if case == 37:
        (home / "other").mkdir()
        desktop.symlink_to(home / "other")
    else:
        desktop.mkdir()
    path = desktop / "galculator.desktop"
    package = home / "publisher"
    original = b"entry" * (14000 if case == 42 else 1)
    fingerprint = sha256(original).hexdigest()
    package.write_bytes(b"changed" if case == 33 else original)
    package.chmod(0o664 if case == 41 else 0o644)
    path.write_bytes(b"changed" if case in (33, 34) else original)
    path.chmod({38: 0o755, 39: 0o600}.get(case, 0o700))
    if case == 35:
        path.symlink_to(path.rename(desktop / "copy"))
    if case == 36:
        (home / "copy").hardlink_to(path)
    with patch.object(guest, "SHORTCUT_HASH", fingerprint):
        return guest.launcher(home, package, os.getuid() + (case == 40)) == path


class TestSerial:
    def __init__(self, *steps):
        self.steps = iter(steps)
        self.requests = []

    def send(self, command):
        self.requests.append(command)

    def wait(self, pattern):
        if pattern == b"BLASTO_COMMON_OK":
            return
        result = re.search(pattern, b"\r\nBLASTO_CALC " + next(self.steps) + b"\r\n")
        if not result:
            raise ValueError("Missing request")
        return result


def protocol(case):
    prefix = NONCE.encode() + b" "
    if case < 57:
        message = {54: b"c" * 32 + b" ADD", 55: prefix + b"DONE", 56: prefix + b"ADD OTHER"}
        guest.signal(TestSerial(message.get(case, prefix + b"ADD")), NONCE.encode(), "ADD")
        return True
    serial = TestSerial(*(prefix + action for action in (b"ADD", b"MULTIPLY", b"CLOSE", b"DONE"))
                        if case == 57 else [prefix + b"MULTIPLY"])
    sent = []
    with patch.object(guest.secrets, "token_hex", return_value=NONCE), patch.object(guest.time, "sleep"):
        try:
            guest.check(serial, sent.append, b" || exit 1")
        except ValueError:
            if sent:
                raise AssertionError("Keys sent before checking the nonce and stage")
            raise
    expected = ["1", "2", "kp_add", "3", "0", "ret", "ctrl+c",
                "esc", "7", "kp_multiply", "8", "ret", "ctrl+c", "ctrl+q"]
    return (len(serial.requests) == 1 and b"timeout 180 python3 -Iu - " in serial.requests[0]
            and sent == [{"execute": "send-key", "arguments": {"keys": [
                {"type": "qcode", "data": code} for code in key.split("+")], "hold-time": 90}}
                         for key in expected])


def commands(case):
    serial = TestSerial()
    failure = b" || exit 1"
    if case == 59:
        disc.connect(serial, failure)
        required = (b"signed-by=/usr/share/keyrings/debian-archive-keyring.pgp", b"/sys/class/net",
                    b"/sys/class/block/vdb/ro", b"ro,nodev,nosuid,noexec", b"mount --bind", disc.ORIGINAL)
        if b"trusted=yes" in serial.requests[0] or b"https:" in serial.requests[0]:
            return False
    elif case == 60:
        disc.disconnect(serial, failure)
        required = (b"umount /usr/lib/blasto/common.list", b"umount /run/blasto-calc", disc.ORIGINAL)
    else:
        disc.marker(serial, failure, {61: "installed", 62: "restored"}.get(case, "install"))
        required = ((b"set -C", b"printf preserved") if case == 61 else
                    (b"after-calculator", guest.SHORTCUT_HASH.encode(), b"test ! -e /usr/bin/galculator"))
    return (len(serial.requests) == 1 and serial.requests[0].endswith(failure)
            and all(needle in serial.requests[0] for needle in required))


def measure(arch, case):
    try:
        if case < 9:
            disc.choose("core" if case == 2 else "desktop",
                        {1: "restored", 3: "install"}.get(case, "installed"), case != 4, case != 5,
                        case != 6, "internet" if case == 7 else "offline", case == 8)
        elif case < 11:
            names = disc.paths("other" if case == 10 else arch)
            return int(set(names) <= disc.PINS.keys() and disc.INDEX.format(arch) in names
                       and disc.APP.format(arch) in names and disc.RELEASE in names
                       and (disc.QUAD in names) == (arch == "amd64") and len(names) == 3 + (arch == "amd64"))
        elif case < 26:
            with TemporaryDirectory() as tmp:
                return int(media(Path(tmp).resolve(), case))
        elif case < 32:
            guest.eligible(0 if case == 27 else 1000, "root" if case == 28 else "blasto",
                           "none" if case == 29 else "qemu", {30: ["lo", "eth0"], 31: []}.get(case, ["lo"]))
        elif case < 43:
            with TemporaryDirectory() as tmp:
                return int(shortcut(Path(tmp).resolve(), case))
        elif case < 48:
            title = "_NET_ACTIVE_WINDOW(WINDOW): window id # "
            text = {44: title + "0x5c, 0x0", 45: title + "0x0", 46: title + "0x5c, 0x3",
                    47: title.replace("(WINDOW)", "(STRING)") + "0x5c"}.get(case, title + "0x5c")
            result = guest.active(text)
            if result and result != "0x5c":
                raise AssertionError("Unexpected window")
            return int(result is not None)
        elif case < 53:
            text = '_NET_WM_PID(CARDINAL) = 212\nWM_CLASS(STRING) = "galculator", "Galculator"'
            result = guest.identity({49: text.replace("Galculator", "Terminal"), 50: text + "\n" + text,
                                     51: text.replace("212", "0"), 52: text.replace("212", "1234567890")
                                     }.get(case, text))
            if result and result != 212:
                raise AssertionError("Unexpected process")
            return int(result is not None)
        elif case < 59:
            return int(protocol(case))
        else:
            return int(commands(case))
        return 1
    except ValueError:
        return 0
