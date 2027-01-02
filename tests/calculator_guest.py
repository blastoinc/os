"""Launch the selected Calculator shortcut in a new offline test VM."""
import base64
import gzip
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import time

APP = Path("/usr/bin/galculator")
SHORTCUT = Path("/usr/share/applications/galculator.desktop")
SHORTCUT_HASH = "c34b4262c02244cc0e9c9dc309a41fb05c90da53694ccd2fa9a18494bec7ec26"
ACTIONS = (("ADD", ("1", "2", "kp_add", "3", "0", "ret", "ctrl+c")),
           ("MULTIPLY", ("esc", "7", "kp_multiply", "8", "ret", "ctrl+c")),
           ("CLOSE", ("ctrl+q",)))


def require(value, message):
    if not value:
        raise ValueError(message)


def observe(*args):
    return subprocess.check_output(args, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   text=True, timeout=10).strip()


def eligible(uid, owner, platform, interfaces):
    require(uid > 0 and owner == "blasto" and platform == "qemu" and set(interfaces) == {"lo"},
            "Use the ordinary test owner in a disconnected QEMU guest.")


def launcher(home, system=SHORTCUT, publisher=0):
    path = home / "Desktop" / "galculator.desktop"
    for file, uid in ((system, publisher), (path, os.getuid())):
        info = file.lstat()
        require(file.resolve() == file and stat.S_ISREG(info.st_mode) and info.st_uid == uid
                and not info.st_mode & 0o022 and 0 < info.st_size <= 65536,
                "Unexpected Calculator shortcut.")
    require(stat.S_IMODE(path.stat().st_mode) == 0o700 and path.stat().st_nlink == 1,
            "Expected a private executable shortcut.")
    data = path.read_bytes()
    require(data == system.read_bytes() and hashlib.sha256(data).hexdigest() == SHORTCUT_HASH,
            "Review the installed Debian launcher.")
    return path


def active(text):
    match = re.fullmatch(r"_NET_ACTIVE_WINDOW\(WINDOW\): window id # (0x[0-9a-f]+)(?:, 0x0)?", text)
    return match[1] if match and int(match[1], 16) else None


def identity(text):
    match = re.fullmatch(r'_NET_WM_PID\(CARDINAL\) = ([1-9][0-9]{0,8})\n'
                         r'WM_CLASS\(STRING\) = "galculator", "Galculator"', text)
    return int(match[1]) if match else None


def focused():
    try:
        window = active(observe("xprop", "-root", "_NET_ACTIVE_WINDOW"))
        if window:
            pid = identity(observe("xprop", "-id", window, "_NET_WM_PID", "WM_CLASS"))
            if pid:
                task = Path("/proc") / str(pid)
                if task.stat().st_uid == os.getuid() and (task / "exe").samefile(APP):
                    return window, pid
    except (FileNotFoundError, ProcessLookupError, subprocess.CalledProcessError):
        pass  # The active window can disappear between queries.
    return None


def exercise(path, request):
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gio, Gtk
    info = Gio.DesktopAppInfo.new_from_filename(str(path))
    require(info and info.get_executable() == "galculator" and info.launch([], None),
            "Cannot launch Calculator.")
    for _ in range(300):
        current = focused()
        if current:
            break
        time.sleep(0.2)
    else:
        raise ValueError("Calculator did not appear.")
    # Only the isolated guest sees these clipboard values. Never print text
    # obtained from the clipboard or pass it back to the host.
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    for step, expected in (("ADD", "42"), ("MULTIPLY", "56")):
        clipboard.set_text("pending", -1)
        time.sleep(0.5)
        require(current == focused(), "Calculator lost focus.")
        request(step)
        for _ in range(125):
            time.sleep(0.2)
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            if clipboard.wait_for_text() == expected:
                break
        else:
            raise ValueError("Calculator result not confirmed.")
        require(current == focused(), "Unexpected foreground application.")
    request("CLOSE")
    for _ in range(100):
        if not (Path("/proc") / str(current[1])).exists():
            return
        time.sleep(0.2)
    raise ValueError("Calculator is still open.")


def guest(nonce):
    require(re.fullmatch("[a-f0-9]{32}", nonce), "Invalid launcher test.")
    os.environ["PATH"] = "/usr/bin:/bin"
    eligible(os.getuid(), observe("id", "-un"), observe("systemd-detect-virt", "--vm"),
             os.listdir("/sys/class/net"))
    print(flush=True)
    exercise(launcher(Path.home()), lambda step: print("BLASTO_CALC", nonce, step, flush=True))
    print("BLASTO_CALC", nonce, "DONE", flush=True)


def signal(console, nonce, step):
    token = console.wait(rb"(?:^|[\r\n])BLASTO_CALC ([^\r\n]{1,64})\r?\n")
    require(token.group(1) == nonce + b" " + step.encode("ascii"), "Unexpected Calculator stage.")


def check(console, execute, failure):
    nonce = secrets.token_hex(16).encode()
    payload = base64.encodebytes(gzip.compress(Path(__file__).read_bytes(), mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'CALCULATOR' | gzip -d | timeout 180 python3 -Iu - "
                 + nonce + failure + b"\n" + payload + b"CALCULATOR")
    for step, sequence in ACTIONS:
        signal(console, nonce, step)
        for chord in sequence:
            keys = [{"type": "qcode", "data": key} for key in chord.split("+")]
            execute({"execute": "send-key", "arguments": {"keys": keys, "hold-time": 90}})
            time.sleep(0.32)
    signal(console, nonce, "DONE")
    print("Verified the Calculator desktop shortcut, addition, multiplication and exit.", flush=True)


if __name__ == "__main__":
    guest(sys.argv[1])
