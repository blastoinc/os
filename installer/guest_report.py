"""Read-only VM observations from the current live session, with no disk access."""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess

from target import DISK, LIVE, boot_device, platform_model, vmware_nvme

POLICY = ("/usr/lib/blasto/guest-check",)
ARCHES = {"amd64", "arm64"}
MACHINES = {"microsoft", "parallels", "vmware", "qemu", "kvm", "oracle", "none"}
STORAGE = {"nvme", "virtio_blk", "virtio_scsi", "ahci", "ata_piix", "vmw_pvscsi", "mptspi",
           "mpt3sas", "hv_storvsc", "usb-storage", "uas"}
NETWORK = {"virtio_net", "vmxnet3", "hv_netvsc", "e1000", "e1000e", "r8169", "8139cp", "8139too", "pcnet32", "prl_eth"}
DISPLAY = {"virtio_gpu", "vmwgfx", "hyperv_drm", "bochs-drm", "qxl", "simple-framebuffer", "vboxvideo"}

# Additional labels for live hardware trials. The bus and the device's
# own binding must agree. No inference from an installed or loaded module.
LIVE_DRIVERS = {
    "drm": {"pci": {"amdgpu", "i915", "nouveau", "xe"}},
    "net": {
        "pci": {"ath10k_pci", "ath11k_pci", "ath12k_pci", "brcmfmac", "igb", "igc", "iwlwifi",
                "mt7921e", "mt7925e", "rtw_8822be", "rtw89_8852ae", "rtw89_8852be", "rtw89_8852ce"},
        "sdio": {"brcmfmac"},
        "usb": {"ath9k_htc", "brcmfmac", "mt7921u", "r8152"},
    },
}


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


def live_driver(path, sysfs, category):
    try:
        device = path.resolve(strict=True)
        devices = sysfs / "devices"
        if device == devices or not device.is_relative_to(devices) or not device.is_dir():
            return "unknown"
        subsystem = device / "subsystem"
        link = device / "driver"
        if not (subsystem.is_symlink() and link.is_symlink()):
            return "unknown"
        bus = subsystem.resolve(strict=True)
        binding = link.resolve(strict=True)
        if (bus.parent == sysfs / "bus" and binding.parent == bus / "drivers" and binding.is_dir()
                and binding.name in LIVE_DRIVERS[category].get(bus.name, ())):
            return binding.name
    except (OSError, RuntimeError):
        pass
    return "unknown"


def drivers(sysfs, category, allowed, *, physical=False):
    try:
        items = set()
        for item in (sysfs / "class" / category).iterdir():
            path = item / "device"
            if category == "drm" and re.fullmatch("card[0-9]+", item.name):
                name = display_driver(path, sysfs, allowed)
            elif category == "net" and item.name != "lo":
                name = driver(path, sysfs / "devices", allowed)
            else:
                continue
            if physical and name == "unknown":
                name = live_driver(path, sysfs, category)
            items.add(name)
        return ", ".join(sorted(items)) or "none"
    except FileNotFoundError:
        return "none" if category == "drm" else "unknown"
    except OSError:
        return "unknown"


def graphics(sysfs, *, physical=False):
    # Keep a DRM adapter's own result, even if we do not recognize its name.
    cards = drivers(sysfs, "drm", DISPLAY, physical=physical)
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

    def terminal(self):
        state = {"candidate": "no partitions seen", "model": "model unconfirmed"}.get(self.state, self.state)
        capacity = f"{self.mib} MiB" if self.mib else "unknown size"
        sector = f"{self.sector} byte sectors" if self.sector else "unknown sectors"
        return f"{state} | {self.bus} | {capacity} | {sector}"

    def description(self):
        if self.state == "absent":
            return "No target detected"
        if self.state == "multiple":
            return "Multiple targets detected"
        state = {"occupied": "Partitions found", "candidate": "No partitions seen",
                 "model": "Model unconfirmed", "readonly": "Read-only",
                 "removable": "Removable"}.get(self.state, "State unknown")
        driver = {"nvme": "NVMe", "virtio_blk": "VirtIO block", "virtio_scsi": "VirtIO SCSI",
                  "ahci": "AHCI", "unknown": "Driver unknown"}.get(self.bus, self.bus)
        capacity = f"{self.mib} MiB" if self.mib else "Size unknown"
        if self.mib and self.mib % 1024 == 0:
            capacity = f"{self.mib // 1024} GiB"
        sector = f"{self.sector}-byte sectors" if self.sector else "Sector size unknown"
        return " · ".join((state, driver, capacity, sector))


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

        model = field("model")
        if machine == "vmware" and vmware_nvme(disk, devices, model):
            return True
        vendor = field("vendor") if machine in ("vmware", "microsoft") else ""
        return platform_model(machine, model, vendor)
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


