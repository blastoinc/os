"""Open the exact Firefox desktop entry in a disposable offline owner's X session."""
import base64
import gzip
import hashlib
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import sys
import tempfile
import time

DESKTOP = "firefox-esr.desktop"
LAUNCHER = Path("/usr/share/applications") / DESKTOP
DIGEST = "f2a9c9f45348c00f5dbdf1ee679f4837a465bbe03d84032e9eb2c45485900d07"
BROWSER = Path("/usr/lib/firefox-esr/firefox-esr")


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def capture(*args):
    return subprocess.check_output(args, stdin=subprocess.DEVNULL, timeout=15,
                                   stderr=subprocess.DEVNULL, text=True).strip()


def entry(home):
    from gi.repository import Gio

    user = home / "Desktop" / DESKTOP
    need(home == Path("/home/blasto") and user.resolve(strict=True) == user, "Use a private user launcher.")
    st = user.stat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and st.st_nlink == 1 and
         stat.S_IMODE(st.st_mode) == 0o700, "Untrusted launcher permissions.")
    need(LAUNCHER.resolve(strict=True) == LAUNCHER and not LAUNCHER.stat().st_mode & 0o022 and
         sha(LAUNCHER) == DIGEST and sha(user) == DIGEST, "The package and shortcut must match.")
    app = Gio.DesktopAppInfo.new_from_filename(str(user))
    need(app and app.get_filename() == str(user) and app.get_executable() == str(BROWSER)
         and app.get_commandline() == str(BROWSER) + " %u" and not app.get_boolean("DBusActivatable"),
         "Unexpected Firefox launcher.")
    return app


def visible(marker):
    active = capture("xprop", "-root", "_NET_ACTIVE_WINDOW")
    match = re.fullmatch(r"_NET_ACTIVE_WINDOW\(WINDOW\): window id # (0x[0-9a-f]+)(?:, 0x0)?", active)
    if not match or int(match[1], 16) == 0:
        return None
    window = match[1]
    try:
        lines = capture("xprop", "-id", window, "_NET_WM_PID", "_NET_WM_NAME", "WM_CLASS")
    except subprocess.CalledProcessError:
        return None
    pid = re.search(r"^_NET_WM_PID\(CARDINAL\) = ([1-9][0-9]{0,8})$", lines, re.M)
    title = re.search(r'^_NET_WM_NAME\(UTF8_STRING\) = "([^"\n]+)"$', lines, re.M)
    kind = re.search(r'^WM_CLASS\(STRING\) = (.*)$', lines, re.M)
    if not pid or not title or not kind or "firefox" not in kind[1].lower():
        return None
    if title[1] != marker and not title[1].startswith(marker + " "):
        return None
    task = Path("/proc") / pid[1]
    need(task.stat().st_uid == os.getuid() and (task / "exe").resolve(strict=True) == BROWSER,
         "Not the test owner's browser.")
    return window, task


def launch(nonce):
    from gi.repository import Gio

    os.environ["PATH"] = "/usr/bin:/bin"
    home = Path.home()
    need(re.fullmatch("[a-f0-9]{32}", nonce), "Invalid nonce.")
    need(os.getuid() == os.geteuid() != 0 and capture("id", "-un") == "blasto" and
         {name for idx, name in socket.if_nameindex()} == {"lo"}, "Use a disconnected test session.")
    need(capture("systemd-detect-virt", "--vm") == "qemu" and os.getenv("DISPLAY") == ":0",
         "Use an installed test guest.")
    for path in (LAUNCHER, BROWSER):
        st = path.stat()
        need(path.resolve(strict=True) == path and stat.S_ISREG(st.st_mode) and st.st_uid == 0 and
             not st.st_mode & 0o022, "Untrusted package file.")
    app = entry(home)
    marker = "Blasto offline " + secrets.token_hex(12)

    def report(step):
        print("BLASTO_FIREFOX", nonce, step, flush=True)

    print(flush=True)
    report("ENTRY")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        page = work / "Check shortcut.html"
        page.write_text("<!doctype html><meta charset=utf-8><title>" + marker + "</title><p>Offline shortcut test</p>")
        context = Gio.AppLaunchContext()
        for key, value in {"HOME": work, "XDG_CONFIG_HOME": work / ".config", "XDG_CACHE_HOME": work / ".cache",
                           "XDG_DATA_HOME": work / ".local/share", "XAUTHORITY": os.getenv("XAUTHORITY") or home / ".Xauthority",
                           "MOZ_NO_REMOTE": "1", "MOZ_CRASHREPORTER_DISABLE": "1"}.items():
            context.setenv(key, str(value))
        need(app.launch_uris([page.as_uri()], context), "Launch refused.")
        report("LAUNCHED")
        end = time.monotonic() + 1170
        while time.monotonic() < end:
            seen = visible(marker)
            if seen:
                break
            time.sleep(0.6)
        else:
            raise ValueError("Did not see the unique local page in Firefox.")
        report("TITLE")
        time.sleep(2.0)
        need(visible(marker) == seen, "The foreground window changed.")
        report("FOCUS")
        window, task = seen
        # Only the host sends Alt+F4, after matching this run and the two foreground checks.
        end = time.monotonic() + 180
        while time.monotonic() < end:
            try:
                if "\nState:\tZ" in (task / "status").read_text():
                    break
            except FileNotFoundError:
                break
            time.sleep(0.5)
        else:
            raise ValueError("Browser did not exit.")
        need(visible(marker) is None and entry(home) and {n for _, n in socket.if_nameindex()} == {"lo"},
             "Review browser shutdown and shortcut.")
    report("CLOSED")


def expect(console, nonce, expected):
    got = console.wait(rb"(?:^|[\r\n])BLASTO_FIREFOX ([^\r\n]*)\r?\n")
    need(got.group(1) == nonce + b" " + expected.encode("ascii"), "Unexpected Firefox stage.")


def check(console, execute, failure):
    nonce = secrets.token_hex(16).encode()
    compressed = gzip.compress(Path(__file__).read_bytes(), mtime=0)
    console.send(b"set -o pipefail; base64 -d <<'BROWSER' | gzip -d | timeout 1440 python3 -Iu - "
                 + nonce + b" && printf 'BLASTO_%s %s DONE\\n' FIREFOX " + nonce + failure
                 + b"\n" + base64.encodebytes(compressed) + b"BROWSER")
    for step in ("ENTRY", "LAUNCHED", "TITLE", "FOCUS"):
        expect(console, nonce, step)
    keys = [{"type": "qcode", "data": key} for key in ("alt", "f4")]
    execute({"execute": "send-key", "arguments": {"keys": keys, "hold-time": 180}})
    expect(console, nonce, "CLOSED")
    expect(console, nonce, "DONE")


if __name__ == "__main__":
    launch(sys.argv[1])
