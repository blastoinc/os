"""Emulated disk selection for new isolated Core and Desktop installations."""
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
    if profile not in ("core", "desktop") or (gui and profile != "desktop"):
        raise ValueError("Use a supported edition and run the graphical installer only on Desktop.")
    if not fresh or apps or transaction or network != "offline":
        raise ValueError("Controller tests require a new offline disk without other exercises.")


def validate_options(args):
    validate(args.arch, args.storage, profile=args.profile, fresh=not args.boot_only, gui=args.gui,
             apps=args.fixture_apps or args.fixture_outage or args.test_product_link or args.test_common_apps,
             transaction=args.apt_recover or args.kernel_recover or args.docker_recover or args.install_docker
             or args.test_debian_upgrade or args.efi_repair or args.usb_media,
             network=args.network_test)


def disk_gib(profile):
    return {"core": 4, "desktop": 24}[profile]


def gui_option(mode):
    if mode is None:
        return b""
    if mode not in ("nvme", "virtio", "sata", "scsi"):
        raise ValueError("Unknown graphical test controller.")
    return b" --controller=" + mode.encode()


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


def report(console, mode, arch, phase, failure, *, profile, desktop_iso=False):
    live = "core" if phase == "recover" and not desktop_iso else profile
    mib = disk_gib(profile) * 1024
    _, serial, driver = identity(mode)
    state, tag = ("no partitions seen", "preview") if phase == "install" else ("occupied", "occupied")
    command = (
        'report=$(blasto-guest) && printf "%s\\n" "$report" && '
        f'grep -Fxq "Blasto OS | {live} | {arch} | VM qemu" <<<"$report" && '
        'grep -Fxq "Boot | uefi | optical" <<<"$report" && '
        f'grep -Fxq "Disk | {state} | {driver} | {mib} MiB | 512 byte sectors" <<<"$report" && '
        f'! grep -Fq "{serial}" <<<"$report" && grep -Fq "[{tag}]" <<<"$report" && '
        'printf "BLASTO_%s_OK\\n" GUEST_REPORT'
    )
    console.send(command.encode() + failure)
    console.wait(b"BLASTO_GUEST_REPORT_OK")


def check(console, mode, failure):
    name, serial, driver = identity(mode)
    body = Path(__file__).with_name("installed-storage").read_bytes()
    payload = base64.encodebytes(gzip.compress(body, mtime=0))
    options = f"{name} {serial} {driver}".encode()
    console.send(b"set -o pipefail; base64 -d <<'BLASTODISK' | gzip -d | bash -s -- " +
                 options + failure + b"\n" + payload + b"BLASTODISK")
    console.wait(b"BLASTO_STORAGE_OK " + driver.encode())
