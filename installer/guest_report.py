"""Read-only VM observations from the current live session, with no disk access."""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess

from target import DISK, LIVE, platform_model

POLICY = ("/usr/lib/blasto/guest-check",)
ARCHES = {"amd64", "arm64"}
MACHINES = {"microsoft", "parallels", "vmware", "qemu", "kvm", "oracle", "none"}
STORAGE = {"nvme", "virtio_blk", "virtio_scsi", "ahci", "ata_piix", "vmw_pvscsi", "mptspi",
           "mpt3sas", "hv_storvsc", "usb-storage", "uas"}
NETWORK = {"virtio_net", "vmxnet3", "hv_netvsc", "e1000", "e1000e", "r8169", "8139cp", "8139too", "pcnet32", "prl_eth"}
DISPLAY = {"virtio_gpu", "vmwgfx", "hyperv_drm", "bochs-drm", "qxl", "simple-framebuffer", "vboxvideo"}


def query(*args):
    try:
        result = subprocess.run(args, timeout=5, capture_output=True, text=True, env={"LC_ALL": "C"})
        if result.returncode == 0 or (args[0] == "/usr/bin/systemd-detect-virt" and
                                      result.returncode == 1 and result.stdout.strip() == "none"):
            return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        pass
    return ""


def medium(mount):
    fields = mount.split()
    if len(fields) != 3 or fields[0] != "iso9660" or fields[2].split(",")[0] != "ro":
        return "unknown"
    if re.fullmatch("/dev/sr[0-9]+", fields[1]):
        return "optical"
    return "other"


def driver(path, devices, allowed):
    try:
        node = path.resolve(strict=True)
        while node != devices and node.is_relative_to(devices):
            link = node / "driver"
            if link.is_symlink():
                name = link.resolve(strict=True).name
                if name in allowed:
                    return name
            node = node.parent
    except (OSError, RuntimeError):
        pass
    return "unknown"


def drivers(sysfs, category, allowed):
    try:
        entries = (sysfs / "class" / category).iterdir()
        items = {driver(item / "device", sysfs / "devices", allowed) for item in entries
                 if (category == "net" and item.name != "lo") or
                 (category == "drm" and re.fullmatch("card[0-9]+", item.name))}
        return ", ".join(sorted(items)) or "none"
    except OSError:
        return "unknown"


@dataclass(frozen=True)
class Storage:
    state: str
    bus: str = "unknown"
    mib: int = 0
    sector: int = 0


def number(path):
    raw = path.read_text().strip()
    if not re.fullmatch("[0-9]{1,19}", raw):
        raise ValueError("Invalid sysfs value")
    return int(raw)


def observed_model(disk, devices, machine):
    # Sysfs attributes can be absent, especially with NVMe. Never substitute
    # serial numbers or pass observed strings to a subprocess or the terminal.
    if machine not in ("parallels", "vmware", "microsoft", "oracle"):
        return True
    try:
        node = (disk / "device").resolve(strict=True)
        if not node.is_relative_to(devices):
            return False

        def field(name):
            path = node / name
            if path.is_symlink() or not path.is_file():
                raise ValueError("Unavailable virtual disk attribute")
            with path.open("rb") as stream:
                raw = stream.read(257)
            value = raw.removesuffix(b"\n").strip(b" ").decode("ascii")
            if not value or len(raw) > 256 or not value.isprintable():
                raise ValueError("Invalid virtual disk attribute")
            return value

        vendor = field("vendor") if machine in ("vmware", "microsoft") else ""
        return platform_model(machine, field("model"), vendor)
    except (OSError, RuntimeError, ValueError):
        return False


def storage(sysfs, machine="unknown"):
    try:
        disks = [p for p in (sysfs / "block").iterdir() if DISK.fullmatch(p.name)]
        if len(disks) != 1:
            return Storage("multiple" if disks else "absent")
        disk, = disks
        bus = driver(disk, sysfs / "devices", STORAGE)
        blocks = number(disk / "size")
        sector = number(disk / "queue/logical_block_size")
        readonly = number(disk / "ro")
        removable = number(disk / "removable")
        if readonly > 1 or removable > 1 or blocks % 2048:
            return Storage("unknown", bus)
        if any((part / "partition").is_file() for part in disk.iterdir() if part.is_dir()):
            state = "occupied"
        elif readonly:
            state = "readonly"
        elif removable:
            state = "removable"
        elif not observed_model(disk, sysfs / "devices", machine):
            state = "model"
        else:
            state = "candidate"
        return Storage(state, bus, blocks // 2048, sector)
    except (OSError, RuntimeError, ValueError):
        return Storage("unknown")


def report(sysfs=Path("/sys"), live=LIVE, observe=query, policy=POLICY):
    cpu = observe("/usr/bin/dpkg", "--print-architecture")
    vm = observe("/usr/bin/systemd-detect-virt", "--vm")
    cpu = cpu if cpu in ARCHES else "unknown"
    vm = vm if vm in MACHINES else "unknown"
    profile = "desktop" if (live / "base/usr/bin/startlxqt").is_file() else "core"
    firmware = "uefi" if (sysfs / "firmware/efi").is_dir() else "unknown"
    media = medium(observe("/usr/bin/findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS", "-M", live / "media"))
    disk = storage(sysfs, machine=vm)
    action = subprocess.check_output(
        [*policy, cpu, vm, firmware, media, profile, disk.state, str(disk.mib), str(disk.sector)],
        timeout=10, text=True).strip()
    capacity = f"{disk.mib} MiB" if disk.mib else "unknown size"
    sector = f"{disk.sector} byte sectors" if disk.sector else "unknown sectors"
    state = {"candidate": "no partitions seen", "model": "model unconfirmed"}.get(disk.state, disk.state)
    return "\n".join((
        f"Blasto OS | {profile} | {cpu} | VM {vm}",
        f"Boot | {firmware} | {media}",
        f"Disk | {state} | {disk.bus} | {capacity} | {sector}",
        "Graphics | " + drivers(sysfs, "drm", DISPLAY),
        "Network | " + drivers(sysfs, "net", NETWORK),
        action,
        "Read-only observations. Disk contents and host compatibility remain unverified.",
    ))
