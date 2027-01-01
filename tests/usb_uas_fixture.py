"""Exercise direct UAS loading, read-only image checks and guest records with no VM."""
import base64
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import usb_uas as probe


def launch(arch, case, work):
    image = work / ("one,two.iso" if case == 1 else "sample.iso")
    kernel = work / "vmlinuz"
    ram = work / "initrd"
    label = b"BLASTO_LIVE_" + b"B3" * 10
    value = b"BLASTO_LIVE".ljust(32) if case == 12 else label
    image.write_bytes(bytes(16 * 2048) + (b"\x01CD001\x01".ljust(40) + value).ljust(2048))
    kernel.write_bytes(b"kernel")
    ram.write_bytes(b"ram")
    source = (image, kernel, ram)
    if 6 <= case <= 8:
        source[case - 6].unlink()
    if 9 <= case <= 11:
        old = source[case - 9]
        old.rename(work / "elsewhere")
        old.symlink_to(work / "elsewhere")
    qmp = {2: -1, 3: 2, 4: 8.0, 5: True}.get(case, 8)
    if case == 13:
        arch = "armhf"
    if case == 14:
        kernel.write_bytes(b"")
    args = probe.command(arch, image, work, work, qmp)
    options = list(zip(args, args[1:]))

    def values(name):
        return [v for k, v in options if k == name]

    program, console = ("x86_64", "ttyS0") if arch == "amd64" else ("aarch64", "ttyAMA0")
    assert args[0] == "qemu-system-" + program and "-nodefaults" in args and "-netdev" not in args
    assert values("-nic") == ["none"] and values("-chardev") == ["socket,id=control,fd=8"]
    assert values("-mon") == ["chardev=control,mode=control"] and values("-monitor") == ["none"]
    assert values("-kernel") == [str(kernel)] and values("-initrd") == [str(ram)]
    assert values("-append") == ["console=tty0 console=" + console + ",115200 systemd.gpt_auto=0 "
                                  "blasto.volume=" + label.decode()]
    assert values("-drive") == ["if=none,id=stick,format=raw,readonly=on,file=" + str(image).replace(",", ",,")]
    return values("-device") == ["qemu-xhci,id=controller", "usb-uas,id=adapter,bus=controller.0,port=1",
                                  "scsi-hd,bus=adapter.0,scsi-id=0,lun=0,drive=stick,removable=on"]


def block(case, work):
    image = work / "core.iso"
    inserted = {"ro": True, "file": str(image), "drv": "raw"}
    drive = {"inserted": inserted, "device": "stick"}
    blocks = [drive]
    if case == 16:
        blocks.append({"device": "empty"})
    if case == 17:
        blocks.clear()
    if case == 18:
        blocks.append(drive)
    if case == 19:
        blocks.append({"device": "other", "inserted": inserted})
    if case == 20:
        drive["device"] = "other"
    if case == 21:
        del drive["inserted"]
    if case == 22:
        drive["inserted"] = None
    if case == 23:
        inserted["file"] += ".old"
    if case == 24:
        inserted["drv"] = "qcow2"
    if 25 <= case <= 27:
        inserted["ro"] = [False, 1, "on"][case - 25]
    if case == 28:
        del inserted["ro"]
    if case == 29:
        blocks.append(None)
    if case == 30:
        blocks = drive
    probe.inspect_media(blocks, image)
    return True


def guest(case):
    lines = [b"BLASTO_MEDIA /dev/sda", b"BLASTO_LIVE_OVERLAY", b"BLASTO_PRIVATE_READY",
             b"BLASTO_USB_PATH xhci_hcd uas 5000 0x1b36 0x000d 0x0c0330", b"BLASTO_UAS_READY"]
    if 33 <= case <= 37:
        lines.pop(case - 33)
    if 38 <= case <= 42:
        lines.insert(0, lines[case - 38])
    if case == 43:
        lines[2], lines[3] = lines[3], lines[2]
    if 44 <= case <= 50:
        a, b = [(b"xhci_hcd", b"ehci-pci"), (b"uas", b"usb-storage"), (b"5000", b"480"),
                (b"0x1b36", b"0x1033"), (b"0x000d", b"0x0194"), (b"0x0c0330", b"0x0c0320"),
                (b"BLASTO", b"prefix BLASTO")][case - 44]
        lines[3] = lines[3].replace(a, b)
    if case == 51:
        lines[0] += b"1"
    if case == 52:
        lines[4] += b" extra"
    if 53 <= case <= 56:
        lines.append((b"Kernel panic", b"BLASTO_TEST_FAILED", b"BLASTO_LIVE_FAILED device",
                      b"BLASTO_USB_READY")[case - 53])
    if case == 57:
        lines[0] = b"BLASTO_MEDIA /dev/sr0"
    if case == 58:
        lines.insert(2, b"[    2.250] Device ready")
    eol = b"\n" if case == 32 else b"\r\n"
    probe.verify(eol.join(lines) + eol)
    return True


def payload(case):
    events = iter([("wait", b"BLASTO_CONSOLE_READY"), ("send", b"stty -echo"),
                   ("wait", b"\r\nBLASTO_PRIVATE_READY\r\n"), ("send", b"set -o pipefail"),
                   ("wait", b"\r\nBLASTO_UAS_READY\r\n")])

    class Console:
        def send(self, line):
            action, start = next(events)
            assert action == "send" and line.startswith(start)
            if line.startswith(b"set "):
                control, header, encoded = line.split(b"\n", 2)
                assert control == b"set -o pipefail"
                assert b"| bash -se || printf" in header and b"BLASTO_%s_FAILED" in header
                assert encoded.endswith(b"\nUSBTEST")
                self.script = base64.b64decode(encoded.split(b"\nUSBTEST")[0])

        def wait(self, pattern):
            action, reply = next(events)
            assert action == "wait"
            if case == 60 and b"PRIVATE" in reply:
                reply = b"unconfirmed"
            if case == 61 and b"UAS" in reply:
                reply = b"BLASTO_UAS_READY pending\n"
            if not re.search(pattern, reply):
                raise ValueError("Missing test signal")

    console = Console()
    probe.confirm(console)
    assert not list(events)
    assert console.script == probe.GUEST and console.script.startswith(probe.usb_path.PROBE)
    subprocess.run(["bash", "-n"], input=console.script, check=True, timeout=8)
    return all(v in console.script for v in (b"ro(,|$)", b"/sys/block/sda/ro", b"/sys/block/sda/removable",
                                              b"/sys/block/loop1/ro", b"/dev/sr0", b"/dev/sdb", b"/dev/vda"))


def measure(arch, case):
    if not 0 <= case <= 61:
        raise AssertionError("Unexpected UAS scenario")
    try:
        if case >= 59:
            return int(payload(case))
        if case >= 31:
            return int(guest(case))
        with TemporaryDirectory() as temporary:
            work = Path(temporary).resolve()
            return int(launch(arch, case, work) if case < 15 else block(case, work))
    except ValueError:
        return 0
