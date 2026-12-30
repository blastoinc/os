"""Check the real outage test entry point without launching QEMU or touching an image."""
from contextlib import nullcontext, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import runpy
import sys

import guest_products

MAIN = runpy.run_path(str(Path(__file__).with_name("install-vm.py")))["main"]
FLAGS = [
    [], ["--gui"], [], ["--fixture-apps"], ["--test-product-link", "vibe"], ["--boot-only"],
    ["--network-test", "internet"], ["--install-docker"], ["--kernel-recover"],
    ["--test-product", "vibe"], ["--network-test", "mirror"], ["--network-test", "isolated"],
    ["--efi-repair"], ["--storage", "nvme"], ["--apt-recover"], ["--docker-recover"], [], [],
    ["--usb-media"], ["--network-test", "virtual-wifi"],
]


def measure(arch, case):
    args = ["install-vm.py", arch, "--fixture-outage", *FLAGS[case]]
    if case != 2:
        args.extend(("--profile", "desktop"))
    phases = []

    def observe(cpu, profile, directory, phase, timeout, gui=False, apps=False, **options):
        assert cpu == arch and profile == "desktop" and directory == folder and not apps
        test = options["download_test"]
        assert isinstance(test, guest_products.Outage) and bool(options["password"])
        assert options["network"] == "offline" and options["fresh"]
        assert test.gui == (case == 1) and gui == (case == 1 and phase == "install")
        phases.append(phase)

    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        folder = root / "out" / f"installed-desktop-{arch}"
        disk = folder / "test.qcow2"
        if case in (16, 17):
            folder.mkdir(parents=True)
            if case == 16:
                disk.write_bytes(b"existing")
            else:
                disk.symlink_to("missing")
        with patch.dict(MAIN.__globals__, ROOT=root, run=observe), patch.object(sys, "argv", args), \
                patch.object(guest_products, "service") as simulator, redirect_stderr(StringIO()) as error, \
                patch("subprocess.run") as commands, patch("subprocess.Popen", side_effect=AssertionError("Guest")):
            simulator.return_value = nullcontext(simulator)
            try:
                MAIN()
            except SystemExit as exc:
                assert exc.code == 2 and "error:" in error.getvalue() and not folder.exists()
            except (ValueError, FileExistsError):
                assert case in (16, 17)
                assert disk.is_symlink() if case == 17 else disk.read_bytes() == b"existing"
            else:
                simulator.assert_called_once_with(arch)
                assert phases == ["install", "installed", "recover", "restored"]
                assert [call.args[0][:2] for call in commands.call_args_list] == [
                    ["qemu-img", "create"], ["qemu-img", "check"]]
                return 2 if case == 1 else 1
            assert not phases and not commands.called and not simulator.called
            return 0
