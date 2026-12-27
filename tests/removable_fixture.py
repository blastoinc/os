"""Verify the actual launcher command in a temporary tree with no guest device access."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import boot


def measure(arch, case):
    if case >= 36:
        return verify_path(arch, case)
    if 11 <= case <= 22:
        device = b"BLASTO_MEDIA /dev/sda\r\n"
        proof = b"BLASTO_USB_READY\r\n"
        evidence = (device + proof, b"", device, proof, proof + device,
                    device + device + proof, device.replace(b"sda", b"sr0") + proof,
                    device.replace(b"sda", b"sda1") + proof, device + proof + proof,
                    device + proof.replace(b"READY", b"READY_EXTRA"),
                    device + b"\x1b[?2004l\r" + proof, device + b"prefix " + proof)[case - 11]
        return int(boot.removable_boot(evidence))
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder / "scripts").mkdir()
        shutil.copy(boot.ROOT / "scripts/vm", folder / "scripts/vm")
        for name in ("OVMF/OVMF_VARS_4M.fd", "AAVMF/AAVMF_VARS.fd"):
            (folder / name).parent.mkdir()
            (folder / name).write_bytes(b"vars")
        emulator = folder / ("qemu-system-x86_64" if arch == "amd64" else "qemu-system-aarch64")
        emulator.write_text("#!/bin/bash\nprintf '%s\\0' \"$@\"\n")
        emulator.chmod(0o700)
        profile = {1: "desktop", 6: "docker", 7: "recovery", 9: "desktop"}.get(case, "core")
        if case in (26, 27, 28):
            profile = "desktop"
        mode = "live" if case in (8, 9) else "invalid" if case in (10, 35) else "live-usb"
        controllers = ("qemu-xhci", "nec-usb-xhci", "usb-ehci")
        extra = []
        if 23 <= case <= 28:
            extra = [controllers[(case - 23) % 3]]
        elif 29 <= case <= 35:
            extra = (["usb-host"], ["usb-ehci", "extra"], [""], ["qemu-xhci,id=x"],
                     ["/dev/sda"], ["USB-EHCI"], ["usb-ehci"])[case - 29]
        directory = arch if profile == "core" else profile + "-" + arch
        media = Path("out", directory, f"blasto-{profile}-{arch}.iso")
        (folder / media).parent.mkdir(parents=True)
        if case == 3:
            (folder / media).touch()
        elif case == 4:
            (folder / media).symlink_to(emulator)
        elif case == 5:
            (folder / media).mkdir()
        elif case != 2:
            (folder / media).write_bytes(b"image")
        env = {"PATH": f"{folder}:{os.environ['PATH']}", "QEMU_SHARE": temp,
               "BLASTO_PROFILE": profile, "BLASTO_DISPLAY": "none"}
        result = subprocess.run(["scripts/vm", arch, mode, *extra], cwd=folder, env=env, timeout=10, capture_output=True)
        if result.returncode:
            assert not result.stdout
            return 0
        args = result.stdout.decode().split("\0")[:-1]
        assert "-nodefaults" in args and "-netdev" not in args
        drives = [v for i, v in enumerate(args) if i and args[i-1] == "-drive" and "if=pflash" not in v]
        assert len(drives) == 1 and drives[0].endswith(",file=" + str(media))
        devices = [v for i, v in enumerate(args) if i and args[i-1] == "-device"]
        if mode == "live":
            assert drives[0].startswith("if=none,id=cd,format=raw,readonly=on,media=cdrom,")
            assert any("cd,drive=cd" in d for d in devices)
            return 2
        assert drives[0] == f"if=none,id=stick,format=raw,readonly=on,file={media}"
        expected = extra[0] if extra else "qemu-xhci"
        assert [d for d in devices if d.endswith(",id=controller")] == [expected + ",id=controller"]
        assert "usb-storage,drive=stick,bus=controller.0,removable=on,bootindex=1" in devices
        assert not any("usb-host" in a or "/dev/" in a or "qcow2" in a for a in args)
        return 1


def verify_path(arch, case):
    from usb_path import observed, select
    start = b"BLASTO_MEDIA /dev/sda\r\n"
    end = b"BLASTO_USB_READY\r\n"
    model = "usb-ehci"
    row = b"BLASTO_USB_PATH ehci-pci usb-storage 480 0x8086 0x24cd 0x0c0320"
    if case in (36, 37):
        model = "qemu-xhci" if case == 36 else "nec-usb-xhci"
        pci = b"0x1b36 0x000d" if case == 36 else b"0x1033 0x0194"
        row = b"BLASTO_USB_PATH xhci_hcd usb-storage 5000 " + pci + b" 0x0c0330"
    probe = row + b"\r\n"
    if case <= 38:
        assert select(model) == model
        return int(observed(start + b"\x1b[?2004l\r" + probe + end, model))
    if case == 39:
        return int(observed(start + probe + end, "nec-usb-xhci"))
    if case < 54:
        log = (
            start + end, start + probe, probe + end, probe + start + end, start + end + probe,
            start + probe * 2 + end, start + b"prefix " + probe + end,
            start + row + b" extra\n" + end,
            start + probe.replace(b"ehci-pci", b"xhci_hcd") + end,
            start + probe.replace(b"usb-storage", b"uas") + end,
            start + probe.replace(b"480", b"12") + end,
            start + probe.replace(b"8086", b"1033") + end,
            start + probe.replace(b"24cd", b"000d") + end,
            start + probe.replace(b"0320", b"0330") + end,
        )[case - 40]
        return int(observed(log, model))
    if case < 58:
        try:
            select(("usb-host", "usb-ehci,addr=3", "USB-EHCI", "")[case - 54])
        except ValueError:
            return 0
        return 1
    if case in (58, 59):
        import base64
        import gzip
        import usb_path
        command = boot.checks(arch, "core", 0, "none", "live", usb=True,
                              usb_controller=model if case == 58 else None)
        raw = command.split(b"\n", 2)[2].split(b"BLASTOTEST\n")[0]
        guest = gzip.decompress(base64.b64decode(raw))
        assert guest.endswith((boot.ROOT / "tests/guest-check").read_bytes())
        subprocess.run(["bash", "-n"], input=guest, check=True, timeout=5)
        return int(guest.startswith(usb_path.PROBE))
    options = (["--live"], ["--offline-only"], ["--live-kvm"], ["--live-usb", "--cpu-model", "Nehalem-v1"])[case - 60]
    with TemporaryDirectory() as temp:
        # Run an isolated parser. A regression cannot launch a VM here.
        root = Path(temp)
        for src in ("boot.py", "live_cpu.py", "usb_path.py"):
            shutil.copy(boot.ROOT / "tests" / src, root / src)
        cmd = ["python3", "-B", str(root / "boot.py"), arch, *options, "--usb-controller", model]
        result = subprocess.run(cmd, cwd=temp, timeout=10, capture_output=True)
        assert result.returncode == 2 and b"error: " in result.stderr and not result.stdout
        return 0
