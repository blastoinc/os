"""Try a read-only USB Attached SCSI source after direct kernel loading in QEMU."""
import argparse
import base64
import io
import os
from pathlib import Path
import runpy
import socket
import subprocess
from tempfile import TemporaryDirectory

import install_usb
import usb_copy
import usb_path
from early_scsi import ROOT, SHARE, direct_kernel, require

EXPECTED = (b"BLASTO_MEDIA /dev/sda", b"BLASTO_LIVE_OVERLAY", b"BLASTO_PRIVATE_READY",
            b"BLASTO_USB_PATH xhci_hcd uas 5000 0x1b36 0x000d 0x0c0330", b"BLASTO_UAS_READY")
GUEST = usb_path.PROBE + b"""test "$(id -un)" = blasto
test "$(id -u)" != 0
test "$(findmnt -nro FSTYPE -M /)" = overlay
test "$(findmnt -nro FSTYPE -M /run/live/media)" = iso9660
findmnt -nro OPTIONS -M /run/live/media | grep -Eq '(^|,)ro(,|$)'
test "$(cat /sys/block/sda/ro)" = 1
test "$(cat /sys/block/sda/removable)" = 1
test "$(cat /sys/block/loop1/ro)" = 1
test ! -e /dev/sr0
test ! -e /dev/vda
test ! -e /dev/sdb
test -r /run/live/media/blasto/system.squashfs
printf 'BLASTO_%s_READY\\n' UAS
"""


def command(arch, iso, folder, share, qmp):
    require(type(qmp) is int and qmp >= 3, "Expected a monitor socket")
    args = direct_kernel(arch, iso, folder, share)
    return [*args, "-chardev", f"socket,id=control,fd={qmp}", "-mon", "chardev=control,mode=control",
            "-device", "qemu-xhci,id=controller",
            "-device", "usb-uas,id=adapter,bus=controller.0,port=1",
            "-drive", "if=none,id=stick,format=raw,readonly=on,file=" + str(iso).replace(",", ",,"),
            "-device", "scsi-hd,bus=adapter.0,scsi-id=0,lun=0,drive=stick,removable=on"]


def verify(data):
    prefixes = (b"BLASTO_MEDIA", b"BLASTO_LIVE_", b"BLASTO_PRIVATE_", b"BLASTO_USB_", b"BLASTO_UAS_")
    lines = tuple(s for s in data.splitlines() if s.startswith(prefixes))
    require(lines == EXPECTED, "Missing UAS live drive or guest confirmation")
    require(all(t not in data for t in (b"Kernel panic", b"BLASTO_TEST_FAILED", b"BLASTO_LIVE_FAILED")),
            "Guest reported a failure")


def inspect_media(blocks, iso):
    require(type(blocks) is list and all(type(b) is dict for b in blocks), "Invalid block list")
    active = [b for b in blocks if "inserted" in b]
    require(len(active) == 1 and active[0].get("device") == "stick", "Expected only the USB source")
    image = active[0]["inserted"]
    require(type(image) is dict and image.get("ro") is True and image.get("file") == str(iso) and
            image.get("drv") == "raw", "Expected the original read-only ISO")


def confirm(console):
    console.wait(b"BLASTO_CONSOLE_READY")
    console.send(b"stty -echo && export TERM=dumb && printf '\\nBLASTO_%s_READY\\n' PRIVATE")
    console.wait(rb"(?:^|\n)BLASTO_PRIVATE_READY\r?\n")
    console.send(b"set -o pipefail\nbase64 -d <<'USBTEST' | bash -se || printf 'BLASTO_%s_FAILED\\n' TEST\n" +
                 base64.encodebytes(GUEST) + b"USBTEST")
    console.wait(rb"(?:^|\n)BLASTO_UAS_READY\r?\n")


def run_guest(arch, iso, folder, vm, env):
    parent, child = socket.socketpair()
    with parent, child:
        args = command(arch, iso, folder, SHARE, child.fileno())
        log = io.BytesIO()
        proc = subprocess.Popen(args, env=env, pass_fds=[child.fileno()], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        child.close()
        try:
            serial = vm["Serial"](proc, log, 650)
            with vm["monitor"](parent) as ask:
                inspect_media(ask({"execute": "query-block"}), iso)
                confirm(serial)
                verify(log.getvalue())
                usb_copy.check_io(ask({"execute": "query-blockstats"}))
                ask({"execute": "system_powerdown"})
            serial.wait()
            require(proc.wait(timeout=15) == 0, "Guest shutdown failed")
            verify(log.getvalue())
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            proc.stdin.close()
            proc.stdout.close()


def exercise(arch):
    require(arch in ("amd64", "arm64"), "Choose a supported CPU")
    require(os.getuid() == os.geteuid() != 0, "Run as an ordinary user")
    before = install_usb.media(ROOT, arch, "core")
    iso = ROOT / "out" / arch / f"blasto-core-{arch}.iso"
    vm = runpy.run_path(str(ROOT / "tests/install-vm.py"))
    env = os.environ.copy()
    modules = SHARE.parent / "lib/x86_64-linux-gnu/qemu"
    if "QEMU_SHARE" in env and modules.is_dir():
        env.setdefault("QEMU_MODULE_DIR", str(modules))
    with TemporaryDirectory(prefix="blasto-uas-") as tmp:
        folder = Path(tmp).resolve()
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", "stdio:" + str(iso),
                        "-extract", "/blasto/vmlinuz", folder / "vmlinuz",
                        "-extract", "/blasto/initrd", folder / "initrd"],
                       stdin=subprocess.DEVNULL, check=True, timeout=120)
        for run in (1, 2):
            require(before == install_usb.media(ROOT, arch, "core"), "Core ISO changed")
            run_guest(arch, iso, folder, vm, env)
            require(before == install_usb.media(ROOT, arch, "core"), "Core ISO changed")
            print(arch, "verified UAS after direct kernel loading", run, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    try:
        exercise(parser.parse_args().arch)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"UAS check stopped. {error}\n")
