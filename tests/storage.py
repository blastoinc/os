"""Emulated disk selection for new isolated Core installations only."""
import base64
import gzip
from pathlib import Path

CONTROLLERS = ("virtio", "nvme", "sata", "scsi", "pvscsi")


def bootable(arch, mode):
    """Controllers that reached GRUB with the reference EFI firmware."""
    return (arch in ("amd64", "arm64") and
            (mode in ("virtio", "nvme", "scsi") or (mode == "sata" and arch == "amd64")))


def validate(arch, mode, *, profile, fresh, gui, apps, transaction, network):
    if arch not in ("amd64", "arm64") or mode not in CONTROLLERS:
        raise ValueError("Unknown test CPU or disk controller.")
    if mode == "pvscsi" and arch != "amd64":
        raise ValueError("The ARM64 test kernel lacks VMware PVSCSI. Try NVMe.")
    if not bootable(arch, mode):
        raise ValueError("The tested UEFI firmware did not boot this controller. Try NVMe.")
    if profile != "core" or not fresh or gui or apps or transaction or network != "offline":
        raise ValueError("Controller tests require a new offline Core disk without other exercises.")


def identity(mode):
    if mode == "virtio":
        return "vda", "BLASTO-TARGET", "virtio_blk"
    driver = {"sata": "ahci", "nvme": "nvme", "scsi": "virtio_scsi", "pvscsi": "vmw_pvscsi"}[mode]
    return "nvme0n1" if mode == "nvme" else "sda", "BST-TARGET-" + mode.upper(), driver


def device(arch, mode):
    """Describe a device for firmware diagnostics or a validated installation."""
    if arch not in ("amd64", "arm64") or mode not in CONTROLLERS or (arch == "arm64" and mode == "pvscsi"):
        raise ValueError("Unsupported disk controller selection.")
    controllers = []
    if mode == "virtio":
        target = "virtio-blk-pci,addr=0x4"
    elif mode == "nvme":
        target = "nvme,addr=0x4"
    elif mode == "sata":
        if arch == "arm64":
            controllers = ["-device", "ich9-ahci,id=ahci,addr=0x4"]
        target = "ide-hd,bus=" + ("ide.1" if arch == "amd64" else "ahci.0")
    else:
        driver = "virtio-scsi-pci" if mode == "scsi" else "pvscsi"
        controllers = ["-device", driver + ",id=storage,addr=0x4"]
        target = "scsi-hd,bus=storage.0"
    _, serial, _ = identity(mode)
    return controllers + ["-device", f"{target},drive=target,serial={serial},bootindex=2"]


def check(console, mode, failure):
    name, serial, driver = identity(mode)
    body = Path(__file__).with_name("installed-storage").read_bytes()
    payload = base64.encodebytes(gzip.compress(body, mtime=0))
    options = f"{name} {serial} {driver}".encode()
    console.send(b"set -o pipefail; base64 -d <<'BLASTODISK' | gzip -d | bash -s -- " +
                 options + failure + b"\n" + payload + b"BLASTODISK")
    console.wait(b"BLASTO_STORAGE_OK " + driver.encode())
