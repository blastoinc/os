"""Exercise cancellation before installing on a new offline QEMU NVMe disk."""
import base64
import gzip
from pathlib import Path

import install_usb


def prepare(args):
    if (args.arch not in ("amd64", "arm64") or args.profile not in ("core", "desktop") or
            args.storage not in (None, "nvme") or args.network_test != "offline" or args.boot_only or
            args.fixture_apps or args.fixture_outage or args.test_product or args.test_product_link or
            args.test_common_apps or args.test_debian_upgrade or args.install_docker or args.encrypt_home or
            args.efi_repair or args.usb_media or args.apt_recover or args.kernel_recover or args.docker_recover or
            (args.profile == "core" and (args.gui or args.desktop_recovery))):
        raise ValueError("Use the standard ISO, a new offline NVMe disk and no other test modes")
    args.storage = "nvme"
    args.gui = args.desktop_recovery = args.profile == "desktop"
    args.owner = args.recover = True


def same_media(root, arch, profile, before):
    if before != install_usb.media(root, arch, profile, desktop_only=profile == "desktop"):
        raise ValueError("The setup ISO changed during the first-use test")


def send(console, failure, script, arguments):
    program = Path(__file__).with_name(script).read_bytes()
    data = base64.encodebytes(gzip.compress(program, mtime=0))
    console.send(b"set -o pipefail\nbase64 -d <<'FIRSTUSE' | gzip -d | python3 -IB - " +
                 arguments + failure + b"\n" + data + b"FIRSTUSE")


def cancel(console, arch, profile, failure):
    if arch not in ("amd64", "arm64") or profile not in ("core", "desktop"):
        raise ValueError("Unexpected first-use guest")
    args = f"{arch} {profile}".encode("ascii")

    def preview():
        send(console, failure, "first_use_guest.py", args)
        return console.wait(rb"BLASTO_PREVIEW_OK ([0-9a-f]{64})\r?\n").group(1)

    before = preview()
    if profile == "desktop":
        send(console, failure, "install-gui-guest.py", b"--controller=nvme --cancel")
    else:
        send(console, failure, "first_use_guest.py", args + b" --cancel")
    console.wait(b"BLASTO_CANCEL_OK")
    if before != preview():
        raise RuntimeError("The live VM report or installation preview changed after cancellation")
    print(arch, profile, "cancelled before confirmation. Same preview with zero writes or discards.", flush=True)
