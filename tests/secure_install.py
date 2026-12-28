"""Install, boot twice and recover on one temporary NVMe disk with enrolled firmware."""
import argparse
import base64
import fcntl
import os
from pathlib import Path
import re
import runpy
import secrets
import shlex
import subprocess
from tempfile import TemporaryDirectory
import time

from boot import ROOT
from controller_probe import SHARE, digest, require
from secure_live import firmware
import secure_media
from secure_stage import debian_efi
import storage
from usb_copy import source

PHASES = ("install", "installed", "unchanged", "recover", "restored")


def probe(console, failure, arch, live):
    mode = "live" if live else "disk"
    names = debian_efi.PROGRAMS[arch]
    arguments = shlex.join([arch, mode, *(word for pair in names for word in pair)]).encode("ascii")
    script = (ROOT / "tests/secure-disk-check").read_bytes()
    console.send(b"set -o pipefail\nbase64 -d <<'EFITEST' | bash -s -- " + arguments + failure +
                 b"\n" + base64.encodebytes(script) + b"EFITEST")
    console.wait(b"BLASTO_FIRMWARE_OK " + mode.encode() + b" " + arch.encode())


def observed(data, arch, profile, phase):
    if arch not in debian_efi.PROGRAMS or profile not in ("core", "desktop") or phase not in PHASES:
        return False
    if any(w in data for w in (b"Access Denied", b"prohibited by secure boot policy", b"bad shim signature",
                               b"BLASTO_TEST_FAILED", b"Kernel panic")):
        return False
    if not all(w in data for w in (b"Kernel is locked down from EFI Secure Boot",
                                   b"secureboot: Secure boot enabled", b"BLASTO_CONSOLE_READY")):
        return False
    live = phase in ("install", "recover")
    mode = b"live" if live else b"disk"
    marker = b"BLASTO_FIRMWARE_OK " + mode + b" " + arch.encode()
    if data.count(b"BLASTO_FIRMWARE_") != 1 or marker not in data.splitlines():
        return False
    desktop = profile == "desktop"
    if not live:
        required = [b"BLASTO_ADMIN_OK", b"BLASTO_DPKG_OK", b"BLASTO_INSTALLED_OK", b"BLASTO_STORAGE_OK nvme"]
        # The restored home suppresses autostart. The test then opens the
        # picker manually, so common_guest.welcome confirms two actions.
        checks = (2 if phase == "restored" else 1) if desktop else 0
        if (data.count(b"BLASTO_COMMON_") != checks or
                len(re.findall(rb"BLASTO_COMMON_OK\r?\n", data)) != checks):
            return False
        if desktop:
            required.append(b"BLASTO_PANEL_OK")
            if data.find(b"BLASTO_PANEL_OK") > data.find(b"BLASTO_COMMON_OK"):
                return False
        return (all(data.count(w) == 1 for w in required) and data.count(b"BLASTO_STORAGE_") == 1 and
                b"BLASTO_LIVE_" not in data and b"BLASTO_GUEST_REPORT" not in data)
    if data.count(b"BLASTO_GUEST_REPORT_OK") != 1 or b"BLASTO_INSTALLED_OK" in data:
        return False
    if phase == "recover":
        return (b"Cancelled. No changes made." in data and b"eject the ISO and verify the restored system" in data
                and (b"BLASTO_DESKTOP_RECOVERY_OK" in data) == desktop and b"BLASTO_PREVIEW_OK" not in data)
    previews = re.findall(rb"BLASTO_PREVIEW_OK ([a-f0-9]{64})\r?\n", data)
    if (len(previews) != 2 or previews[0] != previews[1] or data.count(b"BLASTO_PREVIEW_") != 2 or
            data.count(b"BLASTO_CANCEL_OK") != 1 or
            not data.index(b"BLASTO_PREVIEW_OK") < data.index(b"BLASTO_CANCEL_OK") < data.rindex(b"BLASTO_PREVIEW_OK")):
        return False
    if desktop:
        return b"BLASTO_GUI_CHECKPOINT" in data and b"BLASTO_GUI_SHOW complete" in data
    return b"start the VM from its virtual disk" in data and b"BLASTO_GUI_" not in data


def exercise(arch, profile, directory, expected, timeout):
    original, fingerprint = source(directory, profile, arch)
    require(fingerprint == expected, "Compare the ISO with the original build record")
    inputs = firmware(arch, SHARE)
    before = [digest(p) for p in inputs]
    print("Enrolled firmware SHA-256 (code, template)", *before, flush=True)
    run = runpy.run_path(str(ROOT / "tests/install-vm.py"))["run"]
    with TemporaryDirectory(prefix="secure-install-", dir=directory) as tmp:
        work = Path(tmp)
        media = work / "trial.iso"
        checksum = secure_media.build(arch, profile, directory, fingerprint, media, install=True)
        disk = work / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, f"{storage.disk_gib(profile)}G"],
                       timeout=60, check=True, stdin=subprocess.DEVNULL)
        password = secrets.token_hex(16).encode()
        for phase in PHASES:
            start = time.monotonic()
            run(arch, profile, work, phase, timeout, password=password, controller="nvme", enrolled=True,
                gui=profile == "desktop" and phase == "install", cancel_setup=phase == "install",
                desktop_iso=profile == "desktop" and phase == "recover")
            require(observed((work / (phase + ".log")).read_bytes(), arch, profile, phase),
                    "Missing or conflicting enrolled boot evidence for " + phase)
            require(digest(media) == checksum and source(directory, profile, arch) == (original, fingerprint),
                    "Test media changed")
            require(firmware(arch, SHARE) == inputs and [digest(p) for p in inputs] == before,
                    "Firmware changed")
            print(f"Verified {phase} under Secure Boot in {time.monotonic() - start:.1f}s", flush=True)
        subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk],
                       timeout=180, check=True, stdin=subprocess.DEVNULL)
    print("Checked the temporary disk and removed all test files", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("profile", choices=("core", "desktop"))
    parser.add_argument("iso_sha256", help="Standard ISO digest from this checkout's trusted build record")
    parser.add_argument("--timeout", type=int, default=2400)
    args = parser.parse_args()
    require(os.getuid() == os.geteuid() != 0, "Run as an unprivileged build user")
    os.umask(0o077)
    directory = ROOT / "out" / (args.arch if args.profile == "core" else f"desktop-{args.arch}")
    require(directory.resolve() == directory and directory.is_dir(), "Missing build directory")
    lock = directory / "vm.lock"
    require(not lock.is_symlink() and (not lock.exists() or lock.is_file()), "Unexpected VM lock")
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        exercise(args.arch, args.profile, directory, args.iso_sha256, args.timeout)


if __name__ == "__main__":
    main()
