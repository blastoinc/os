"""Use an installed Desktop owner account to test Calculator and an offline restore."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
from tempfile import TemporaryDirectory
import time

from boot import ROOT
import calculator_disc as disc
from controller_probe import digest, require
from usb_copy import source

PHASES = ("install", "installed", "recover", "restored")


def prepare(cache, arch):
    cache.mkdir(mode=0o700)
    for relative in disc.paths(arch):
        size, fingerprint = disc.PINS[relative]
        data = subprocess.check_output([
            "curl", "-q", "--proto", "=https", "-fsS", "--max-filesize", str(size),
            "--connect-timeout", "15", "--max-time", "120", "https://deb.debian.org/debian/" + relative,
        ], stdin=subprocess.DEVNULL, timeout=135)
        with (cache / Path(relative).name).open("xb") as stream:
            stream.write(data)
        disc.checked(cache / Path(relative).name, size, fingerprint)


def exercise(directory, arch, expected, timeout, cache, *, restored_firefox=False):
    media, original = source(directory, "desktop", arch)
    require(original == expected, "Compare the ISO with its original build record")
    run = runpy.run_path(str(ROOT / "tests/install-vm.py"))["run"]
    with TemporaryDirectory(prefix="calculator-", dir=directory) as tmp:
        work = Path(tmp)
        if cache is None:
            cache = work / "cache"
            prepare(cache, arch)
        package = disc.build(cache, work, arch)
        password = secrets.token_hex(16).encode()
        disk = work / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "8G"],
                       stdin=subprocess.DEVNULL, timeout=60, check=True)
        for phase in PHASES:
            start = time.monotonic()
            require(digest(media) == original and digest(work / "calculator.iso") == package, "Media changed")
            run(arch, "desktop", work, phase, timeout, password=password, gui=phase == "install",
                desktop_iso=phase == "recover", common_apps=True,
                calculator=package if phase in ("installed", "restored") else None,
                restored_firefox=restored_firefox and phase == "restored")
            require(digest(media) == original and digest(work / "calculator.iso") == package, "Media changed")
            print("Calculator trial", phase, round(time.monotonic() - start, 1), flush=True)
        subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk],
                       stdin=subprocess.DEVNULL, timeout=120, check=True)
    print("Verified the desktop launch, removed package, retained shortcut and home file. The VM is gone.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--sha256", required=True, help="Expected SHA-256 of the standard Desktop ISO")
    parser.add_argument("--timeout", default=4800, type=int, help="Seconds per guest phase")
    parser.add_argument("--restored-firefox", action="store_true",
                        help="Open a local page from the retained Firefox shortcut after recovery")
    method = parser.add_mutually_exclusive_group(required=True)
    method.add_argument("--cache", type=Path, help="Directory of original pinned Debian files")
    method.add_argument("--fetch", action="store_true", help="Download just the pinned files on the build host")
    args = parser.parse_args()
    if os.geteuid() == 0 or not re.fullmatch("[0-9a-f]{64}", args.sha256) or not 60 <= args.timeout <= 7200:
        parser.error("Use an ordinary user, a lowercase SHA-256 and a 60 to 7200 second limit")
    os.umask(0o077)
    directory = ROOT / "out" / ("desktop-" + args.arch)
    require(directory.resolve() == directory and "," not in str(directory), "Use a plain local build path")
    lock = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        exercise(directory, args.arch, args.sha256, args.timeout, args.cache.absolute() if args.cache else None,
                 restored_firefox=args.restored_firefox)
    finally:
        os.close(lock)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, RuntimeError, TimeoutError) as error:
        raise SystemExit(f"Calculator trial stopped. {error}") from None
