"""Measure the tagged disk policy and actual QEMU launch with disposable fixtures."""
import os
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from installer_fixture import Refused, target
import rollback
import storage

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = runpy.run_path(str(ROOT / "tests/install-vm.py"))["launch"]


def guard(arch, case):
    if case >= 45:
        return partition(case)
    # The installer reads a single storage transport from the device ancestry.
    machine, cpu, disk, model, vendor, serial, driver = (
        "qemu", arch, "sda", "QEMU HARDDISK", "ATA", "BST-TARGET-SATA", "ahci")
    if case in (23, 28, 29, 30, 31, 32, 33, 34):
        disk, model, vendor, serial, driver = "nvme0n1", "QEMU NVMe Ctrl", "", "BST-TARGET-NVME", "nvme"
    if case == 24 or 35 <= case <= 43:
        cpu = "amd64"
    if case == 44:
        cpu = "arm64"
    if case == 25:
        vendor, serial, driver = "QEMU", "BST-TARGET-SCSI", "virtio_scsi"
    if case in (26, 27):
        cpu = "amd64" if case == 26 else "arm64"
        vendor, serial, driver = "QEMU", "BST-TARGET-PVSCSI", "vmw_pvscsi"
    if case == 28:
        machine = "none"
    if case == 29:
        serial = ""
    if case == 30:
        vendor = "Other"
    if case == 31:
        disk = "nvme1n1"
    if case == 32:
        driver = "virtio_scsi"
    if case == 33:
        model = "Other NVMe"
    if case == 34:
        cpu = "other"
    if case == 35:
        vendor = "QEMU"
    if case == 36:
        serial = "BST-TARGET-SCSI"
    if case == 37:
        machine = "kvm"
    if case == 38:
        disk = "sdb"
    if case == 39:
        serial += "-EXTRA"
    if case == 42:
        model = "QEMU HARDDISK backup"
    if case == 43:
        machine = "unknown"
    prefix = [] if arch == "amd64" else ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")]
    policy = ROOT / "out" / f"storage-action-{arch}"

    def run(*args):
        if args == ("dpkg", "--print-architecture"):
            return cpu
        assert args[0] == target.STORAGE
        return subprocess.check_output([*prefix, policy, *args[1:]], text=True, timeout=15).strip()

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        devices = root / "devices"
        block = devices / "controller/bus/disk"
        block.mkdir(parents=True)
        (root / driver).mkdir()
        if case != 40:
            (devices / "controller/driver").symlink_to(root / driver)
        if case == 41:
            (root / "nvme").mkdir()
            (block / "driver").symlink_to(root / "nvme")
        observe = target.storage_driver

        def ancestry(path):
            assert path == Path("/sys/block") / disk
            return observe(block, devices)

        with patch.object(target, "run", run), patch.object(target, "storage_driver", ancestry):
            return int(not target.supported(machine, disk, model, vendor, serial))


