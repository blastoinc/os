"""Test the Debian executable chain on temporary live media. Do not install or publish it."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from boot import ROOT, boot
from controller_probe import SHARE, digest, require, safe_path
import secure_media
import usb_copy

FIRMWARE = {
    "amd64": ("OVMF/OVMF_CODE_4M.ms.fd", "OVMF/OVMF_VARS_4M.ms.fd"),
    "arm64": ("AAVMF/AAVMF_CODE.ms.fd", "AAVMF/AAVMF_VARS.ms.fd"),
}


def observed(data, arch, profile, *, usb=False):
    if type(usb) is not bool or arch not in FIRMWARE or profile not in ("core", "desktop"):
        return False
    relevant = (b"BLASTO_MEDIA", b"BLASTO_LIVE_", b"BLASTO_EFI", b"BLASTO_GUEST_REPORT",
                b"BLASTO_CLEAN_", b"BLASTO_VM_CHECK_WINDOW", b"BLASTO_SESSION_",
                b"BLASTO_OFFLINE_", b"BLASTO_CHECK_FAILED", b"Boot | ")
    window = [b"BLASTO_VM_CHECK_WINDOW"] if profile == "desktop" else []
    if usb:
        relevant += (b"BLASTO_USB_",)
    media = b"BLASTO_MEDIA /dev/sda" if usb else b"BLASTO_MEDIA /dev/sr0"
    report = [b"Boot | uefi | other", b"BLASTO_USB_COPY_REFUSED"] if usb else [b"Boot | uefi | optical"]
    expected = [media, b"BLASTO_LIVE_OVERLAY",
                b"BLASTO_EFI SecureBoot=1 SetupMode=0 lockdown=integrity " + arch.encode(),
                *report, b"BLASTO_GUEST_REPORT_OK", b"BLASTO_CLEAN_BASE",
                *window, b"BLASTO_SESSION_READY", b"BLASTO_OFFLINE_OK"]
    return [line for line in data.splitlines() if line.startswith(relevant)] == expected


def firmware(arch, share):
    require(arch in FIRMWARE, "Choose a supported architecture")
    # Debian's *.ms.fd executable names can be symlinks to its secure code.
    code, template = [(share / name).resolve(strict=True) for name in FIRMWARE[arch]]
    require(code != template and all(p.is_relative_to(share) and p.is_file() and p.stat().st_size > 0
                                     for p in (code, template)), "Missing enrolled firmware")
    return code, template


def command(arch, profile, media, work, share, qmp, *, usb=False):
    require(profile in ("core", "desktop"), "Choose a live edition")
    require(type(usb) is bool, "Choose one boot medium")
    code, template = firmware(arch, share)
    path = safe_path(media)
    if usb:
        require(type(qmp) is int and qmp >= 3, "Pass the QMP socket")
        require(media.stat().st_nlink == 1, "Use a separate USB copy")
        stick = usb_copy.devices(media, work.parent)
    variables = work / "vars.fd"
    with template.open("rb") as src, variables.open("xb") as dest:
        shutil.copyfileobj(src, dest)
    require(digest(variables) == digest(template), "Incomplete firmware copy")
    if arch == "amd64":
        args = ["qemu-system-x86_64", "-machine", "q35,smm=on",
                "-global", "driver=cfi.pflash01,property=secure,value=on"]
        dvd = ["-device", "ide-cd,drive=cd,bus=ide.0,bootindex=1"]
    else:
        args = ["qemu-system-aarch64", "-machine", "virt"]
        dvd = ["-device", "virtio-scsi-pci", "-device", "scsi-cd,drive=cd,bootindex=1"]
    storage = stick if usb else ["-drive", f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={path}", *dvd]
    args += ["-cpu", "max", "-accel", "tcg,thread=single", "-m", "2048", "-smp", "2",
             "-L", str(share / "qemu"), "-nodefaults", "-nic", "none", "-no-reboot",
             "-display", "none", "-serial", "stdio", "-monitor", "none",
             "-chardev", f"socket,id=control,fd={qmp}", "-mon", "chardev=control,mode=control",
             "-drive", f"if=pflash,format=raw,readonly=on,file={safe_path(code)}",
             "-drive", f"if=pflash,format=raw,file={safe_path(variables)}", *storage]
    if profile == "desktop":
        args += ["-device", "virtio-gpu-pci", "-device", "virtio-keyboard-pci", "-device", "virtio-tablet-pci"]
    return args


def exercise(arch, profile, directory, expected, timeout, *, usb=False):
    require(type(usb) is bool, "Choose the optical drive or the temporary USB copy")
    original, fingerprint = usb_copy.source(directory, profile, arch)
    require(fingerprint == expected, "Compare the ISO with the original build record")
    inputs = firmware(arch, SHARE)
    before = [digest(p) for p in inputs]
    print("Enrolled firmware SHA-256 (code, template)", *before, flush=True)
    with TemporaryDirectory(prefix="secure-live-", dir=directory) as tmp:
        media = Path(tmp) / "trial.iso"
        checksum = secure_media.build(arch, profile, directory, fingerprint, media, usb=usb)

        drive = media
        if usb:
            drive = Path(tmp) / "stick.raw"
            padded = usb_copy.prepare(media, checksum, drive)

        for repeat in (False, True):
            with TemporaryDirectory(dir=tmp) as scratch:
                def launch(qmp):
                    return command(arch, profile, drive, Path(scratch), SHARE, qmp, usb=usb)

                path, _ = boot(arch, "live", timeout, profile, repeat=repeat, secure=launch, enrolled_usb=usb)
            require(observed(path.read_bytes(), arch, profile, usb=usb), "Incomplete or conflicting Secure Boot evidence")
            if usb:
                usb_copy.verify(media, checksum, drive, padded)
                print("Verified the unchanged 4 GiB USB copy and installer refusal", flush=True)
            require(digest(media) == checksum and usb_copy.source(directory, profile, arch) == (original, fingerprint),
                    "Live media changed")
            require(firmware(arch, SHARE) == inputs and [digest(p) for p in inputs] == before,
                    "Firmware changed")
            print("Verified Secure Boot and integrity lockdown in the temporary live guest", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=tuple(FIRMWARE))
    parser.add_argument("profile", choices=("core", "desktop"))
    parser.add_argument("iso_sha256", help="Standard preview ISO digest from a trusted build record")
    parser.add_argument("--usb-copy", action="store_true",
                        help="Boot the temporary media as a writable 4 GiB USB copy and require installer refusal")
    parser.add_argument("--timeout", type=int, default=1200)
    args = parser.parse_args()
    require(os.getuid() == os.geteuid() != 0, "Run as an unprivileged build user")
    os.umask(0o077)
    directory = ROOT / "out" / (args.arch if args.profile == "core" else f"desktop-{args.arch}")
    require(directory.resolve() == directory and directory.is_dir(), "Missing build directory")
    lock = directory / "vm.lock"
    require(not lock.is_symlink() and (not lock.exists() or lock.is_file()), "Unexpected VM lock")
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        exercise(args.arch, args.profile, directory, args.iso_sha256, args.timeout, usb=args.usb_copy)


if __name__ == "__main__":
    main()
