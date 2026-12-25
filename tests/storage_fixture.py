"""Measure the tagged disk policy and actual QEMU launch with disposable fixtures."""
import os
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from installer_fixture import target
import storage

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = runpy.run_path(str(ROOT / "tests/install-vm.py"))["launch"]


def guard(arch, case):
    # The installer reads a single storage transport from the device ancestry.
    machine, cpu, disk, model, vendor, serial, driver = (
        "qemu", arch, "sda", "QEMU HARDDISK", "ATA", "BST-TARGET-SATA", "ahci")
    if case in (23, 28, 29, 30, 31, 32, 33, 34):
        disk, model, vendor, serial, driver = "nvme0n1", "QEMU NVMe Ctrl", "", "BST-TARGET-NVME", "nvme"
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
    cpu = {4: "amd64", 5: "arm64", 7: "mips"}.get(case, arch)
    profile = "desktop" if case == 8 else "core"
    try:
        storage.validate(cpu, mode, profile=profile, fresh=case != 9, gui=case == 10, apps=case == 11,
                         transaction=case == 12, network="isolated" if case == 13 else "offline")
    except ValueError:
        return 0
    with TemporaryDirectory() as tmp, patch("subprocess.Popen") as start, patch.dict(os.environ):
        folder = Path(tmp)
        (folder / "vars.fd").touch()
        with (folder / "vars.fd").open("rb") as control:
            network = ["-nic", "user" if case == 16 else "none"]
            try:
                LAUNCH(cpu, profile, folder, case != 17, control, swap=case == 14, kernel_media=case == 15,
                       network=network, controller=mode)
            except ValueError:
                start.assert_not_called()
                return 0
        args = start.call_args.args[0]
        assert args[args.index("-nic") + 1] == "none" and "-netdev" not in args
        commands = [args[i+1] for i, arg in enumerate(args) if arg == "-device"]
        target, = (arg for arg in commands if ",drive=target," in arg)
        assert target.endswith(",bootindex=2")
        if case != 17:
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
        port = "ide.1" if cpu == "amd64" else "ahci.0"
        if target == f"ide-hd,bus={port},drive=target,serial=BST-TARGET-SATA,bootindex=2":
            if cpu == "arm64":
                assert "ich9-ahci,id=ahci,addr=0x4" in commands
            return 3
        for name, device, result in (("SCSI", "virtio-scsi-pci", 4), ("PVSCSI", "pvscsi", 5)):
            if target == f"scsi-hd,bus=storage.0,drive=target,serial=BST-TARGET-{name},bootindex=2":
                assert f"{device},id=storage,addr=0x4" in commands
                return result
        raise AssertionError(target)
