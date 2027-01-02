"""Verify and install one free Debian firmware package in an isolated test VM."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

NAME = "firmware-ath9k-htc"
VERSION = "1.4.0-110-ge888634+dfsg1-0.1"
DEB = NAME + "_" + VERSION + "_all.deb"
PACKAGE = "f001b88b89b8a89f10ecc2fb8d941f59a86cfc690eeeb1f073d85b70d1b303c4"
FILES = {
    "/usr/lib/firmware/ath9k_htc/htc_7010-1.4.0.fw":
        "824525fd1f55c6d82507f62762444192cd6ffdbe9ac16a1c516e951d35d9c43b",
    "/usr/lib/firmware/ath9k_htc/htc_9271-1.4.0.fw":
        "ce1a71a81d743a9e8d9e98b89fec845978143a00fc7ed9e83509eaef15801bd5",
    "/usr/share/bug/firmware-ath9k-htc/control":
        "10ee4c1502966100ba9944079c8be2e3db157aea3e1f5cc53c48baa96c89279c",
    "/usr/share/bug/firmware-ath9k-htc/presubj":
        "c07022ecf247aedcd15f51abcbc86b08b3c7c0d50ce94e816e9a920744e6ffc5",
    "/usr/share/doc/firmware-ath9k-htc/changelog.Debian.gz":
        "36b85ccd12bdf96b82d2816ff1486594a09386a192d3bb7f87850d919f50c8b4",
    "/usr/share/doc/firmware-ath9k-htc/copyright":
        "7b64be56ce49cd2bfb17d61b1d95f8fb9a5cb071e4d25b3822e1d66cfb575991",
    "/usr/share/metainfo/firmware-ath9k-htc.metainfo.xml":
        "a1bc2df50bb713f12943902cde4f9b7271234e4d7b5f4b28b06cfb5271702941",
}
RADIOS = ("ath9k_htc/htc_7010-1.4.0.fw", "ath9k_htc/htc_9271-1.4.0.fw")
MOUNT = Path("/run/blasto-radio-test")
KEY = r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def capture(*args):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=420)


def run(*args):
    result = capture(*args)
    name = args[2] if args[:2] == ("sudo", "-n") else args[0]
    if name == "env" and "apt-get" in args:
        name = "APT simulation" if "--simulate" in args else "APT installation"
    require(result.returncode == 0, f"Guest command failed: {name} ({result.returncode})")
    return result.stdout.strip()


def sudo(*args):
    return run("sudo", "-n", *args)


def sha(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def plan(output):
    tail = NAME + " (" + VERSION + " local-deb [all])"
    actions = [line for line in output.splitlines() if line.startswith(("Inst ", "Conf ", "Purg ", "Remv "))]
    require(actions == ["Inst " + tail, "Conf " + tail], "Only the exact local firmware package may change")


def checkpoint(output):
    keys = re.findall(rf"^Blasto checkpoint ({KEY}) verified \(estimate [0-9]+ MiB\)$", output, re.M)
    require(len(keys) == 1 and output.count("Setting up " + NAME + " (" + VERSION + ")") == 1,
            "Expected one verified checkpoint and package installation")
    return keys[0]


def installed(present):
    require(not run("dpkg", "--audit"), "Unfinished package operation")
    names = run("dpkg-query", "-W", "-f=${Package}\\n").splitlines()
    require(names.count(NAME) == int(present), "Unexpected package state")
    if present:
        fmt = "-f=${Status} ${Architecture} ${Version}"
        require(run("dpkg-query", "-W", fmt, NAME) == "install ok installed all " + VERSION
                and not run("dpkg", "--verify", NAME), "Incorrect firmware package")
    for filename, expected in FILES.items():
        path = Path(filename)
        if present:
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and path.resolve() == path and info.st_uid == info.st_gid == 0
                    and stat.S_IMODE(info.st_mode) == 0o644 and sha(path) == expected, "Installed file differs")
        else:
            require(not path.exists() and not path.is_symlink(), "Unexpected firmware file")
    return sha(Path("/var/lib/dpkg/status"))


def verify(arch, name, folder):
    result = capture("/usr/bin/blasto-firmware", arch, name, "--verify", folder)
    require(result.returncode == 0 and not result.stderr, "Offline verification failed")
    lines = result.stdout.splitlines()
    require(len(lines) == 6 and re.fullmatch(r"Debian 13 \| main \| index dated [0-9-]+ \| " + arch, lines[0])
            and lines[1] == f"{name} | {NAME} {VERSION} | 45040 bytes"
            and lines[2] == f"{PACKAGE}  {DEB}"
            and lines[3] == "Verified the signed metadata, package, firmware entry and copyright notice offline.",
            "Unexpected verification report")


def apt(config):
    return ["apt-get", "--no-remove", "--no-install-recommends", "-o", "Dpkg::Use-Pty=0",
            "-o", "APT::Get::AllowUnauthenticated=false",
            "-o", "Dir::Etc::sourcelist=" + str(config / "offline.list"),
            "-o", "Dir::Etc::sourceparts=" + str(config / "parts")]


def transaction(arch, signed, index, initial):
    require(set(p.name for p in MOUNT.iterdir()) == {"InRelease", "Packages.xz", DEB}
            and sha(MOUNT / "InRelease") == signed and sha(MOUNT / "Packages.xz") == index
            and sha(MOUNT / DEB) == PACKAGE, "Unexpected test kit")
    with TemporaryDirectory(prefix="altered-radio-") as directory:
        bad = Path(directory)
        for item in MOUNT.iterdir():
            shutil.copyfile(item, bad / item.name)
        body = bytearray((bad / DEB).read_bytes())
        body[-1] ^= 1
        (bad / DEB).write_bytes(body)
        result = capture("/usr/bin/blasto-firmware", arch, RADIOS[0], "--verify", bad)
        require(result.returncode == 1 and "Incorrect size or checksum for " + DEB in result.stderr
                and not result.stdout and installed(False) == initial, "Damaged package was not refused cleanly")
    print("BLASTO_RADIO_REFUSED", flush=True)
    for name in RADIOS:
        verify(arch, name, MOUNT)
    print("BLASTO_RADIO_VERIFIED", flush=True)
    # Debian 13 also skips staging local archives with --no-download.
    # The VM has only loopback. Keep APT's sources empty as well.
    config = Path("/run/blasto-radio-apt")
    sudo("mkdir", "-m", "0755", config, config / "parts")
    sudo("touch", config / "offline.list")
    cmd = ["sudo", "-n", "env", "LC_ALL=C", "DEBIAN_FRONTEND=noninteractive", *apt(config)]
    plan(run(*cmd, "--simulate", "install", MOUNT / DEB))
    require(installed(False) == initial and sha(MOUNT / DEB) == PACKAGE, "Simulation changed the input")
    print("BLASTO_RADIO_PLANNED", flush=True)
    return checkpoint(run(*cmd, "-y", "install", MOUNT / DEB))


def exercise(phase, arch, image, signed, index):
    require(sys.flags.isolated and sys.argv[0] == "-" and os.getuid() == os.geteuid() != 0
            and run("id", "-un") == "blasto" and run("systemd-detect-virt", "--vm") == "qemu"
            and run("ls", "/sys/class/net") == "lo" and not Path("/usr/bin/startlxqt").exists()
            and run("findmnt", "-nro", "FSTYPE,FSROOT", "-M", "/") == "btrfs /@root"
            and run("lsblk", "-dno", "SERIAL", "/dev/vda") == "BLASTO-TARGET",
            "Use a separate offline Core test guest")
    require(arch in ("amd64", "arm64") and run("dpkg", "--print-architecture") == arch
            and phase in ("installed", "unchanged", "restored")
            and all(re.fullmatch(r"[a-f0-9]{64}", value) for value in (image, signed, index)),
            "Unexpected guest or phase")
    marker = Path("/var/tmp/blasto-after-snapshot")
    saved = Path.home() / "radio-check.json"
    require(not MOUNT.exists() and (Path.home() / "after-snapshot").read_text() == "survived",
            "Stale mount or lost home data")
    if phase != "installed":
        original, updated = json.loads(saved.read_text())
        keep = phase == "unchanged"
        require(original != updated and not Path("/sys/class/block/vdb").exists()
                and marker.exists() == keep and installed(keep) == (updated if keep else original),
                "Firmware, package database or disk does not match the expected root")
        print("BLASTO_RADIO_OK", phase, flush=True)
        return
    require(not marker.exists() and not saved.exists(), "Use a fresh guest")
    original = installed(False)
    require(run("lsblk", "-dno", "SERIAL", "/dev/vdb") == "BLASTO-UPDATE"
            and run("lsblk", "-dno", "LABEL", "/dev/vdb") == "BLASTO_RADIO"
            and Path("/sys/class/block/vdb/ro").read_text().strip() == "1"
            and sudo("sha256sum", "/dev/vdb").split()[0] == image, "Wrong test medium")
    sudo("mkdir", "-m", "0755", MOUNT)
    sudo("mount", "-t", "iso9660", "-o", "ro,nosuid,nodev,noexec", "/dev/vdb", MOUNT)
    try:
        key = transaction(arch, signed, index, original)
    finally:
        sudo("umount", MOUNT)
    updated = installed(True)
    require(original != updated, "Package database is unchanged")
    with saved.open("x") as data:
        json.dump([original, updated], data)
    with marker.open("x") as file:
        file.write("changed")
    print("BLASTO_RADIO_ADDED", key, flush=True)


if __name__ == "__main__":
    os.environ["LC_ALL"] = "C"
    exercise(*sys.argv[1:])
