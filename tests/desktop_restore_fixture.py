"""Record real test-runner choices with no guest, drive or network attached."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import desktop_restore
import storage

VM = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))

EXTRA = {
    0: ["--gui"], 1: ["--recover", "--owner"], 2: ["--gui", "--storage", "nvme"],
    3: ["--storage", "nvme"], 4: ["--storage", "nvme"], 5: ["--recover"],
    7: ["--boot-only"], 8: ["--usb-media"], 9: ["--network-test", "internet"],
    10: ["--test-product-link", "vibe"], 11: ["--test-product", "vibe"],
    12: ["--fixture-apps"], 13: ["--fixture-outage"], 14: ["--install-docker"],
    15: ["--efi-repair"], 16: ["--encrypt-home"], 17: ["--apt-recover"],
    18: ["--kernel-recover"], 19: ["--docker-recover"], 20: ["--test-common-apps"],
    21: ["--test-debian-upgrade"],
}


def media(root, arch, edition, data):
    directory = root / "out" / (arch if edition == "core" else "desktop-" + arch)
    directory.mkdir(parents=True, exist_ok=True)
    image = directory / f"blasto-{edition}-{arch}.iso"
    image.write_bytes(data)
    checksum = image.with_suffix(".iso.sha256")
    checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {image.name}\n")
    return image, checksum


def exercise(root, arch, case, *, usb=False, core=True, stray_core=False):
    paired = case in (3, 4, 5)
    edition = "core" if case == 6 else "desktop"
    args = ["install-vm.py", arch, "--profile", edition]
    if not paired:
        args.append("--desktop-recovery")
    if usb:
        args.append("--usb-media")
    args.extend(EXTRA.get(case, []))
    image, checksum = media(root, arch, edition, b"" if case == 23 else b"desktop")
    if core and case in (4, 5):
        media(root, arch, "core", b"core")
    if stray_core:
        media(root, arch, "core", b"unexpected")[1].unlink()
    if case == 22:
        image.unlink()
    if case == 24:
        image.write_bytes(b"changed")
    if case in (25, 27):
        original = image if case == 25 else checksum
        alternate = original.rename(original.with_name("alternate"))
        original.symlink_to(alternate)
    if case == 26:
        checksum.unlink()
    if case == 28:
        checksum.write_text(checksum.read_text().replace(".iso", ".img"))
    disk = root / "out" / f"installed-{edition}-{arch}" / "test.qcow2"
    if case == 29:
        disk.parent.mkdir()
        disk.write_bytes(b"untouched")

    observed = []
    main = VM["main"]
    with (patch.dict(main.__globals__, ROOT=root), patch.object(sys, "argv", args),
          patch.dict(os.environ), patch("subprocess.run") as tool, patch.dict(main.__globals__, run=Mock()),
          redirect_stderr(io.StringIO())):
        def record(*argv, **kw):
            cpu, profile, folder, phase = argv[:4]
            assert cpu == arch and profile == edition and folder == disk.parent
            assert kw["network"] == "offline" and kw["fresh"]
            assert kw["usb"] == ("--usb-media" in args)
            if kw["usb"] or not paired:
                assert kw["password"]
            if phase == "install":
                assert argv[5] == ("--gui" in args)
            observed.append((phase, kw.get("desktop_iso", False)))
            if (case == 30 and phase == "installed") or (case == 31 and phase == "restored"):
                media(root, arch, edition, b"replacement")
            if case == 32 and phase == "installed":
                image.write_bytes(b"replacement")

        main.__globals__["run"].side_effect = record
        try:
            main()
        except SystemExit as error:
            assert error.code == 2 and not observed and not tool.called
            return 0
        except (ValueError, FileExistsError):
            if case == 29:
                assert not observed and not tool.called and disk.read_bytes() == b"untouched"
            elif case in (30, 32):
                assert observed == [("install", False), ("installed", False)]
            elif case == 31:
                assert observed[-1] == ("restored", False)
            else:
                raise
            return 0

    assert observed == [("install", False), ("installed", False), ("recover", not paired), ("restored", False)]
    size = "24G" if "--storage" in args else "8G"
    create, check = tool.call_args_list
    assert create.args[0] == ["qemu-img", "create", "-f", "qcow2", disk, size] and create.kwargs["check"]
    assert check.args[0] == ["qemu-img", "check", disk] and check.kwargs["check"]
    return 2 if paired else 1


def launch(root, arch, case):
    """Stop when the real QEMU command has been built."""
    (root / "vars.fd").touch()
    run = VM["run"]
    profile = "core" if case == 38 else "desktop"
    phase = "repair" if case == 37 else "recover"
    mode = {34: "virtio", 35: "nvme"}.get(case)

    class Recorded(Exception):
        pass

    with (patch.dict(run.__globals__, ROOT=root), patch.dict(os.environ),
          patch.object(subprocess, "Popen", side_effect=Recorded) as start):
        try:
            run(arch, profile, root, phase, 120, controller=mode, desktop_iso=case != 36,
                network="internet" if case == 39 else "offline", usb=case == 40, gui=case == 41,
                kvm=case == 46)
        except ValueError:
            assert not start.called
            return 0
        except Recorded:
            pass
    command = start.call_args.args[0]
    assert "-netdev" not in command and command[command.index("-nic")+1] == "none"
    drives = [arg for i, arg in enumerate(command) if command[i-1] == "-drive" and "if=pflash" not in arg]
    assert len(drives) == 2 and drives[0].endswith(str(root / "test.qcow2"))
    assert drives[1].startswith("if=none,id=cd,format=raw,readonly=on,media=cdrom,file=")
    if case == 36:
        return 2 if drives[1].endswith(f"/out/{arch}/blasto-core-{arch}.iso") else 0
    assert "virtio-gpu-pci" in command
    assert command[command.index("-m")+1] == ("4096" if mode else "2560")
    if mode == "nvme":
        assert any(v.startswith("nvme,") for v in command)
    return int(drives[1].endswith(f"/out/desktop-{arch}/blasto-desktop-{arch}.iso"))


def guest_command(arch, case):
    console = Mock()
    if case < 44:
        try:
            desktop_restore.report(console, "other" if case == 43 else arch, b"FAIL")
        except ValueError:
            assert not console.send.called
            return 0
        command = console.send.call_args.args[0]
        for marker in (b"desktop | " + arch.encode(), b"VM qemu", b"uefi | optical", b"[occupied]",
                       b"overlay", b"iso9660", b"/dev/sr0", b"ro(,|$)", b"/sys/block/loop1/ro", b"= lo"):
            assert marker in command
        console.wait.assert_called_once_with(b"BLASTO_DESKTOP_RECOVERY_OK")
        return int(command.endswith(b"FAIL"))
    storage.report(console, "nvme", arch, "recover", b"FAIL", profile="desktop", desktop_iso=case == 44)
    command = console.send.call_args.args[0]
    assert b"occupied" in command and b"nvme | 24576 MiB" in command
    return 1 if b"desktop | " in command else 2 if b"core | " in command else 0


def measure(arch, case):
    with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
        root = Path(tmp).resolve()
        if case < 33:
            return exercise(root, arch, case)
        if case < 42 or case == 46:
            return launch(root, arch, case)
        return guest_command(arch, case)
