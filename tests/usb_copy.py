"""Boot the live ISO twice on a writable emulated USB stick. No host devices."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from boot import ROOT, boot
from controller_probe import SHARE, digest, require, safe_path

CAPACITY = 4 * 1024**3
EXPECTED = (b"BLASTO_MEDIA /dev/sda", b"BLASTO_LIVE_OVERLAY", b"BLASTO_USB_COPY_REFUSED",
            b"BLASTO_GUEST_REPORT_OK", b"BLASTO_CLEAN_BASE")


def observed(data, profile, *, via_hub=False):
    if type(via_hub) is not bool:
        return False
    if profile not in ("core", "desktop"):
        return False
    markers = (b"BLASTO_HUB", b"BLASTO_MEDIA", b"BLASTO_LIVE_", b"BLASTO_USB_", b"BLASTO_GUEST_REPORT",
               b"BLASTO_CLEAN_", b"BLASTO_OFFLINE_", b"BLASTO_CHECK_FAILED",
               b"BLASTO_VM_CHECK_WINDOW", b"BLASTO_SESSION_READY")
    window = (b"BLASTO_VM_CHECK_WINDOW",) if profile == "desktop" else ()
    route = (b"BLASTO_HUB_PATH xhci_hcd hub 1.2 usb-storage 12",) if via_hub else ()
    required = EXPECTED[:2] + route + EXPECTED[2:] + window + (b"BLASTO_SESSION_READY", b"BLASTO_OFFLINE_OK")
    return tuple(s for s in data.splitlines() if s.startswith(markers)) == required


def check_io(blocks):
    """Check QMP's counters for the removable drive, independently of guest output."""
    require(isinstance(blocks, list) and all(isinstance(b, dict) for b in blocks),
            "Invalid block statistics")
    matches = [b.get("stats") for b in blocks if b.get("device") == "stick"]
    require(len(matches) == 1 and isinstance(matches[0], dict), "Expected one USB counter record")
    stats = matches[0]
    for name in ("rd_bytes", "rd_operations"):
        require(type(stats.get(name)) is int and stats[name] > 0, f"Missing USB reads for {name}")
    for name in ("wr_operations", "wr_bytes", "unmap_operations", "unmap_bytes",
                 "invalid_wr_operations", "failed_wr_operations", "invalid_unmap_operations",
                 "failed_unmap_operations"):
        require(type(stats.get(name)) is int and stats[name] == 0, f"Unexpected USB counter for {name}")


def source(directory, profile, arch):
    require(profile in ("core", "desktop") and arch in ("amd64", "arm64"), "Choose a standard ISO")
    path = directory / f"blasto-{profile}-{arch}.iso"
    safe_path(path)
    size = path.stat().st_size
    require(0 < size < CAPACITY and size % 2048 == 0, "Use a sector-aligned ISO below 4 GiB")
    sidecar = path.with_suffix(".iso.sha256")
    safe_path(sidecar)
    fingerprint = digest(path)
    require(sidecar.read_bytes() == f"{fingerprint}  {path.name}\n".encode(), "Changed or missing ISO checksum")
    return path, fingerprint


def prepare(iso, fingerprint, stick):
    """Verify the padded disk against the expected image bytes before the first start."""
    state = hashlib.sha256()
    with iso.open("rb") as original, stick.open("xb") as copy:
        while chunk := original.read(1024**2):
            state.update(chunk)
            copy.write(chunk)
        require(state.hexdigest() == fingerprint, "Source changed while copying")
        length = copy.tell()
        require(length == iso.stat().st_size < CAPACITY, "Unexpected ISO size")
        copy.truncate(CAPACITY)
    zeros = bytes(1024**2)
    for pos in range(length, CAPACITY, len(zeros)):
        state.update(zeros[:CAPACITY - pos])
    expected = state.hexdigest()
    require(digest(stick) == expected, "USB bytes do not match the ISO and zero padding")
    return expected


def verify(iso, fingerprint, stick, original):
    require(stick.stat().st_size == CAPACITY and digest(stick) == original, "USB copy changed")
    require(digest(iso) == fingerprint, "Original media changed")


