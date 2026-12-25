"""Verify a private installation in an offline VM. Keep all app data in the guest."""
import base64
import gzip
import os
from pathlib import Path
import re
import subprocess
import sys
import time

PRODUCTS = ("vibe", "bots", "pulse", "command-center", "node")
PLANS = ("vibe", "bots", "pulse")


def selection(names, *, profile, gui, fresh, network, other):
    if profile != "desktop" or not gui or not fresh or network != "offline" or other:
        raise ValueError("Use a fresh offline --profile desktop --gui test without other exercises.")
    if not names or len(set(names)) != len(names) or not set(names) <= set(PRODUCTS):
        raise ValueError("Pick each supported desktop product at most once.")
    return tuple(names)


def check(console, arch, names, launch, failure):
    """Transfer only test code, CPU and product IDs to the guest."""
    if arch not in ("amd64", "arm64") or (launch and launch not in names):
        raise ValueError("Unexpected CPU or product to launch")
    arguments = " ".join([arch, launch or "check", *names]).encode()
    payload = base64.encodebytes(gzip.compress(Path(__file__).read_bytes(), mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTOVERIFY' | gzip -d | python3 -I - " +
                 arguments + failure + b"\n" + payload + b"BLASTOVERIFY")
    console.wait(b"BLASTO_PRODUCTS_OK " + (launch or "check").encode())


def installed(arch, names, records, links):
    """Compare every product and link with the requested choices."""
    expected = {name + "-desktop": arch for name in names}
    packages = {name + "-desktop" for name in PRODUCTS}
    found = {}
    for row in records.splitlines():
        package, cpu, status = row.split("\t")
        if package in packages and status == "installed":
            if package in found:
                raise ValueError("Multiple architectures installed for a product")
            found[package] = cpu
    if found != expected:
        raise ValueError("Installed desktop packages differ from selection")
    trial = "https://blasto.dev/trial/"
    urls = {"trial": trial}
    urls.update({name: trial + "?plan=" + name for name in names if name in PLANS})
    commands = {f"blasto-{name}-setup.desktop": [f'Exec=/usr/bin/xdg-open "{url}"']
                for name, url in urls.items()}
    if links != commands:
        raise ValueError("Unexpected signup shortcuts")


def output(*args):
    return subprocess.check_output(args, timeout=30, text=True, stdin=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)


def windows():
    """Map normal top-level X11 windows to the current user's executable."""
    ids = output("xprop", "-root", "_NET_CLIENT_LIST")
    for key in re.findall(r"0x[0-9a-f]+", ids):
        try:
            props = output("xprop", "-id", key, "_NET_WM_PID", "WM_STATE")
            pid = re.search(r"_NET_WM_PID\(CARDINAL\) = ([1-9][0-9]*)", props)
            if pid and "window state: Normal" in props:
                process = Path("/proc") / pid[1]
                if process.stat().st_uid == os.getuid():
                    yield key, (process / "exe").readlink()
        except (FileNotFoundError, PermissionError, ProcessLookupError, subprocess.CalledProcessError):
            continue  # Ignore windows that have already closed.


def matching(before, files, current):
    return {(key, path) for key, path in current if key not in before and path in files}


def open_app(name):
    files = {Path(row) for row in output("dpkg-query", "-L", name + "-desktop").splitlines()
             if row.startswith("/")}
    entry, = [f for f in files if f.parent == Path("/usr/share/applications") and f.suffix == ".desktop"]
    if entry.is_symlink() or not entry.is_file() or entry.stat().st_uid != 0:
        raise ValueError("Missing package launcher")
    before = dict(windows())
    subprocess.run(["gio", "launch", entry], check=True, timeout=60, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(160):
        seen = matching(before, files, windows())
        if seen:
            time.sleep(10)
            if seen & matching(before, files, windows()):
                return
        time.sleep(2)
    raise RuntimeError("No stable window from the installed product")


def guest(arch, launch, names):
    # This helper never runs product code on the build machine.
    if (os.getuid() == 0 or os.getenv("DISPLAY") != ":0" or output("id", "-un").strip() != "blasto"
            or output("systemd-detect-virt", "--vm").strip() != "qemu"
            or output("dpkg", "--print-architecture").strip() != arch
            or set(os.listdir("/sys/class/net")) != {"lo"}
            or output("findmnt", "-nro", "FSTYPE,FSROOT", "-M", "/").strip() != "btrfs /@root"):
        raise ValueError("Expected a disconnected installed test desktop")
    if not names or not set(names) <= set(PRODUCTS) or launch not in ("check", *names):
        raise ValueError("Unknown product check")
    links = {}
    directory = Path("/usr/local/share/applications")
    for entry in directory.glob("blasto-*-setup.desktop"):
        if entry.is_symlink() or not entry.is_file() or entry.stat().st_uid != 0:
            raise ValueError("Unexpected shortcut")
        output("desktop-file-validate", entry)
        links[entry.name] = [line for line in entry.read_text().splitlines() if line.startswith("Exec=")]
    records = output("dpkg-query", "-W", "-f=${Package}\t${Architecture}\t${db:Status-Status}\n")
    installed(arch, names, records, links)
    if launch != "check":
        open_app(launch)
    print("BLASTO_PRODUCTS_OK", launch, flush=True)


if __name__ == "__main__":
    guest(sys.argv[1], sys.argv[2], sys.argv[3:])
