"""Check the restored shortcut trial without accessing a desktop or sending keys."""
import base64
import gzip
from pathlib import Path
import re
import stat
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import calculator_disc
import firefox_restored as probe

STEPS = (b"ENTRY", b"LAUNCHED", b"TITLE", b"FOCUS", b"CLOSED", b"DONE")
FAIL = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
HOME = Path("/home/blasto")
USER = HOME / "Desktop" / probe.DESKTOP


class Console:
    def __init__(self, case):
        self.index, self.mode = divmod(case - 1, 6)
        self.seen = 0
        self.requests = []

    def send(self, script):
        command, body = script.split(b"\n", 1)
        self.token = re.search(rb"timeout 1440 python3 -Iu - ([0-9a-f]{32}) && printf", command)[1]
        if not command.endswith(self.token + FAIL):
            raise AssertionError("Missing exit check")
        rows = body.splitlines()
        if rows[-1] != b"BROWSER" or any(not 1 <= len(line) <= 76 for line in rows[:-1]):
            raise AssertionError("Bad transport")
        payload = base64.b64decode(b"".join(rows[:-1]), validate=True)
        if gzip.decompress(payload) != Path(probe.__file__).read_bytes():
            raise AssertionError("Wrong program")

    def wait(self, pattern):
        i = self.seen
        self.seen += 1
        word, token = STEPS[i], self.token
        if self.index == i:
            if self.mode == 0:
                token = (b"0" if token[0] != 48 else b"1") + token[1:]
            elif self.mode == 1:
                word = STEPS[i - 1]
            elif self.mode == 2:
                word += b"_AGAIN"
            elif self.mode == 3:
                word += b" "
            elif self.mode == 4:
                token += b"-"
            else:
                raise TimeoutError("Incomplete line")
        return re.search(pattern, b"test\r\nBLASTO_FIREFOX " + token + b" " + word + b"\r\n")

    def execute(self, data):
        keys = [{"type": "qcode", "data": key} for key in ("alt", "f4")]
        if self.requests or self.seen != 4 or data != {
                "execute": "send-key", "arguments": {"keys": keys, "hold-time": 180}}:
            raise AssertionError("Unexpected or premature key")
        self.requests.append(data)


def exchange(case):
    console = Console(case)
    try:
        probe.check(console, console.execute, FAIL)
    except (ValueError, TimeoutError):
        if console.index + 1 != console.seen or len(console.requests) != int(console.index >= 4):
            raise AssertionError("Wrong stop or keyboard action") from None
        return False
    return console.seen == 6 and len(console.requests) == 1


def launcher(case):
    def resolve(path, *, strict):
        if not strict:
            raise AssertionError("Use an existing file")
        if (case == 2 and path == USER) or (case == 8 and path == probe.LAUNCHER):
            return Path("/other")
        return path

    def info(path):
        if path == USER:
            mode = {3: stat.S_IFDIR | 0o700, 6: stat.S_IFREG | 0o600, 7: stat.S_IFREG | 0o705}
            return SimpleNamespace(st_mode=mode.get(case, stat.S_IFREG | 0o700),
                                   st_uid=0 if case == 4 else 1000, st_nlink=2 if case == 5 else 1)
        if path != probe.LAUNCHER:
            raise AssertionError("Unexpected file")
        return SimpleNamespace(st_mode=stat.S_IFREG | (0o664 if case == 9 else 0o644))

    def digest(path):
        return "" if (case == 10 and path == probe.LAUNCHER or case == 11 and path == USER) else probe.DIGEST

    app = SimpleNamespace(get_filename=lambda: str(probe.LAUNCHER if case == 13 else USER),
                          get_executable=lambda: "other" if case == 14 else str(probe.BROWSER),
                          get_commandline=lambda: str(probe.BROWSER) + (" %U" if case == 15 else " %u"),
                          get_boolean=lambda key: key == "DBusActivatable" and case == 16)
    desktop = SimpleNamespace(new_from_filename=lambda path: None if case == 12 or path != str(USER) else app)
    with patch.dict(sys.modules, {"gi.repository": SimpleNamespace(Gio=SimpleNamespace(DesktopAppInfo=desktop))}), \
            patch.object(probe, "os", SimpleNamespace(getuid=lambda: 1000)), \
            patch.object(probe, "sha", digest), patch.object(Path, "resolve", resolve), patch.object(Path, "stat", info):
        return probe.entry(Path("/other") if case == 1 else HOME) is app


