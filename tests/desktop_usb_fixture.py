"""Exercise the Desktop USB variant of a single-image recovery trial."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import desktop_restore
from desktop_restore_fixture import VM, exercise


def usb_launch(root, arch, case):
    """Inspect the actual media, target and network selected for each start."""
    (root / "vars.fd").touch()
    run = VM["run"]
    phase = {17: "install", 18: "installed", 19: "restored", 30: "install"}.get(case, "recover")
    options = dict(password=b"fixture", usb=True, desktop_iso=case not in (16, 17, 18, 19))
    options.update({
        17: dict(gui=True), 20: dict(controller="nvme"), 21: dict(apt=True),
        22: dict(fresh=False), 23: dict(kernel=True), 24: dict(network="isolated"),
        25: dict(desktop_kvm=True), 26: dict(unlock=b"fixture"), 27: dict(gui=True),
        28: dict(common_apps=True),
    }.get(case, {}))

    class Captured(Exception):
        pass

    with (patch.dict(run.__globals__, ROOT=root), patch.dict(os.environ),
          patch.object(subprocess, "Popen", side_effect=Captured) as start):
        try:
            run(arch, "core" if case == 29 else "desktop", root, phase, 120, **options)
        except ValueError:
            assert not start.called
            return 0
        except Captured:
            pass
    cmd = start.call_args.args[0]
    assert not any("usb-host" in arg or "/dev/" in arg or "media=cdrom" in arg for arg in cmd)
    assert "-netdev" not in cmd and cmd[cmd.index("-nic")+1] == "none"
    drives = [arg for i, arg in enumerate(cmd) if cmd[i-1] == "-drive" and "if=pflash" not in arg]
    assert drives[0] == f"if=none,id=target,format=qcow2,file={root / 'test.qcow2'}"
    assert any("serial=BLASTO-TARGET" in arg and "virtio-blk" in arg for arg in cmd)
    if phase in ("installed", "restored"):
        assert len(drives) == 1 and not any("usb-storage" in arg for arg in cmd)
        return 1
    assert "qemu-xhci,id=installbus" in cmd
    assert "usb-storage,drive=stick,bus=installbus.0,removable=on,bootindex=1" in cmd
    folder = arch if case == 16 else "desktop-" + arch
    edition = "core" if case == 16 else "desktop"
    iso = root / "out" / folder / f"blasto-{edition}-{arch}.iso"
    assert drives[1:] == [f"if=none,id=stick,format=raw,readonly=on,file={iso}"]
    if case == 16:
        return 2
    assert "virtio-gpu-pci" in cmd
    return 1


def usb_command(arch, case):
    console = Mock()
    try:
        desktop_restore.report(console, "other" if case == 33 else arch, b"FAIL",
                               usb=case != 34, kvm=case in (32, 34))
    except ValueError:
        assert not console.send.called
        return 0
    command = console.send.call_args.args[0]
    for marker in (b"desktop | " + arch.encode(), b"VM qemu", b"[occupied]", b"overlay", b"iso9660",
                   b"ro(,|$)", b"/sys/block/loop1/ro", b"= lo"):
        assert marker in command
    assert (b"VM kvm" in command) == (case == 34)
    for value in (b"uefi | optical", b"/dev/sr0"):
        assert (value in command) == (case == 34)
    for value in (b"uefi | usb", b"/dev/sda"):
        assert (value in command) == (case != 34)
    console.wait.assert_called_once_with(b"BLASTO_DESKTOP_RECOVERY_OK")
    return int(command.endswith(b"FAIL"))


def measure(arch, case):
    with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
        root = Path(tmp).resolve()
        if case < 15:
            # Reuse the original recovery scenarios with a USB source and no dependency on a Core build.
            scenario = (0, 1, 5, 5, 7, 2, 9, 15, 16, 12, 30, 31, 24, 22, 29)[case]
            return exercise(root, arch, scenario, usb=True, core=case != 2, stray_core=case == 1)
        if case < 31:
            return usb_launch(root, arch, case)
        return usb_command(arch, case)
