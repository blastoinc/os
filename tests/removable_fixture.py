"""Verify the actual launcher command in a temporary tree with no guest device access."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import boot


def measure(arch, case):
    if case > 10:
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
        mode = "live" if case in (8, 9) else "invalid" if case == 10 else "live-usb"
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
        result = subprocess.run(["scripts/vm", arch, mode], cwd=folder, env=env, timeout=10, capture_output=True)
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
        assert "qemu-xhci,id=controller" in devices
        assert "usb-storage,drive=stick,bus=controller.0,removable=on,bootindex=1" in devices
        assert not any("usb-host" in a or "/dev/" in a or "qcow2" in a for a in args)
        return 1