@dataclass(frozen=True)
class Snapshot:
    profile: str
    cpu: str
    vm: str
    firmware: str
    media: str
    disk: Storage
    display: str
    network: str
    action: str
    kind: str

    @property
    def note(self):
        if self.kind == "windows":
            return "Read-only observations. The Windows reservation and host compatibility remain unverified."
        return "Read-only observations. Disk contents and host compatibility remain unverified."

    def summary(self):
        match = re.fullmatch(r"\[([a-z]+)\] (.+)", self.action)
        if not match or not match[2].isprintable():
            raise ValueError("Unavailable VM advice")
        code, message = match.groups()
        if ((self.kind == "windows" and code in ("occupied", "preview"))
                or (self.kind == "blank" and code in ("windows", "reservation"))
                or self.kind not in ("windows", "blank")):
            raise ValueError("Advice does not match the live installer")
        heading = {
            "preview": "Preview the installation",
            "windows": "Compare the Windows reservation",
            "reservation": "Check the Windows disk",
            "occupied": "This disk has partitions",
            "absent": "No virtual disk found",
            "model": "Check the disk model",
            "multiple": "More than one disk found",
            "firmware": "Check the firmware",
            "physical": "Use a Windows test VM" if self.kind == "windows" else "Live session only",
        }.get(code, "Check the VM settings")
        return heading, message

    def rows(self):
        machine = {"vmware": "VMware", "parallels": "Parallels", "microsoft": "Hyper-V",
                   "oracle": "VirtualBox", "qemu": "QEMU", "kvm": "KVM",
                   "none": "No VM detected", "unknown": "VM unknown"}.get(self.vm, self.vm)
        boot = {"uefi": "UEFI"}.get(self.firmware, self.firmware)
        source = {"optical": "read-only ISO", "usb": "read-only USB"}.get(self.media, self.media)
        route = "Windows dual boot" if self.kind == "windows" else "standard setup"
        return (
            ("Guest", f"Blasto OS {self.profile.title()} · {self.cpu} · {machine}"),
            ("Boot", f"{boot} · {source} · {route}"),
            ("Disk", self.disk.description()),
            ("Graphics", self.display),
            ("Network", self.network),
        )

    def text(self):
        return "\n".join((
            f"Blasto OS | {self.profile} | {self.cpu} | VM {self.vm}",
            f"Boot | {self.firmware} | {self.media}",
            f"Disk | {self.disk.terminal()}",
            "Graphics | " + self.display,
            "Network | " + self.network,
            self.action,
            self.note,
        ))


def unbound_pvscsi(sysfs):
    """Recognize an observed controller without guessing which disk it serves."""
    def matches(path, value):
        if path.is_symlink() or not path.is_file():
            return False
        with path.open("rb") as stream:
            return stream.read(len(value) + 1) == value

    pci = sysfs / "bus/pci"
    try:
        for link in (pci / "devices").iterdir():
            if not link.is_symlink() or not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{2}:[01][0-9a-f]\.[0-7]", link.name):
                continue
            node = link.resolve(strict=True)
            if (not node.is_relative_to(sysfs / "devices") or node.name != link.name
                    or not (node / "subsystem").is_symlink()
                    or (node / "subsystem").resolve(strict=True) != pci
                    or not matches(node / "vendor", b"0x15ad\n")
                    or not matches(node / "device", b"0x07c0\n")):
                continue
            try:
                # An unreadable or broken driver link is inconclusive.
                (node / "driver").lstat()
            except FileNotFoundError:
                return node.is_dir()
    except (OSError, RuntimeError):
        pass
    return False


def collect(sysfs=Path("/sys"), live=LIVE, observe=query, policy=POLICY, *, kind="blank"):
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
    condition = disk.state
    if (condition == "absent" and kind == "blank" and vm in ("vmware", "qemu", "kvm")
            and firmware == "uefi" and media in ("optical", "usb") and unbound_pvscsi(sysfs)):
        condition = "pvscsi"
    action = subprocess.check_output(
        [*policy, cpu, vm, firmware, media, route, condition, str(disk.mib), str(disk.sector)],
        timeout=10, text=True).strip()
    physical = vm == "none"
    return Snapshot(profile, cpu, vm, firmware, media, disk,
                    graphics(sysfs, physical=physical), drivers(sysfs, "net", NETWORK, physical=physical),
                    action, kind)


def report(sysfs=Path("/sys"), live=LIVE, observe=query, policy=POLICY, *, kind="blank"):
    return collect(sysfs, live, observe, policy, kind=kind).text()
