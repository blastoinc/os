"""Use fake firmware, sysfs and media in a temporary tree. No VM or disk access."""
import hashlib
import os
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from checkpoints import Refused
import install_usb
import target

LAUNCH = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))["launch"]


def launch(root, arch, case):
    (root / "vars.fd").touch()
    net = ["-netdev", "user,id=out"] if case == 4 else ["-nic", "none"]
    profile = "desktop" if case == 1 else "core"
    with (root / "vars.fd").open("rb") as channel, patch("subprocess.Popen") as start, patch.dict(os.environ):
        LAUNCH(arch, profile, root, case != 3, channel, usb=case != 2, network=net, windows=case == 5,
               swap=case == 6, controller="nvme" if case == 7 else None, kernel_media=case == 8)
    args = start.call_args.args[0]
    assert "-netdev" not in args and args[args.index("-nic")+1] == "none"
    assert not any("usb-host" in arg or "/dev/" in arg for arg in args)
    drives = [a for i, a in enumerate(args) if args[i-1] == "-drive" and "if=pflash" not in a]
    assert len(drives) == 2 and drives[0].endswith(str(root / "test.qcow2"))
    assert any("serial=BLASTO-TARGET" in arg for arg in args)
    if case == 2:
        assert "media=cdrom" in drives[1] and not any("usb-storage" in arg for arg in args)
        return 2
    assert drives[1].startswith("if=none,id=stick,format=raw,readonly=on,file=")
    assert drives[1].endswith(f"/blasto-{profile}-{arch}.iso")
    assert "qemu-xhci,id=installbus" in args
    assert "usb-storage,drive=stick,bus=installbus.0,removable=on,bootindex=1" in args
    return 1


def media(root, arch, case):
    profile = "core" if case == 9 else "desktop"
    for edition in ("desktop", "core"):
        folder = root / "out" / (arch if edition == "core" else f"desktop-{arch}")
        folder.mkdir(parents=True)
        image = folder / f"blasto-{edition}-{arch}.iso"
        if case == 11 and edition == "core":
            continue
        data = b"" if case == 12 else b"image"
        if case == 13:
            image.symlink_to(folder / "alternate")
        image.write_bytes(b"changed" if case == 14 else data)
        sidecar = image.with_suffix(".iso.sha256")
        sidecar.write_text(f"{hashlib.sha256(data).hexdigest()}  {image.name}\n")
        if case == 34 and edition == "core":
            other = sidecar.rename(folder / "elsewhere")
            sidecar.symlink_to(other)
        if case == 35 and edition == "desktop":
            sidecar.unlink()
            sidecar.mkdir()
    digests = install_usb.media(root, arch, profile)
    return int(set(digests) == {"core", profile})


def select(sysfs, case):
    device = sysfs / "devices/port"
    boot = device / "block/sda"
    boot.mkdir(parents=True)
    block = sysfs / "block"
    block.mkdir()
    (block / "sda").symlink_to(boot)
    (boot / "dev").write_text("8:16" if case == 25 else "8:0")
    (boot / "removable").write_text("0" if case == 27 else "1")
    if case != 32:
        (boot / "ro").write_text("0" if case == 26 else "1")
    driver = sysfs / "drivers" / ("ahci" if case == 30 else "usb-storage")
    driver.mkdir(parents=True)
    (device / "driver").symlink_to(driver)
    disks = [block / "vda"]
    if case != 24:
        disks.append(block / "sda")
    if case in (23, 33):
        other = block / "sdb"
        other.mkdir()
        (other / "removable").write_text("1" if case == 33 else "0")
        disks.append(other)
    mount = {28: "iso9660 /dev/sda rw 8:0", 29: "iso9660 /dev/sda1 ro 8:1",
             31: "iso9660 /dev/sr0 ro 11:0"}.get(case, "iso9660 /dev/sda ro 8:0")
    remaining = target.candidates(disks, mount, sysfs)
    assert remaining[0] == block / "vda"
    assert case == 31 or block / "sda" not in remaining
    return len(remaining)


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        try:
            if case < 9:
                return launch(root, arch, case)
            if case < 15 or case in (34, 35):
                return media(root, arch, case)
            if case < 22:
                install_usb.validate(SimpleNamespace(boot_only=case == 16, storage=None, efi_repair=case == 18,
                                     network_test="isolated" if case == 17 else "offline", fixture_apps=case == 19,
                                     test_product_link=None, install_docker=case == 20, apt_recover=case == 21,
                                     kernel_recover=False, docker_recover=False))
                return 1
            return select(root, case)
        except (Refused, ValueError, FileNotFoundError):
            return 0
