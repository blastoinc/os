"""Encrypted home configuration for a freshly bound disposable virtual disk."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import secrets
import subprocess

from checkpoints import UUID, require, run
from stack import Package, checksum, control, regular
from target import LIVE
from home_choice import select

SERVICE = Path("/usr/lib/blasto-live")
MEDIA = LIVE / "media/blasto/home-packages"
NAMES = frozenset(("libcryptsetup12", "cryptsetup-bin", "systemd-cryptsetup"))
BLOCK = Path("/sys/class/block")
DEV = Path("/dev")


def records(arch):
    require(arch in ("amd64", "arm64") and MEDIA.is_dir() and not MEDIA.is_symlink(),
            "Encrypted home requires the Debian storage packages on this ISO.")
    for name in ("cryptsetup", "libcryptsetup.so.12"):
        regular(SERVICE / name)
    inventory = regular(SERVICE / "home.SHA256SUMS")
    require(inventory.stat().st_size <= 4096, "Invalid encrypted storage inventory.")
    result = {}
    for row in inventory.read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  (([a-z0-9-]+)_([a-zA-Z0-9.+~-]+)_(amd64|arm64)\.deb)", row)
        require(match, "Invalid storage package entry.")
        digest, filename, name, version, cpu = match.groups()
        require(name in NAMES and name not in result and cpu == arch, "Unexpected storage package.")
        result[name] = (regular(MEDIA / filename), digest, version)
    require(result.keys() == NAMES, "Incomplete encrypted storage package set.")
    return result


def offer(arch, size):
    if not (SERVICE / "home.SHA256SUMS").is_file():
        return None
    try:
        return select(size, len(records(arch))).system_mib
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return None


def packages(arch):
    result = {}
    for name, (file, digest, short) in records(arch).items():
        require(checksum(file) == digest and control(file, "Package") == name and
                control(file, "Architecture") == arch, "Changed storage package.")
        version = control(file, "Version")
        kib = int(control(file, "Installed-Size"))
        require(version.split(":")[-1] == short and 0 < kib <= 4294967295, "Invalid storage package fields.")
        result[name] = Package(file, arch, digest, version, kib)
    require(result["cryptsetup-bin"].version == result["libcryptsetup12"].version,
            "Mismatched storage library.")
    return result


def crypt(*args, password=None):
    # The passphrase travels only through the helper's anonymous stdin pipe.
    # Redact all tool diagnostics. No terminal fallback or implicit prompt.
    call = subprocess.run([SERVICE / "cryptsetup", *args],
                          input=b"" if password is None else password.encode("ascii"),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
                               "LD_LIBRARY_PATH": str(SERVICE)})
    require(call.returncode == 0, "The encrypted home operation did not complete.")


def preflight():
    crypt("--version")
    run("modprobe", "dm_crypt")
    require(not os.path.lexists("/dev/mapper/blasto-home"), "The home volume is already open.")


def matches(node, device):
    if not device.is_block_device():
        return False
    number = device.stat().st_rdev
    return (node / "dev").read_text().strip() == f"{os.major(number)}:{os.minor(number)}"


def mapped_device(name, part, luks):
    # A device-mapper node has a list of backing devices, not a partition
    # parent. PKNAME can be empty when lsblk is queried for the mapper alone.
    nodes = [node for node in BLOCK.glob("dm-*")
             if re.fullmatch(r"dm-[0-9]+", node.name) and
             (node / "dm/name").read_text().strip() == name]
    require(len(nodes) == 1, "Missing or ambiguous encrypted home mapping.")
    node, = nodes
    identity = "CRYPT-LUKS2-" + luks.replace("-", "") + "-" + name
    require((node / "dm/uuid").read_text().strip() == identity, "Unexpected encrypted home identity.")
    backing = list((node / "slaves").iterdir())
    require(len(backing) == 1 and backing[0].name == part.name and matches(backing[0], part),
            "Encrypted home must use only the selected home partition.")
    mapper = DEV / node.name
    require(matches(node, mapper), "Missing encrypted home device node.")
    return mapper


@contextmanager
def unlock(view, selection):
    part = view.part(3)
    view.check()
    require(part.is_block_device() and run("lsblk", "-ndo", "PKNAME", part) == view.path.name,
            "Missing encrypted home partition.")
    crypt("luksFormat", "--batch-mode", "--type", "luks2", "--pbkdf", "argon2id", "--key-file", "-",
          part, password=selection.password)
    view.check()
    luks = run("blkid", "-p", "-s", "UUID", "-o", "value", part)
    require(UUID.fullmatch(luks) and run("blkid", "-p", "-s", "TYPE", "-o", "value", part) == "crypto_LUKS",
            "Missing encrypted home header.")
    name = "blasto-setup-" + secrets.token_hex(8)
    view.check()
    crypt("open", "--type", "luks2", "--key-file", "-", part, name, password=selection.password)
    try:
        run("udevadm", "settle", "--timeout=30")
        view.check()
        mapper = mapped_device(name, part, luks)
        view.check()
        run("mkfs.btrfs", "-q", "-L", "BLASTO_HOME", mapper)
        home = run("blkid", "-p", "-s", "UUID", "-o", "value", mapper)
        require(UUID.fullmatch(home) and home != luks, "Invalid home filesystem.")
        view.check()
        yield mapper, luks, home
    finally:
        crypt("close", name)
    view.check()
