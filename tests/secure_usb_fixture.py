"""Exercise the enrolled USB path with isolated files and synthetic guest reports."""
import base64
from contextlib import redirect_stdout
import gzip
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import boot
import secure_live as live
import usb_copy


def report(arch, profile):
    rows = [b"BLASTO_MEDIA /dev/sda", b"BLASTO_LIVE_OVERLAY",
            b"BLASTO_EFI SecureBoot=1 SetupMode=0 lockdown=integrity " + arch.encode(),
            b"Boot | uefi | other", b"BLASTO_USB_COPY_REFUSED", b"BLASTO_GUEST_REPORT_OK", b"BLASTO_CLEAN_BASE"]
    if profile == "desktop":
        rows.append(b"BLASTO_VM_CHECK_WINDOW")
    return rows + [b"BLASTO_SESSION_READY", b"BLASTO_OFFLINE_OK"]


def serial(arch, case):
    profile = "desktop" if case in (1, 3, 4, 5) else "core"
    rows = report(arch, profile)
    if case == 2:
        rows.insert(2, b"ordinary Linux output")
    if case == 3:
        rows.pop(7)
    if case == 4:
        rows.insert(7, rows[7])
    if case == 5:
        rows[7], rows[8] = rows[8], rows[7]
    if 6 <= case <= 14:
        rows.pop(case - 6)
    if 15 <= case <= 23:
        rows.insert(case - 15, rows[case - 15])
    if case == 24:
        rows.append(b"BLASTO_CHECK_FAILED")
    if case == 25:
        rows[0] += b"1"
    if 26 <= case <= 28:
        before, after = [(b"SecureBoot=1", b"SecureBoot=0"), (b"SetupMode=0", b"SetupMode=1"),
                         (b"integrity", b"none")][case - 26]
        rows[2] = rows[2].replace(before, after)
    if case == 29:
        rows[2] = report("arm64" if arch == "amd64" else "amd64", profile)[2]
    if case == 30:
        rows[0] = b"BLASTO_MEDIA /dev/sr0"
    if case == 31:
        rows[3] = b"Boot | uefi | usb"
    if case == 32:
        rows[4] = b"BLASTO_USB_READY"
    if case == 33:
        rows[3], rows[4] = rows[4], rows[3]
    if case == 34:
        rows.append(b"BLASTO_USB_COPY_REFUSED_EXTRA")
    return live.observed(b"\r\r\n".join(rows), arch, profile, usb=case != 35)


def firmware(root, arch):
    share = root / "firmware"
    code, template = [share / name for name in live.FIRMWARE[arch]]
    code.parent.mkdir(parents=True)
    code.write_bytes(b"code")
    template.write_bytes(b"enrolled")
    return share, code, template


def launcher(root, arch, case):
    share, code, template = firmware(root, arch)
    profile = "desktop" if case == 37 else "core"
    folder = root / ("copy,1" if case == 38 else "copy")
    work = folder / "boot"
    work.mkdir(parents=True)
    stick = (work if case == 42 else folder) / ("other.raw" if case == 39 else "stick.raw")
    with stick.open("xb") as f:
        f.truncate(usb_copy.CAPACITY - (512 if case == 40 else 0))
    if case == 41:
        stick.symlink_to(stick.rename(folder / "other.raw"))
    if case == 43:
        (work / "vars.fd").write_bytes(b"old")
    if case == 44:
        (folder / "other.raw").hardlink_to(stick)
    if case == 47:
        template.unlink()
    args = live.command(arch, profile, stick, work, share, 2 if case == 45 else 5,
                        usb=1 if case == 46 else True)
    devices = [v for k, v in zip(args, args[1:]) if k == "-device"]
    drives = [v for k, v in zip(args, args[1:]) if k == "-drive"]
    prefix = (["qemu-system-x86_64", "-machine", "q35,smm=on", "-global",
               "driver=cfi.pflash01,property=secure,value=on"] if arch == "amd64"
              else ["qemu-system-aarch64", "-machine", "virt"])
    expected = ["qemu-xhci,id=controller", "usb-storage,drive=stick,bus=controller.0,removable=on,bootindex=1"]
    if profile == "desktop":
        expected += ["virtio-gpu-pci", "virtio-keyboard-pci", "virtio-tablet-pci"]
    paths = [str(p).replace(",", ",,") for p in (code, work / "vars.fd", stick)]
    return (args[:len(prefix)] == prefix and devices == expected and "-nodefaults" in args
            and "-netdev" not in args and args.count("-nic") == 1 and args[args.index("-nic") + 1] == "none"
            and drives == [f"if=pflash,format=raw,readonly=on,file={paths[0]}",
                           f"if=pflash,format=raw,file={paths[1]}",
                           f"if=none,id=stick,format=raw,readonly=off,file={paths[2]}"]
            and (work / "vars.fd").read_bytes() == template.read_bytes() == b"enrolled")


