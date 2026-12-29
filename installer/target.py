"""Identify one disposable virtual disk and keep all policy inputs privileged."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import subprocess

from binding import exclusive, mapped
from checkpoints import require, run

LIVE = Path("/run/live")
POLICY = "/usr/lib/blasto/install-action"
STORAGE = "/usr/lib/blasto/storage-action"
DISK = re.compile(r"(?:[sv]d[a-z]+|nvme[0-9]+n[0-9]+)")
MIB = 1024 * 1024


def storage_driver(device, devices=Path("/sys/devices"), allowed=("nvme", "ahci", "virtio_scsi", "vmw_pvscsi")):
    """Return a single recognized transport from the actual sysfs ancestry."""
    node = device.resolve(strict=True)
    found = set()
    while node != devices and node.is_relative_to(devices):
        link = node / "driver"
        if link.is_symlink():
            driver = link.resolve(strict=True).name
            if driver in allowed:
                found.add(driver)
        node = node.parent
    return found.pop() if len(found) == 1 else "unknown"


def boot_device(mount, sysfs=Path("/sys")):
    """Return the boot kind and, only for a proven removable ISO, its whole device."""
    fields = mount.split()
    if len(fields) != 4 or fields[0] != "iso9660" or fields[2].split(",")[0] != "ro":
        return "unknown", None
    if re.fullmatch(r"/dev/sr[0-9]+", fields[1]):
        return "optical", None
    source = re.fullmatch(r"/dev/(sd[a-z]+)", fields[1])
    if not source or not re.fullmatch(r"[0-9]+:[0-9]+", fields[3]):
        return "other", None
    disk = sysfs / "block" / source[1]
    try:
        if ((disk / "dev").read_text().strip() == fields[3] and
                (disk / "ro").read_text().strip() == "1" and
                (disk / "removable").read_text().strip() == "1" and
                storage_driver(disk, sysfs / "devices", ("usb-storage", "uas")) != "unknown"):
            return "usb", disk.name
    except (OSError, RuntimeError, UnicodeError):
        return "unknown", None
    return "other", None


def candidates(disks, mount, sysfs=Path("/sys")):
    medium, source = boot_device(mount, sysfs)
    require(medium in ("optical", "usb"), "Use a read-only virtual CD or a read-only removable USB image.")
    if source:
        require(any(d.name == source for d in disks), "Boot media changed. Restart the live session.")
        return [d for d in disks if d.name != source]
    return disks


VMWARE_NVME_MODEL = "VMware Virtual NVMe Disk"


def vmware_nvme(disk, devices, model):
    """Identify one direct PCIe namespace when Linux has no disk vendor field."""
    name = re.fullmatch(r"(nvme[0-9]+)n[1-9][0-9]*", disk.name)
    if not name or model != VMWARE_NVME_MODEL:
        return False
    sysfs = devices.parent

    def points_to(link, expected):
        return link.is_symlink() and link.resolve(strict=True) == expected

    def attribute(path, expected):
        if path.is_symlink() or not path.is_file():
            return False
        with path.open("rb") as source:
            data = source.read(257)
        return len(data) <= 256 and data.removesuffix(b"\n").strip(b" ") == expected

    try:
        if disk.parent != sysfs / "block" or not disk.is_symlink():
            return False
        namespace = disk.resolve(strict=True)
        controller = namespace.parent
        pci = controller.parent.parent
        if (not pci.is_relative_to(devices) or namespace.name != disk.name or
                controller.name != name[1] or controller.parent.name != "nvme" or
                not re.fullmatch(r"[a-f0-9]{4}:[a-f0-9]{2}:[01][a-f0-9]\.[0-7]", pci.name)):
            return False
        bus = sysfs / "bus/pci"
        if not (points_to(namespace / "device", controller) and points_to(controller / "device", pci) and
                points_to(controller / "subsystem", sysfs / "class/nvme") and
                points_to(sysfs / "class/nvme" / controller.name, controller) and
                points_to(pci / "subsystem", bus) and points_to(bus / "devices" / pci.name, pci) and
                points_to(pci / "driver", bus / "drivers/nvme")):
            return False
        # A missing attribute is the only reason to consult PCI identity.
        # A conflicting, unreadable or dangling vendor entry must not qualify.
        try:
            (controller / "vendor").lstat()
        except FileNotFoundError:
            pass
        else:
            return False
        return (attribute(controller / "model", VMWARE_NVME_MODEL.encode("ascii")) and
                attribute(controller / "transport", b"pcie") and
                attribute(pci / "class", b"0x010802") and
                attribute(pci / "vendor", b"0x15ad") and attribute(pci / "device", b"0x07f0"))
    except (OSError, RuntimeError, ValueError):
        return False


def supported(machine, name, model, vendor, serial, *, sysfs=Path("/sys")):
    # Use the explicitly tagged test disk in QEMU. Unknown models fail closed.
    if machine in ("qemu", "kvm"):
        if name.startswith("vd"):
            return serial == "BLASTO-TARGET"
        if machine != "qemu" or name not in ("sda", "nvme0n1") or not serial.startswith("BST-TARGET-"):
            return False
        driver = storage_driver(Path("/sys/block") / name)
        cpu = run("dpkg", "--print-architecture")
        return run(STORAGE, machine, cpu, name, model, vendor, serial, driver) == "fixture"
    if machine == "vmware" and not vendor and DISK.fullmatch(name):
        return vmware_nvme(sysfs / "block" / name, sysfs / "devices", model)
    return platform_model(machine, model, vendor)


def platform_model(machine, model, vendor):
    """Model rule shared by the read-only live hint and the separate setup checks."""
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
    sequence: int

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


def detect(*, windows=False):
    require(os.geteuid() == 0, "The disk check requires the live installer service.")
    require(Path("/sys/firmware/efi").is_dir(), "Use a UEFI virtual machine.")
    require(run("findmnt", "-nro", "FSTYPE", "-M", "/") == "overlay", "Boot the live ISO first.")
    for point, expected in (("media", "iso9660"), ("base", "ext4")):
        fields = run("findmnt", "-nro", "FSTYPE,OPTIONS", "-M", LIVE / point).split()
        require(len(fields) == 2 and fields[0] == expected and "ro" in fields[1].split(","),
                "Expected read-only Blasto installation media.")
    if windows:
        observed = subprocess.run(["systemd-detect-virt", "--vm"], capture_output=True, text=True)
        machine = observed.stdout.removesuffix("\n")
        require(observed.returncode == 0 and machine in
                ("qemu", "kvm", "vmware", "microsoft", "oracle", "parallels"),
                "Dual boot requires a recognized disposable Windows VM. Keep physical disks detached.")
        mount = run("findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", LIVE / "media")
        require(boot_device(mount)[0] == "optical", "Attach the Windows kit ISO as a read-only virtual CD.")
    else:
        machine = run("systemd-detect-virt", "--vm")
    disks = [path for path in Path("/sys/block").iterdir() if DISK.fullmatch(path.name)]
    if not windows:
        mount = run("findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", LIVE / "media")
        disks = candidates(disks, mount)
    require(len(disks) == 1, "Attach exactly one target disk.")
    root, = disks
    name = root.name
    path = Path("/dev") / name
    model, vendor, serial = [run("lsblk", "-ndo", field, path) for field in ("MODEL", "VENDOR", "SERIAL")]
    if not windows:
        require(supported(machine, name, model, vendor, serial), "Unrecognized virtual disk. No writes allowed.")
    dev = (root / "dev").read_text().strip()
    seq = (root / "diskseq").read_text().strip()
    size = int((root / "size").read_text()) * 512
    require(size > 0 and (windows or size % MIB == 0), "Invalid disk size.")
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
    return Disk(name, identity, size, model or "VirtIO", profile, dev, state, machine, int(seq))


def scan_region(fd, start, length, report=None):
    """Read an entire confirmed range through the held device, without moving its offset."""
    if (type(start) is not int or type(length) is not int or start < 0 or length <= 0 or
            start % 512 or length % 512 or start + length > 2**63 - 1):
        return "unknown"
    zeros = bytes(min(length, MIB))
    done = last = 0
    while done < length:
        size = min(len(zeros), length - done)
        try:
            block = os.pread(fd, size, start + done)
        except OSError:
            return "unknown"
        if len(block) != size:
            return "unknown"
        if block != zeros[:size]:
            return "occupied"
        done += size
        # Only complete verified reads advance the meter. Keep CLI output bounded.
        percent = done * 20 // length * 5
        if report is not None and percent > last:
            report(percent)
            last = percent
    return "zeroed"


@contextmanager
def verified_disk(disk, confirmation, progress=None):
    require(disk.decision(confirmation) == "check-entire-disk",
            "This disk is ineligible or confirmation did not match.")
    with exclusive(disk, write=True) as descriptor:
        def report(percent):
            if progress is not None:
                progress({"region": "disk", "percent": percent})

        state = scan_region(descriptor, 0, disk.size, report)
        require(disk.decision(confirmation, state) == "install-btrfs",
                "The disk contains data or could not be read. Attach a new blank disk.")
        require(detect() == disk, "The virtual disk changed during inspection.")
        with mapped(disk, descriptor, write=True) as view:
            yield view