def devices(stick, directory, *, via_hub=False):
    require(type(via_hub) is bool, "Choose a direct drive or one virtual hub")
    require(stick == directory / "stick.raw" and stick.stat().st_size == CAPACITY, "Missing USB copy")
    path = safe_path(stick)
    args = ["-device", "qemu-xhci,id=controller",
            "-drive", f"if=none,id=stick,format=raw,readonly=off,file={path}"]
    port, priority = "", ",bootindex=1"
    if via_hub:
        args.extend(["-device", "usb-hub,id=bridge,bus=controller.0,port=1"])
        # Leave discovery of downstream devices to the firmware.
        port, priority = "port=1.2,", ""
    return args + ["-device", f"usb-storage,drive=stick,bus=controller.0,{port}removable=on{priority}"]


def command(arch, profile, stick, work, qmp, share=SHARE, *, via_hub=False):
    require(arch in ("amd64", "arm64") and profile in ("core", "desktop"), "Unknown guest")
    require(type(qmp) is int and qmp >= 3, "Pass the QMP socket")
    usb = devices(stick, work, via_hub=via_hub)
    if arch == "amd64":
        emulator, machine = "qemu-system-x86_64", "q35"
        code, template = "OVMF/OVMF_CODE_4M.fd", "OVMF/OVMF_VARS_4M.fd"
    else:
        emulator, machine = "qemu-system-aarch64", "virt"
        code, template = "AAVMF/AAVMF_CODE.fd", "AAVMF/AAVMF_VARS.fd"
    variables = work / "vars.fd"
    with variables.open("xb") as out, (share / template).open("rb") as src:
        shutil.copyfileobj(src, out)
    args = [emulator, "-machine", machine, "-cpu", "max", "-accel", "tcg,thread=single",
            "-smp", "2", "-m", "2048", "-L", str(share / "qemu"), "-no-reboot",
            "-nodefaults", "-display", "none", "-serial", "stdio", "-monitor", "none",
            "-chardev", f"socket,id=control,fd={qmp}", "-mon", "chardev=control,mode=control",
            "-drive", f"if=pflash,format=raw,readonly=on,file={safe_path((share / code).resolve())}",
            "-drive", f"if=pflash,format=raw,file={safe_path(variables)}", *usb]
    if profile == "desktop":
        args.extend(["-device", "virtio-gpu-pci", "-device", "virtio-keyboard-pci",
                     "-device", "virtio-tablet-pci"])
    return args


def exercise(arch, profile, directory, timeout, *, via_hub=False):
    iso, fingerprint = source(directory, profile, arch)
    with TemporaryDirectory(prefix="usb-copy-", dir=directory) as scratch:
        work = Path(scratch)
        stick = work / "stick.raw"
        original = prepare(iso, fingerprint, stick)

        def launch(qmp):
            return command(arch, profile, stick, work, qmp, via_hub=via_hub)

        for repeat in (False, True):
            path, _ = boot(arch, "live", timeout, profile, repeat=repeat, flash=launch, via_hub=via_hub)
            verify(iso, fingerprint, stick, original)
            require(observed(path.read_bytes(), profile, via_hub=via_hub), "Incomplete or conflicting live USB evidence")
            (work / "vars.fd").unlink()
            print(f"{arch} {profile} verified the unchanged 4 GiB USB copy after shutdown", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--profile", choices=("core", "desktop"), default="core")
    parser.add_argument("--timeout", type=int, default=1200)
    parser.add_argument("--via-hub", action="store_true", help="Connect the copy to port 2 of an emulated USB hub")
    args = parser.parse_args()
    require(os.getuid() == os.geteuid() != 0, "Run as an unprivileged build user")
    name = args.arch if args.profile == "core" else f"desktop-{args.arch}"
    directory = ROOT / "out" / name
    require(directory.resolve() == directory and directory.is_dir(), "Missing local build directory")
    with (directory / "vm.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        exercise(args.arch, args.profile, directory, args.timeout, via_hub=args.via_hub)


if __name__ == "__main__":
    main()
