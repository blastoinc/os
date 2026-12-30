"""Measure the real Desktop EFI test runner without touching a VM or host drive."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from desktop_restore_fixture import VM, media

EXTRA = {
    1: ["--gui"], 2: ["--owner"], 4: ["--recover"], 5: ["--desktop-recovery"],
    6: ["--boot-only"], 7: ["--usb-media"], 8: ["--storage", "nvme"],
    9: ["--network-test", "internet"], 10: ["--network-test", "isolated"],
    11: ["--fixture-apps"], 12: ["--fixture-outage"], 13: ["--install-docker"],
    14: ["--encrypt-home"], 15: ["--apt-recover"], 16: ["--kernel-recover"],
    17: ["--docker-recover"], 18: ["--test-product-link", "vibe"],
    19: ["--test-common-apps"], 20: ["--test-debian-upgrade"], 21: ["--test-product", "vibe"],
}
STAGES = ("install", "installed", "repair", "repaired")


def exercise(root, arch, case):
    profile = "core" if case == 3 else "desktop"
    args = ["install-vm.py", arch, "--profile", profile, "--efi-repair", *EXTRA.get(case, [])]
    image, sidecar = media(root, arch, profile, b"" if case == 23 else b"test")
    if case in (22, 24):
        (image if case == 22 else sidecar).unlink()
    if case == 25:
        image.write_bytes(b"unexpected")
    if case in (26, 27):
        old = image if case == 26 else sidecar
        old.symlink_to(old.rename(old.with_name("alternate")))
    disk = root / "out" / f"installed-{profile}-{arch}" / "test.qcow2"
    if case == 28:
        disk.parent.mkdir()
        disk.write_bytes(b"untouched")

    observed = []

    def record(cpu, edition, folder, stage, timeout, gui=False, apps=False, **opts):
        assert (cpu, edition, folder) == (arch, profile, disk.parent)
        assert opts["password"] and opts["efi"] and opts["fresh"] and opts["network"] == "offline"
        assert opts.get("desktop_iso", False) == (profile == "desktop" and stage == "repair")
        assert gui == (case == 1 and stage == "install") and not apps
        observed.append(stage)
        if 29 <= case <= 32 and stage == STAGES[case - 29]:
            # Even a different ISO with a matching, replacement checksum must be refused.
            media(root, arch, profile, b"changed")

    main = VM["main"]
    with (patch.dict(main.__globals__, ROOT=root, run=record), patch.object(sys, "argv", args),
          patch.object(subprocess, "run") as tool, redirect_stderr(io.StringIO())):
        try:
            main()
        except SystemExit as error:
            assert error.code == 2 and not observed and not tool.called
            return 0
        except (FileExistsError, ValueError):
            if case == 28:
                assert not observed and not tool.called and disk.read_bytes() == b"untouched"
            elif 29 <= case <= 32:
                assert tuple(observed) == STAGES[:case - 28]
            else:
                raise
            return 0
    assert tuple(observed) == STAGES
    first, last = tool.call_args_list
    size = "4G" if profile == "core" else "8G"
    assert first.args[0] == ["qemu-img", "create", "-f", "qcow2", disk, size] and first.kwargs["check"]
    assert last.args[0] == ["qemu-img", "check", disk] and last.kwargs["check"]
    return 2 if profile == "core" else 1


def launch(root, arch, case):
    """Intercept the final command before the emulator could start."""
    run = VM["run"]
    (root / "vars.fd").touch()
    phase = {34: "install", 35: "installed", 36: "repaired", 37: "installed"}.get(case, "repair")
    options = dict(efi=True, password=b"fixture", desktop_iso=phase == "repair", network="offline")
    options.update({
        34: dict(gui=True), 37: dict(desktop_iso=True), 38: dict(desktop_iso=False),
        39: dict(network="isolated"), 40: dict(controller="nvme"), 41: dict(password=None),
        42: dict(fresh=False), 43: dict(usb=True), 44: dict(efi=False), 45: dict(apt=True),
        46: dict(kvm=True), 47: dict(desktop_kvm=True), 48: dict(debian_upgrade=True),
        49: dict(engine=True), 50: dict(download_test=True), 51: dict(unlock=True),
        52: dict(common_apps=True), 53: dict(pressure_restore=True), 54: dict(gui=True),
    }.get(case, {}))
    if case == 55:
        phase = "recover"

    class Recorded(Exception):
        pass

    with (patch.dict(run.__globals__, ROOT=root),
          patch.object(subprocess, "Popen", side_effect=Recorded) as process):
        try:
            run(arch, "desktop", root, phase, 120, **options)
        except ValueError:
            assert not process.called
            return 0
        except Recorded:
            pass
    cmd = process.call_args.args[0]
    assert "-netdev" not in cmd and cmd[cmd.index("-nic") + 1] == "none"
    assert "virtio-gpu-pci" in cmd and cmd[cmd.index("-m") + 1] == "2560"
    drives = [cmd[i+1] for i, arg in enumerate(cmd) if arg == "-drive" and "if=pflash" not in cmd[i+1]]
    assert drives[0] == f"if=none,id=target,format=qcow2,file={root / 'test.qcow2'}"
    assert any(value.startswith("virtio-blk-pci,") and "serial=BLASTO-TARGET" in value for value in cmd)
    iso = root / "out" / f"desktop-{arch}" / f"blasto-desktop-{arch}.iso"
    disc = f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={iso}"
    assert drives[1:] == ([disc] if phase in ("install", "repair") else [])
    return 1


def measure(arch, case):
    with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
        root = Path(tmp).resolve()
        return exercise(root, arch, case) if case < 33 else launch(root, arch, case)
