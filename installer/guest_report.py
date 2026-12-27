"""Read-only VM observations from the current live session, with no disk access."""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess

from target import DISK, LIVE, boot_device, platform_model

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


def display_driver(path, sysfs, allowed):
    devices = sysfs / "devices"
    name = driver(path, devices, allowed)
    if name != "unknown" or "virtio_gpu" not in allowed:
        return name

    # DRM can point at the PCI transport. Only use a GPU bound directly
    # below that very device. A loaded module alone says nothing about it.
    def bound(node, bus, expected):
        link = node / "driver"
        return link.is_symlink() and link.resolve(strict=True) == sysfs / "bus" / bus / "drivers" / expected

    try:
        pci = path.resolve(strict=True)
        if pci == devices or not pci.is_relative_to(devices) or not bound(pci, "pci", "virtio-pci"):
            return "unknown"
        child, = (p for p in pci.iterdir() if re.fullmatch(r"virtio[0-9]+", p.name))
        if not child.is_symlink() and child.is_dir() and bound(child, "virtio", "virtio_gpu"):
            return "virtio_gpu"
    except (OSError, RuntimeError, ValueError):
        pass
    return "unknown"


def drivers(sysfs, category, allowed):
    try:
        entries = (sysfs / "class" / category).iterdir()
        if category == "drm":
            items = {display_driver(item / "device", sysfs, allowed) for item in entries
                     if re.fullmatch("card[0-9]+", item.name)}
        else:
            items = {driver(item / "device", sysfs / "devices", allowed) for item in entries
                     if category == "net" and item.name != "lo"}
        return ", ".join(sorted(items)) or "none"
    except FileNotFoundError:
        return "none" if category == "drm" else "unknown"
    except OSError:
        return "unknown"


def graphics(sysfs):
    # Keep a DRM adapter's own result, even if we do not recognize its name.
    cards = drivers(sysfs, "drm", DISPLAY)
    if cards != "none":
        return cards
    try:
        outputs = [entry for entry in (sysfs / "class/graphics").iterdir()
                   if re.fullmatch("fb[0-9]+", entry.name)]
    except OSError:
        return "unknown"
    if not outputs:
        return "none"
    if len(outputs) != 1 or outputs[0].name != "fb0":
        return "unknown"
    return driver(outputs[0] / "device", sysfs / "devices", {"efi-framebuffer"})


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


def storage(sysfs, source=None, machine="unknown", *, windows=False):
    try:
        disks = [p for p in (sysfs / "block").iterdir() if DISK.fullmatch(p.name) and p.name != source]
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
        # On dual-boot media partitions are expected, but they must never
        # hide a read-only or removable target. Standard setup rejects all
        # occupied disks first and keeps its existing advice.
        if windows and (readonly or removable):
            state = "readonly" if readonly else "removable"
        elif any((part / "partition").is_file() for part in disk.iterdir() if part.is_dir()):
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


def media_kind(path=Path("/usr/lib/blasto-live/target-kind")):
    value = path.read_bytes()
    if value not in (b"blank\n", b"windows\n"):
        raise ValueError("Unknown installer media")
    return value[:-1].decode("ascii")


def report(sysfs=Path("/sys"), live=LIVE, observe=query, policy=POLICY, *, kind="blank"):
    if kind not in ("blank", "windows"):
        raise ValueError("Unknown installer media")
    cpu = observe("/usr/bin/dpkg", "--print-architecture")
    vm = observe("/usr/bin/systemd-detect-virt", "--vm")
    cpu = cpu if cpu in ARCHES else "unknown"
    vm = vm if vm in MACHINES else "unknown"
    profile = "desktop" if (live / "base/usr/bin/startlxqt").is_file() else "core"
    firmware = "uefi" if (sysfs / "firmware/efi").is_dir() else "unknown"
    mount = observe("/usr/bin/findmnt", "-nro", "FSTYPE,SOURCE,OPTIONS,MAJ:MIN", "-M", live / "media")
    media, source = boot_device(mount, sysfs)
    disk = storage(sysfs, source, machine=vm, windows=kind == "windows")
    route = "windows" if kind == "windows" else profile
    action = subprocess.check_output(
        [*policy, cpu, vm, firmware, media, route, disk.state, str(disk.mib), str(disk.sector)],
        timeout=10, text=True).strip()
    capacity = f"{disk.mib} MiB" if disk.mib else "unknown size"
    sector = f"{disk.sector} byte sectors" if disk.sector else "unknown sectors"
    state = {"candidate": "no partitions seen", "model": "model unconfirmed"}.get(disk.state, disk.state)
    return "\n".join((
        f"Blasto OS | {profile} | {cpu} | VM {vm}",
        f"Boot | {firmware} | {media}",
        f"Disk | {state} | {disk.bus} | {capacity} | {sector}",
        "Graphics | " + graphics(sysfs),
        "Network | " + drivers(sysfs, "net", NETWORK),
        action,
        ("Read-only observations. The Windows reservation and host compatibility remain unverified."
         if kind == "windows" else "Read-only observations. Disk contents and host compatibility remain unverified."),
    ))
