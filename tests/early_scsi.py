"""Check Linux media discovery after direct kernel loading, independently of guest firmware."""
import argparse
import io
import os
import re
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

import install_usb

ROOT = Path(__file__).resolve().parents[1]
SHARE = Path(os.environ.get("QEMU_SHARE", "/usr/share"))
MODELS = ("sas1068", "scsi895a")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def volume_id(iso):
    # Direct kernel loading bypasses GRUB. Pass the selected disc's primary
    # volume ID exactly as the bootloader would, without stripping padding.
    with iso.open("rb") as stream:
        stream.seek(16 * 2048)
        descriptor = stream.read(2048)
    require(len(descriptor) == 2048 and descriptor[:7] == b"\x01CD001\x01",
            "Missing ISO primary volume descriptor")
    label = descriptor[40:72]
    require(re.fullmatch(rb"BLASTO_LIVE_[A-F0-9]{20}", label), "Invalid test volume ID")
    return label.decode("ascii")


def direct_kernel(arch, iso, folder, share):
    require(arch in ("amd64", "arm64"), "Unexpected CPU")
    kernel, initrd = folder / "vmlinuz", folder / "initrd"
    for path in (iso, kernel, initrd):
        require(path.resolve() == path and path.is_file() and path.stat().st_size > 0,
                "Use a regular ISO and its extracted kernel and initramfs")
    if arch == "amd64":
        emulator, machine, console = "qemu-system-x86_64", "q35", "ttyS0"
    else:
        emulator, machine, console = "qemu-system-aarch64", "virt", "ttyAMA0"
    args = [emulator, "-machine", machine, "-cpu", "max", "-accel", "tcg,thread=single", "-smp", "2",
            "-m", "1024", "-L", str(share / "qemu"), "-nodefaults", "-no-reboot", "-display", "none",
            "-serial", "stdio", "-monitor", "none", "-nic", "none"]
    if arch == "amd64":
        args += ["-bios", str(share / "seabios/bios-256k.bin")]
    args += ["-kernel", str(kernel), "-initrd", str(initrd),
             "-append", f"console=tty0 console={console},115200 systemd.gpt_auto=0 blasto.volume={volume_id(iso)}"]
    return args


def command(arch, model, iso, folder, share):
    require(model in MODELS, "Unexpected controller")
    args = direct_kernel(arch, iso, folder, share)
    controller = "lsi53c895a,id=optical"
    device = "scsi-cd,bus=optical.0,drive=cd,bootindex=1"
    if model == "sas1068":
        # Give the virtual SAS initiator and the CD distinct nonzero addresses.
        # The guest can see the controller alone when the CD has no WWN.
        controller = "mptsas1068,id=optical,sas_address=0x5000000000000001"
        device += ",channel=0,scsi-id=1,lun=0,wwn=0x5000000000000101"
    medium = "if=none,id=cd,format=raw,readonly=on,media=cdrom,file=" + str(iso).replace(",", ",,")
    return [*args, "-device", controller, "-drive", medium, "-device", device]


def verify(output):
    lines = [line for line in output.splitlines() if line.startswith((b"BLASTO_MEDIA", b"BLASTO_LIVE_"))]
    require(lines == [b"BLASTO_MEDIA /dev/sr0", b"BLASTO_LIVE_OVERLAY"], "Expected one optical live root")
    require(b"Kernel panic" not in output, "Guest kernel failed")


def exercise(arch):
    require(os.getuid() == os.geteuid() != 0, "Run the test as an ordinary user")
    before = install_usb.media(ROOT, arch, "core")
    iso = ROOT / "out" / arch / f"blasto-core-{arch}.iso"
    serial = runpy.run_path(str(ROOT / "tests/install-vm.py"))["Serial"]
    modules = SHARE.parent / "lib/x86_64-linux-gnu/qemu"
    env = os.environ.copy()
    if "QEMU_SHARE" in env and modules.is_dir():
        env.setdefault("QEMU_MODULE_DIR", str(modules))
    with TemporaryDirectory(prefix="blasto-scsi-") as tmp:
        folder = Path(tmp).resolve()
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", "stdio:" + str(iso),
                        "-extract", "/blasto/vmlinuz", folder / "vmlinuz",
                        "-extract", "/blasto/initrd", folder / "initrd"],
                       stdin=subprocess.DEVNULL, check=True, timeout=120)
        for model in MODELS:
            require(before == install_usb.media(ROOT, arch, "core"), "Core ISO changed")
            args = command(arch, model, iso, folder, SHARE)
            log = io.BytesIO()
            proc = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                serial(proc, log, 300).wait(rb"(?:^|\n)BLASTO_LIVE_OVERLAY\r?\n")
                verify(log.getvalue())
            finally:
                # Stop immediately after the read-only root and RAM overlay are ready.
                if proc.poll() is None:
                    proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()
            print(arch, model, "read the live ISO and started the overlay after direct kernel loading", flush=True)
    require(before == install_usb.media(ROOT, arch, "core"), "Core ISO changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    try:
        exercise(parser.parse_args().arch)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Early SCSI test stopped. {error}\n")
