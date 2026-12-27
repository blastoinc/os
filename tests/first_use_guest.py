"""Read-only observations inside an offline live QEMU guest with one new NVMe disk."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys


def require(condition):
    if not condition:
        raise ValueError("Unexpected first-use guest, disk or setup result")


def quiet(*command):
    return subprocess.check_output(command, stdin=subprocess.DEVNULL, timeout=120, text=True).strip()


def check_stats(line):
    # Linux block statistics count completed requests, merges and sectors.
    values = line.split()
    require(len(values) >= 15 and all(s.isascii() and s.isdecimal() for s in values))
    require(not any(int(values[i]) for i in (4, 5, 6, 11, 12, 13)))


def untouched():
    device = Path("/sys/block/nvme0n1")
    require(not any(device.glob("nvme0n1p*")))
    require(quiet("lsblk", "-nrpo", "NAME", "/dev/nvme0n1") == "/dev/nvme0n1")
    check_stats((device / "stat").read_text())


def fingerprint(report, plan, arch, profile):
    mib = {"core": 4096, "desktop": 24576}[profile]
    lines = report.splitlines()
    require(len(lines) == 7 and lines[:3] == [
        f"Blasto OS | {profile} | {arch} | VM qemu",
        "Boot | uefi | optical",
        f"Disk | no partitions seen | nvme | {mib} MiB | 512 byte sectors",
    ])
    require("[preview]" in lines[5] and "BST-TARGET-NVME" not in report)
    title, _, _ = plan.partition("\n")
    fields = title.split("  |  ")
    require(len(fields) == 4 and fields[:2] == ["Blasto OS " + profile.title(), "/dev/nvme0n1"])
    require(bool(fields[2].strip()) and fields[3] == f"{mib} MiB")
    require("a new GPT with a 128 MiB EFI partition" in plan and "A disk containing any data will be refused." in plan)
    require("INSTALL ALONGSIDE WINDOWS" not in plan and "UNSIGNED DEVELOPMENT BUILD" not in plan)
    return hashlib.sha256((report + "\0" + plan).encode()).hexdigest()


def main(arch, profile, *options):
    require(os.getuid() == os.geteuid() != 0 and quiet("id", "-un") == "blasto")
    require(arch in ("amd64", "arm64") and profile in ("core", "desktop"))
    require(not options or (profile == "core" and options == ("--cancel",)))
    require(quiet("systemd-detect-virt", "--vm") == "qemu" and quiet("dpkg", "--print-architecture") == arch)
    require({p.name for p in Path("/sys/class/net").iterdir()} == {"lo"})
    require(quiet("findmnt", "-nro", "FSTYPE", "-M", "/") == "overlay")
    mount = quiet("findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS", "-M", "/run/live/media")
    require(mount.startswith("iso9660 /dev/sr0 ro,"))
    require(quiet("lsblk", "-ndo", "SERIAL", "/dev/nvme0n1") == "BST-TARGET-NVME")
    size = 24 if profile == "desktop" else 4
    require(quiet("lsblk", "-bdno", "SIZE", "/dev/nvme0n1") == str(size << 30))
    untouched()
    if options:
        result = subprocess.run(["/usr/bin/blasto-install"], input="\n", capture_output=True,
                                text=True, check=True, timeout=150)
        require("Press Enter to cancel." in result.stdout and "Cancelled. No changes made." in result.stdout)
        untouched()
        print("BLASTO_CANCEL_OK", flush=True)
        return
    report = quiet("/usr/bin/blasto-guest")
    plan = quiet("/usr/bin/blasto-install", "--preview")
    digest = fingerprint(report, plan, arch, profile)
    untouched()
    print("BLASTO_PREVIEW_OK", digest, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
