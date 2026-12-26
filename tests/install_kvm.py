"""Check a Core or Desktop installation and Btrfs restore, optionally testing nested VMs."""
from pathlib import Path
import runpy
import secrets
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

# The hosted path uses isolated Python (-IS), after dropping privileges.
TESTS = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(TESTS))

import install_usb
import live_kvm


def exercise(arch, *, desktop=False, nested=False):
    if nested and not desktop:
        raise ValueError("The nested test requires Desktop.")
    live_kvm.preflight(arch)
    edition = "desktop" if desktop else "core"
    before = install_usb.media(TESTS.parent, arch, edition, desktop_only=desktop)
    run = runpy.run_path(str(TESTS / "install-vm.py"))["run"]
    # Do not accept disk paths, networking, credentials or arbitrary QEMU arguments.
    with TemporaryDirectory(prefix="blasto-kvm-") as tmp:
        folder = Path(tmp).resolve()
        if "," in str(folder) or "," in str(TESTS):
            raise ValueError("Use paths without commas for QEMU drive options.")
        disk = folder / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "8G" if desktop else "4G"], check=True)
        password = secrets.token_hex(16).encode()
        for phase in ("install", "installed", "unchanged", "recover", "restored"):
            if desktop:
                start = time.monotonic()
                if nested and phase == "installed":
                    # Only this software-emulated boot has a network adapter.
                    run(arch, edition, folder, phase, 3600, password=password, network="internet", nested="packages")
                else:
                    options = {"nested": before["desktop"]} if nested and phase == "unchanged" else {}
                    run(arch, edition, folder, phase, 3600, password=password, desktop_kvm=True,
                        gui=phase == "install", desktop_iso=phase == "recover", **options)
                print(f"{arch} Desktop {phase} elapsed {time.monotonic() - start:.3f} seconds", flush=True)
                if before != install_usb.media(TESTS.parent, arch, edition, desktop_only=True):
                    raise RuntimeError("The Desktop ISO changed during the KVM installation test.")
            else:
                run(arch, edition, folder, phase, 1800, password=password, kvm=True)
        subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk], check=True)
        if not desktop and before != install_usb.media(TESTS.parent, arch, "core"):
            raise RuntimeError("The Core ISO changed during the KVM installation test.")
    if nested:
        print(f"{arch} two nested KVM Desktop boots and outer recovery passed", flush=True)
    else:
        print(f"{arch} {edition.title()} offline KVM installation and recovery passed", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in live_kvm.CPUS or sys.argv[2:] not in ([], ["--desktop"], ["--nested"]):
        sys.exit("Choose amd64 or arm64 with an optional --desktop or --nested.")
    try:
        exercise(sys.argv[1], desktop=bool(sys.argv[2:]), nested=sys.argv[2:] == ["--nested"])
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"KVM installation test stopped. {exc}")