def launch(arch, case):
    mode = ("virtio", "nvme", "sata", "scsi", "pvscsi", "pvscsi", "other")[case] if case < 7 else "nvme"
    if case == 18:
        mode = "sata"
    cpu = {2: "amd64", 4: "amd64", 5: "arm64", 7: "mips", 18: "arm64"}.get(case, arch)
    desktop = case == 8 or case >= 20
    gui = case == 10 or case >= 20
    overrides = {21: ("amd64", "sata"), 22: (arch, "scsi"), 23: (arch, "virtio"),
                 26: ("arm64", "sata"), 27: ("amd64", "pvscsi"), 40: ("arm64", "pvscsi")}
    cpu, mode = overrides.get(case, (cpu, mode))
    profile = "desktop" if desktop else "core"
    options = SimpleNamespace(
        arch=cpu, storage=mode, profile="other" if case == 29 else profile, boot_only=case in (9, 28),
        gui=gui, fixture_apps=case in (11, 32), fixture_outage=case == 31, test_trial_link=case == 30,
        test_common_apps=case == 33, apt_recover=case == 12, kernel_recover=False, docker_recover=False,
        install_docker=case == 34, usb_media=case == 35, efi_repair=case == 36, test_debian_upgrade=case == 37,
        network_test={13: "isolated", 19: "mirror", 38: "internet"}.get(case, "offline"))
    try:
        storage.validate_options(options)
    except ValueError:
        return 0
    if case == 41:
        mode, cpu = "sata", "arm64"
    media = "core" if case == 24 else profile
    optical_boot = case not in (17, 25)
    if gui:
        assert storage.gui_option(mode) == b" --controller=" + mode.encode()
    if optical_boot:
        console = Mock()
        storage.report(console, mode, cpu, "recover" if case == 24 else "install", b"FAIL", profile=profile)
        sent, = console.send.call_args.args
        assert f"Blasto OS | {media} | {cpu} | VM qemu".encode() in sent
        assert (b"24576 MiB" if desktop else b"4096 MiB") in sent
        assert (b"occupied" if case == 24 else b"no partitions seen") in sent
        console.wait.assert_called_once_with(b"BLASTO_GUEST_REPORT_OK")
    with TemporaryDirectory() as tmp, patch("subprocess.Popen") as start, patch.dict(os.environ):
        folder = Path(tmp)
        (folder / "vars.fd").touch()
        with (folder / "vars.fd").open("rb") as control:
            network = ["-nic", "user" if case in (16, 39) else "none"]
            try:
                LAUNCH(cpu, media, folder, optical_boot, control, swap=case == 14, kernel_media=case == 15,
                       network=network, controller=mode, desktop_disk=desktop)
            except ValueError:
                start.assert_not_called()
                return 0
        args = start.call_args.args[0]
        assert args[args.index("-nic") + 1] == "none" and "-netdev" not in args
        commands = [args[i+1] for i, arg in enumerate(args) if arg == "-device"]
        target, = (arg for arg in commands if ",drive=target," in arg)
        assert target.endswith(",bootindex=2")
        assert args[args.index("-m") + 1] == ("4096" if desktop else "2560")
        if optical_boot:
            assert any(arg.endswith(f"/blasto-{media}-{cpu}.iso") for arg in args)
            optical, = (arg for arg in commands if ",drive=cd," in arg)
            assert optical.endswith(",bootindex=1")
            if cpu == "arm64":
                assert "bus=optical.0" in optical and "virtio-scsi-pci,id=optical" in commands
        else:
            assert not any("drive=cd," in arg for arg in commands)
        if target == "virtio-blk-pci,addr=0x4,drive=target,serial=BLASTO-TARGET,bootindex=2":
            return 1
        if target == "nvme,addr=0x4,drive=target,serial=BST-TARGET-NVME,bootindex=2":
            return 2
        if target == "ide-hd,bus=ide.1,drive=target,serial=BST-TARGET-SATA,bootindex=2":
            assert cpu == "amd64"
            return 3
        if target == "scsi-hd,bus=storage.0,drive=target,serial=BST-TARGET-SCSI,bootindex=2":
            assert "virtio-scsi-pci,id=storage,addr=0x4" in commands
            return 4
        raise AssertionError(target)


def partition(case):
    """The second label becomes available only after settling the udev queue."""
    uuid = "01234567-1234-abcd-4567-001122334455"
    disk = target.Disk("sda", "00000000", 2**32, "QEMU HARDDISK", "core", "8:0",
                       "candidate" if case == 54 else "occupied", "qemu", 2)
    settled = False

    def read(*args):
        nonlocal settled
        if args == ("udevadm", "settle", "--timeout=30"):
            if case == 46:
                raise subprocess.CalledProcessError(1, args)
            settled = True
            return ""
        second = args[-1] == disk.part(2)
        protected = args[-1] == disk.part(3)
        assert protected or second or args[-1] == disk.part(1)
        if args[:2] == ("lsblk", "-ndo"):
            if args[2] == "PKNAME":
                return "sdb" if (case == 47 and second) or (case == 57 and protected) else "sda"
            if args[2] == "PARTLABEL":
                if protected:
                    return "DATA" if case == 53 else "BLASTO-HOME"
                if second and (not settled or case == 55):
                    return ""
                if second and case == 48:
                    return "OTHER"
                return "BLASTO-SYSTEM" if second else "BLASTO-EFI"
            assert args[2] == "MOUNTPOINTS"
            return "/home" if (second and case == 50) or (protected and case == 59) else ""
        assert args[0] == "blkid" and args[1:3] == ("-p", "-s")
        if args[3] == "TYPE":
            if protected:
                return "btrfs" if case == 58 else "crypto_LUKS"
            return ("ext4" if case == 49 else "btrfs") if second else "vfat"
        assert second and args[3] == "UUID"
        return "invalid" if case == 52 else uuid

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        parts = ["sda1", "sda2"]
        if case == 53 or case >= 56:
            parts.append("sda3")
        if case == 61:
            parts.append("sda4")
        for name in parts:
            node = root / "sys/block/sda" / name
            node.mkdir(parents=True)
            (node / "partition").touch()
            holders = root / "sys/class/block" / name / "holders"
            holders.mkdir(parents=True)
            if (name == "sda2" and case == 51) or (name == "sda3" and case == 60):
                (holders / "dm-0").touch()
        with patch.object(rollback, "Path", lambda p: root / p.lstrip("/")), patch.object(rollback, "run", read):
            try:
                result = rollback.filesystem(disk)
            except (Refused, subprocess.CalledProcessError):
                return 1
            assert settled and result == uuid
            return 0