def select(root, arch, case):
    if case == 48:
        payload = boot.checks(arch, "core", 0, "none", "live", flash=True, secure=True)
        source = gzip.decompress(base64.b64decode(b"".join(payload.splitlines()[2:-2])))
        return (b" media=usb-copy " in payload and source ==
                (live.ROOT / "tests/secure-check").read_bytes() + (live.ROOT / "tests/guest-check").read_bytes())
    replace = [{"secure": None}, {"flash": print}, {"usb": True}, {"kvm": True},
               {"enrolled_usb": 1}, {"secure": "wrong"}][case - 49]
    with (patch.object(boot, "ROOT", root),
          patch.object(boot.subprocess, "Popen", side_effect=AssertionError("Unexpected launch"))):
        boot.boot(arch, "live", 1, **{"secure": print, "enrolled_usb": True, **replace})
    return True


def trial(root, arch, case):
    profile = "desktop" if case == 56 else "core"
    share, _, template = firmware(root, arch)
    iso = root / f"blasto-{profile}-{arch}.iso"
    iso.write_bytes(b"o" * 2048)
    fingerprint = live.digest(iso)
    iso.with_suffix(".iso.sha256").write_text(f"{fingerprint}  {iso.name}\n")
    boots = []

    def build(cpu, edition, directory, expected, output):
        assert (cpu, edition, directory, expected) == (arch, profile, root, fingerprint)
        output.write_bytes(b"x" * 2048)
        return live.digest(output)

    def start(cpu, mode, timeout, edition, *, repeat, secure, enrolled_usb):
        assert (cpu, mode, edition, timeout) == (arch, "live", profile, 60)
        assert repeat is bool(boots) and enrolled_usb is True
        args = secure(5)
        stick = next(root.glob("secure-live-*/stick.raw"))
        assert stick.stat().st_size == 4096
        assert f"if=none,id=stick,format=raw,readonly=off,file={str(stick).replace(',', ',,')}" in args
        if repeat:
            assert boots == [stick]
        boots.append(stick)
        if (case == 57 and not repeat) or (case == 58 and repeat):
            with stick.open("r+b") as f:
                f.seek(4095 if repeat else 0)
                f.write(b"y")
        if case == 59:
            iso.write_bytes(b"a" * 2048)
        if case == 60:
            template.write_bytes(b"changed")
        if case == 61:
            (stick.parent / "trial.iso").write_bytes(b"m" * 2048)
        rows = report(cpu, edition)
        if case == 62 and repeat:
            rows.pop(4)
        path = root / f"{repeat}.log"
        path.write_bytes(b"\n".join(rows))
        return path, 0

    with (patch.object(live, "SHARE", share), patch.object(live.secure_media, "build", build),
          patch.object(usb_copy, "CAPACITY", 4096), patch.object(live, "boot", start),
          redirect_stdout(io.StringIO())):
        live.exercise(arch, profile, root, "0" * 64 if case == 63 else fingerprint, 60, usb=True)
    return len(boots) == 2 and not boots[0].exists() and live.digest(iso) == fingerprint


def measure(arch, case):
    try:
        if case < 36:
            return int(serial(arch, case))
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            if case < 48:
                return int(launcher(root, arch, case))
            if case < 55:
                return int(select(root, arch, case))
            return int(trial(root, arch, case))
    except (ValueError, FileNotFoundError, FileExistsError):
        return 0
