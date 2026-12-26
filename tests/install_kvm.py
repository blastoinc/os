"""Check an offline Core installation and Btrfs restore on a native Linux host."""
from pathlib import Path
import runpy
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

# The hosted path uses isolated Python (-IS), after dropping privileges.
TESTS = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(TESTS))

import install_usb
import live_kvm


def exercise(arch):
    live_kvm.preflight(arch)
    before = install_usb.media(TESTS.parent, arch, "core")
    run = runpy.run_path(str(TESTS / "install-vm.py"))["run"]
    # Do not accept disk paths, networking, credentials or arbitrary QEMU arguments.
    with TemporaryDirectory(prefix="blasto-kvm-") as tmp:
        folder = Path(tmp).resolve()
        if "," in str(folder) or "," in str(TESTS):
            raise ValueError("Use paths without commas for QEMU drive options.")
        disk = folder / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "4G"], check=True)
        password = secrets.token_hex(16).encode()
        for phase in ("install", "installed", "unchanged", "recover", "restored"):
            run(arch, "core", folder, phase, 1800, password=password, kvm=True)
        subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk], check=True)
        if before != install_usb.media(TESTS.parent, arch, "core"):
            raise RuntimeError("The Core ISO changed during the KVM installation test.")
    print(f"{arch} Core offline KVM installation and recovery passed", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in live_kvm.CPUS:
        sys.exit("Choose amd64 or arm64.")
    try:
        exercise(sys.argv[1])
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"KVM installation test stopped. {exc}")