def active(case):
    marker = "Blasto offline " + "b" * 24

    def capture(*args):
        if args == ("xprop", "-root", "_NET_ACTIVE_WINDOW"):
            window = {19: "0xff, 0x0", 20: "0x0", 21: "0xff, 0x03"}.get(case, "0xff")
            return "_NET_ACTIVE_WINDOW(WINDOW): window id # " + window
        if args != ("xprop", "-id", "0xff", "_NET_WM_PID", "_NET_WM_NAME", "WM_CLASS"):
            raise AssertionError("Unexpected window selection")
        if case == 22:
            raise subprocess.CalledProcessError(1, args)
        pid = "" if case == 23 else "_NET_WM_PID(CARDINAL) = " + ("0" if case == 24 else "322")
        title = {18: marker + " - Mozilla Firefox", 25: "Other", 26: marker + "0"}.get(case, marker)
        kind = "Terminal" if case == 27 else "Firefox"
        return pid + '\n_NET_WM_NAME(UTF8_STRING) = "' + title + '"\nWM_CLASS(STRING) = "' + kind + '"'

    def resolve(path, *, strict):
        if not strict or path != Path("/proc/322/exe"):
            raise AssertionError("Unchecked executable")
        return Path("/other") if case == 29 else probe.BROWSER

    owner = SimpleNamespace(st_uid=0 if case == 28 else 1000)
    with patch.object(probe, "capture", capture), patch.object(probe, "os", SimpleNamespace(getuid=lambda: 1000)), \
            patch.object(Path, "stat", return_value=owner), patch.object(Path, "resolve", resolve):
        return probe.visible(marker) == ("0xff", Path("/proc/322"))


def refuse(case):
    def uid():
        return 0 if case == 34 else 1000

    def capture(*args):
        if args == ("id", "-un"):
            return "guest" if case == 35 else "blasto"
        if args == ("systemd-detect-virt", "--vm"):
            return "other" if case == 36 else "qemu"
        raise AssertionError("Unexpected command")

    def unexpected(*args, **kwargs):
        raise AssertionError("Reached desktop or package checks")

    net = [(1, "lo"), (2, "eth0")] if case == 33 else [(1, "lo")]
    fake = SimpleNamespace(environ={}, getuid=uid, geteuid=uid, getenv=lambda key: ":1" if case == 37 else ":0")
    with patch.dict(sys.modules, {"gi.repository": SimpleNamespace(Gio=None)}), \
            patch.object(probe, "capture", capture), patch.object(probe, "os", fake), \
            patch.object(probe.socket, "if_nameindex", return_value=net), \
            patch.object(Path, "home", return_value=HOME), patch.object(Path, "stat", unexpected):
        probe.launch("invalid" if case == 38 else "b" * 32)


def measure_exchange(arch, case):
    if arch not in ("amd64", "arm64") or not 0 <= case < 37:
        raise ValueError("Invalid browser message scenario")
    return int(exchange(case))


def measure(arch, case):
    if arch not in ("amd64", "arm64") or not 0 <= case < 43:
        raise ValueError("Invalid restored browser scenario")
    try:
        if case < 17:
            return int(launcher(case))
        if case < 30:
            return int(active(case))
        if case < 33:
            calculator_disc.browser_phase("installed" if case == 31 else "restored", None if case == 32 else "a" * 64)
            return 1
        if case >= 39:
            calculator_disc.browser_phase("restored", ("", "a" * 63, "B" * 64, True)[case - 39])
            return 1
        refuse(case)
        return 1
    except ValueError:
        return 0
