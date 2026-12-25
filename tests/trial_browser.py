"""Open one opt-in trial link with no network interface in the installed test VM."""
import base64
import gzip
import os
from pathlib import Path
import re
import subprocess
import sys
import time

PLANS = ("vibe", "bots", "pulse", "trial")
BROWSER = Path("/usr/lib/firefox-esr/firefox-esr")


def url(plan):
    if plan not in PLANS:
        raise ValueError("Pick a trial signup page")
    return "https://blasto.dev/trial/" + ("" if plan == "trial" else "?plan=" + plan)


def selection(plan, *, profile, fresh, gui, apps, network):
    url(plan)
    if profile != "desktop" or not fresh or gui or network != "offline":
        raise ValueError("The trial link test requires a new offline CLI Desktop installation")
    if apps:
        if plan not in ("vibe", "pulse"):
            raise ValueError("The test bundle only contains Vibe and Pulse")
        return b" --app-and-trial-link " + plan.encode()
    return b" --trial" if plan == "trial" else b" --link " + plan.encode()


def check(console, plan, failure):
    url(plan)
    payload = base64.encodebytes(gzip.compress(Path(__file__).read_bytes(), mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTOWEB' | gzip -d | python3 -I - " +
                 plan.encode() + failure + b"\n" + payload + b"BLASTOWEB")
    console.wait(b"BLASTO_BROWSER_OK " + plan.encode())


def validate(plan, command, interfaces, files):
    name = "blasto-" + plan + "-setup.desktop"
    if set(interfaces) != {"lo"} or list(files) != [name]:
        raise ValueError("Expected only loopback and one selected menu entry")
    if command != f'/usr/bin/xdg-open "{url(plan)}"':
        raise ValueError("Unexpected browser command")


def xprop(*args):
    return subprocess.check_output(["xprop", *args], timeout=10, text=True, stderr=subprocess.DEVNULL)


def windows():
    listing = xprop("-root", "_NET_CLIENT_LIST")
    for ident in re.findall(r"0x[0-9a-f]+", listing):
        try:
            properties = xprop("-id", ident, "_NET_WM_PID", "WM_CLASS")
            match = re.search(r"_NET_WM_PID\(CARDINAL\) = ([1-9][0-9]*)", properties)
            if not match or "firefox" not in properties.lower():
                continue
            process = Path("/proc") / match[1]
            if process.stat().st_uid == os.getuid() and (process / "exe").samefile(BROWSER):
                yield ident, (process / "cmdline").read_bytes().split(b"\0")
        except (FileNotFoundError, ProcessLookupError, subprocess.CalledProcessError):
            continue  # Transient X11 windows can disappear while being examined.


def guest(plan):
    address = url(plan).encode()
    if os.getuid() == 0 or subprocess.check_output(["id", "-un"]).strip() != b"blasto":
        raise ValueError("Use the ordinary test owner")
    if subprocess.check_output(["systemd-detect-virt", "--vm"]).strip() != b"qemu":
        raise ValueError("Use the disposable QEMU guest")
    folder = Path("/usr/local/share/applications")
    entry = folder / ("blasto-" + plan + "-setup.desktop")
    if entry.is_symlink() or not entry.is_file() or entry.stat().st_uid != 0:
        raise ValueError("Missing installed menu entry")
    subprocess.run(["desktop-file-validate", entry], check=True)
    os.environ.update(XDG_CURRENT_DESKTOP="LXQt", XDG_SESSION_TYPE="x11")
    from gi.repository import Gio
    info = Gio.DesktopAppInfo.new_from_filename(str(entry))
    if info is None:
        raise ValueError("Desktop handler could not read the installed shortcut")
    validate(plan, info.get_commandline(), os.listdir("/sys/class/net"),
             [p.name for p in folder.glob("blasto-*-setup.desktop")])
    if list(windows()):
        raise ValueError("Expected a fresh test desktop with no browser window")
    # Use the installed desktop entry and default browser. Never provide a
    # substitute URL, browser command, profile or entitlement to the application.
    if not info.launch([], None):
        raise RuntimeError("The desktop could not open the selected link")
    for _ in range(240):
        for ident, args in windows():
            if address in args:
                time.sleep(3)
                if any(key == ident and address in cmd for key, cmd in windows()):
                    print("BLASTO_BROWSER_OK", plan, flush=True)
                    return
        time.sleep(1)
    raise RuntimeError("No Firefox window with the selected signup URL")


if __name__ == "__main__":
    guest(sys.argv[1])
