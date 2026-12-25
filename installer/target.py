"""Identify one disposable virtual disk and keep all policy inputs privileged."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess

from checkpoints import require, run

LIVE = Path("/run/live")
POLICY = "/usr/lib/blasto/install-action"
DISK = re.compile(r"(?:[sv]d[a-z]+|nvme[0-9]+n[0-9]+)")
MIB = 1024 * 1024


def supported(machine, name, model, vendor, serial):
    # Use the explicitly tagged test disk in QEMU. Unknown models fail closed.
    if machine in ("qemu", "kvm"):
        return name.startswith("vd") and serial == "BLASTO-TARGET"
    if machine == "vmware":
        return model.startswith("VMware Virtual") and "VMware" in vendor
    if machine == "microsoft":
        return model == "Virtual Disk" and vendor == "Msft"
    if machine == "oracle":
        return model == "VBOX HARDDISK"
    if machine == "parallels":
        return model in ("Virtual HDD", "Parallels Virtual HDD")
    return False


@dataclass(frozen=True)
class Disk:
    name: str
    identity: str
    size: int
    model: str
    profile: str
    major_minor: str
    state: str
    machine: str

    @property
    def path(self):
        return Path("/dev") / self.name

    def part(self, number):
        sep = "p" if self.name[-1].isdigit() else ""
        return Path(f"{self.path}{sep}{number}")

    @property
    def confirmation(self):
        return f"INSTALL {self.name} {self.identity}"

    def decision(self, confirmation, state=None):
        return run(POLICY, "live-virtual-disk", self.profile, str(self.size // MIB),
                   state or self.state, "matched" if confirmation == self.confirmation else "pending")


def detect():
    require(os.geteuid() == 0, "The disk check requires the live installer service.")
    require(Path("/sys/firmware/efi").is_dir(), "Use a UEFI virtual machine.")
    require(run("findmnt", "-nro", "FSTYPE", "-M", "/") == "overlay", "Boot the live ISO first.")
    for point, expected in (("media", "iso9660"), ("base", "ext4")):
        fields = run("findmnt", "-nro", "FSTYPE,OPTIONS", "-M", LIVE / point).split()
        require(len(fields) == 2 and fields[0] == expected and "ro" in fields[1].split(","),
                "Expected read-only Blasto installation media.")
    machine = run("systemd-detect-virt", "--vm")
    disks = [path for path in Path("/sys/block").iterdir() if DISK.fullmatch(path.name)]
    require(len(disks) == 1, "Attach exactly one virtual hard disk to the VM.")
    root, = disks
    name = root.name
    path = Path("/dev") / name
    model, vendor, serial = [run("lsblk", "-ndo", field, path) for field in ("MODEL", "VENDOR", "SERIAL")]
    require(supported(machine, name, model, vendor, serial), "Unrecognized virtual disk. No writes allowed.")
    dev = (root / "dev").read_text().strip()
    seq = (root / "diskseq").read_text().strip()
    size = int((root / "size").read_text()) * 512
    require(size > 0 and size % MIB == 0, "Invalid virtual disk size.")
    require((root / "ro").read_text().strip() == "0" and
            (root / "removable").read_text().strip() == "0" and not any((root / "holders").iterdir()),
            "The target must be a writable, fixed, unused virtual disk.")
    require((root / "queue/logical_block_size").read_text().strip() == "512",
            "Use a virtual disk with 512-byte logical sectors.")
    parts = [part for part in root.iterdir() if part.is_dir() and (part / "partition").exists()]
    state = "occupied" if parts else "candidate"
    key = f"{machine}:{name}:{dev}:{seq}:{model}:{vendor}:{serial}:{size}"
    identity = hashlib.sha256(key.encode()).hexdigest()[:8]
    profile = "desktop" if (LIVE / "base/usr/bin/startlxqt").is_file() else "core"
    return Disk(name, identity, size, model or "VirtIO", profile, dev, state, machine)


def check_blank(disk, confirmation):
    require(disk.decision(confirmation) == "check-entire-disk",
            "This disk is ineligible or confirmation did not match.")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_EXCL | os.O_CLOEXEC
    descriptor = os.open(disk.path, flags)
    try:
        info = os.fstat(descriptor)
        dev = f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
        require(stat.S_ISBLK(info.st_mode) and dev == disk.major_minor, "Disk identity changed.")
        result = subprocess.run(["/usr/bin/cmp", "-s", "-n", str(disk.size), "-", "/dev/zero"],
                                stdin=descriptor)
        state = {0: "zeroed", 1: "occupied"}.get(result.returncode, "unknown")
        require(disk.decision(confirmation, state) == "install-btrfs",
                "The disk contains data or could not be read. Attach a new blank disk.")
        require(detect() == disk, "The virtual disk changed during inspection.")
    finally:
        os.close(descriptor)
