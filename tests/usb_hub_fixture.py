"""Measure the USB hub launch, guest path walk and serial records without hardware."""
import base64
import gzip
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import boot
import usb_copy
import usb_hub

MARKER = b"BLASTO_HUB_PATH xhci_hcd hub 1.2 usb-storage 12"


def launcher(arch, case, work):
    firmware = "OVMF/OVMF_{}_4M.fd" if arch == "amd64" else "AAVMF/AAVMF_{}.fd"
    for kind in ("CODE", "VARS"):
        path = work / firmware.format(kind)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(kind.encode())
    profile = "desktop" if case in (1, 3) else "core"
    switch = {4: 1, 5: None, 6: "/dev/sda", 7: "1.2"}.get(case, case not in (2, 3))
    drive = work / "stick.raw"
    drive.write_bytes(bytes(4096))
    with patch.object(usb_copy, "CAPACITY", 4096):
        args = usb_copy.command(arch, profile, drive, work, 7, work, via_hub=switch)
    devices = [b for a, b in zip(args, args[1:]) if a == "-device"]
    drives = [b for a, b in zip(args, args[1:]) if a == "-drive" and "if=pflash" not in b]
    assert drives == [f"if=none,id=stick,format=raw,readonly=off,file={drive}"]
    expected = ["qemu-xhci,id=controller"]
    if switch:
        expected.extend(["usb-hub,id=bridge,bus=controller.0,port=1",
                         "usb-storage,drive=stick,bus=controller.0,port=1.2,removable=on"])
    else:
        expected.append("usb-storage,drive=stick,bus=controller.0,removable=on,bootindex=1")
    if profile == "desktop":
        expected.extend(["virtio-gpu-pci", "virtio-keyboard-pci", "virtio-tablet-pci"])
    assert "-nodefaults" in args and "-nic" not in args and "-netdev" not in args
    return devices == expected


def source(arch, case, work):
    if case in (8, 9):
        wire = boot.checks(arch, "core", False, "none", "live", flash=True, via_hub=case == 8)
        data = wire.split(b"\n", 2)[2].split(b"BLASTOTEST\n")[0]
        script = gzip.decompress(base64.b64decode(data))
        subprocess.run(["bash", "-n"], input=script, check=True, timeout=5)
        expected = usb_hub.probe() if case == 8 else b""
        return script == expected + (boot.ROOT / "tests/guest-check").read_bytes()
    if case in (10, 11, 12):
        with patch.object(boot, "ROOT", work), patch.object(subprocess, "Popen", side_effect=AssertionError):
            boot.boot(arch, "live", 2, flash=[None, False, lambda fd: []][case - 10],
                      via_hub=1 if case == 12 else True)
        return True
    directory = work / "out" / arch
    directory.mkdir(parents=True)
    args = ["usb_copy.py", arch] + (["--via-hub"] if case == 13 else [])
    with patch.object(usb_copy, "ROOT", work), patch.object(sys, "argv", args), \
            patch.object(usb_copy, "exercise") as run:
        usb_copy.main()
    run.assert_called_once_with(arch, "core", directory, 1200, via_hub=case == 13)
    return True


def topology(case, root):
    def attr(node, name, value):
        node.mkdir(exist_ok=True, parents=True)
        (node / name).write_text(value + "\n", encoding="ascii")

    def bind(node, bus, name):
        node.mkdir(exist_ok=True, parents=True)
        driver = root / "bus" / bus / "drivers" / name
        driver.mkdir(exist_ok=True, parents=True)
        (node / "driver").symlink_to(driver)

    bus = "12" if case == 16 else "1"
    port = bus + ("-2" if case == 18 else "-1")
    pci = root / ("external" if case == 17 else "devices") / "pci0" / "controller"
    controller = pci / (("ss" if case == 19 else "usb") + bus)
    if case == 20:
        controller = controller / port
    hub = controller / port
    device = hub / (port + (".3" if case == 21 else ".2"))
    usb = device / (device.name + (":1.1" if case == 22 else ":1.0"))
    disk = usb / "host0" / "target0" / "block" / ("sda1" if case == 23 else "sda")
    disk.mkdir(parents=True)
    (root / "block").mkdir()
    (root / "block/sda").symlink_to(disk)
    attr(pci, "vendor", "0x1033" if case == 24 else "0x1b36")
    attr(pci, "device", "0x000e" if case == 25 else "0x000d")
    attr(pci, "class", "0x0c0320" if case == 26 else "0x0c0330")
    attr(hub, "devpath", "2" if case == 27 else "1")
    attr(device, "devpath", "1.3" if case == 28 else "1.2")
    attr(hub, "speed", "480" if case == 29 else "12")
    attr(device, "speed", "480" if case == 30 else "12")
    attr(hub, "bDeviceClass", "08" if case == 31 else "09")
    if case != 32:
        attr(usb, "bInterfaceClass", "03" if case == 33 else "08")
    if case == 34:
        attr(disk.parent, "bInterfaceClass", "08")
    bind(pci, "pci", "ehci-pci" if case == 35 else "xhci_hcd")
    if case != 36:
        bind(hub / (hub.name + ":1.0"), "usb", "hub-else" if case == 37 else "hub")
    bind(usb, "pci" if case == 38 else "usb", "uas" if case == 39 else "usb-storage")
    return usb_hub.path_record(root).encode() == MARKER


def serial(case):
    desktop = case in (41, 53)
    lines = [b"BLASTO_MEDIA /dev/sda", b"BLASTO_LIVE_OVERLAY", MARKER, b"BLASTO_USB_COPY_REFUSED",
             b"BLASTO_GUEST_REPORT_OK", b"BLASTO_CLEAN_BASE"]
    if desktop and case != 53:
        lines.append(b"BLASTO_VM_CHECK_WINDOW")
    lines.extend([b"BLASTO_SESSION_READY", b"BLASTO_OFFLINE_OK"])
    if case == 42:
        lines.pop(2)
    if case == 43:
        lines.insert(2, MARKER)
    if case == 44:
        lines[2], lines[3] = lines[3], lines[2]
    if 45 <= case <= 50:
        old, wrong = ((b"xhci_hcd", b"ehci-pci"), (b" hub ", b" root "), (b"1.2", b"1.1"),
                      (b"usb-storage", b"uas"), (b"12", b"480"), (b"BLASTO", b"prefix BLASTO"))[case - 45]
        lines[2] = MARKER.replace(old, wrong)
    if case == 51:
        lines[2] += b" extra"
    if case == 52:
        lines.pop(3)
    if case == 54:
        lines.append(b"BLASTO_CHECK_FAILED")
    flag = None if case == 55 else case != 56
    return usb_copy.observed(b"\r\n".join(lines), "desktop" if desktop else "core", via_hub=flag)


def measure(arch, case):
    if not 0 <= case <= 56:
        raise AssertionError("Unknown USB hub case")
    if case >= 40:
        return int(serial(case))
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        try:
            if case < 8:
                return int(launcher(arch, case, work))
            if case < 15:
                return int(source(arch, case, work))
            return int(topology(case, work))
        except (ValueError, FileNotFoundError):
            return 0
