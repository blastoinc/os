"""Isolated tests for the EFI package path, firmware options and live serial evidence."""
import base64
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import boot
from preview_fixture import loader
import secure_live as live
import secure_media as media


def build_packages(root, arch, case, *, disk=False):
    """Two synthetic Debian packages with distinct EFI files. No maintainer scripts."""
    tag = "x64" if arch == "amd64" else "aa64"
    platform = "x86_64" if arch == "amd64" else "arm64"
    optical = ("grub" if case == 13 else "gcd") + tag
    parts = [("shim-signed", f"shim/shim{tag}.efi.signed"),
             (f"grub-efi-{arch}-signed", f"grub/{platform}-efi-signed/{optical}.efi.signed")]
    cache = root / "cache"
    cache.mkdir()
    pins = []
    for i, (name, file) in enumerate(parts):
        folder = root / name
        control = folder / "DEBIAN/control"
        control.parent.mkdir(parents=True)
        control.parent.chmod(0o755)
        control.write_text(f"Package: {name}\nVersion: 1\nArchitecture: {arch}\n"
                           "Maintainer: Test <test@example.invalid>\nDescription: Disposable test data\n")
        source = folder / "usr/lib" / file
        source.parent.mkdir(parents=True)
        image = loader(arch, 11 if case == 11 + i else 12 if case == 17 and i == 0 else 0)
        source.write_bytes(image + bytes([i]))
        package = cache / f"{name}_1_{arch}.deb"
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", folder, package],
                       check=True, stdout=subprocess.PIPE)
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        pins.append(f"{digest}  pool/main/{name[0]}/{name}/{package.name}\n")
        if i == 1:
            if case == 14:
                package.write_bytes(package.read_bytes() + b"x")
            if case == 15:
                package.unlink()
            if case == 16:
                package.symlink_to(package.rename(root / "other.deb"))
    (root / "tests").mkdir()
    (root / "tests/secure-boot.sha256").write_text("".join(pins))
    (root / "unpacked").mkdir()
    with patch.object(media, "ROOT", root):
        values = media.loaders(cache, root / "unpacked", arch, disk=disk)
    return {k: p.read_bytes() for k, p in values.items()} == {
        "BOOT" + tag.upper() + ".EFI": loader(arch, 0) + b"\x00",
        "grub" + tag + ".efi": loader(arch, 0) + b"\x01"}


def input_case(root, arch, case):
    if case < 10:
        text = (media.ROOT / "tests/secure-boot.sha256").read_text()
        rows = [row for row in text.splitlines() if row.endswith(f"_{arch}.deb")]
        shim, grub = rows
        other = "arm64" if arch == "amd64" else "amd64"
        change = [text, "\n".join(reversed(rows)), shim, grub, "\n".join(rows + [shim]),
                  text.replace(shim[:64], "0" * 63), text.replace("pool/main/s/", "pool/main/x/"),
                  text.replace("shim-signed", "shim-unsigned"), text.replace(f"_{arch}.deb", f"_{other}.deb"),
                  text.replace("shim-signed_", "shim-signed_../")][case]
        values = media.packages(arch, change)
        return set(values) == {"shim-signed", f"grub-efi-{arch}-signed"}
    if case <= 17:
        return build_packages(root, arch, case)
    if case <= 23:
        folder = root / "blasto"
        folder.mkdir()
        for name in ("vmlinuz", "initrd", "system.squashfs"):
            (folder / name).write_bytes(name.encode())
        if case == 19:
            (folder / "initrd").unlink()
        if case == 20:
            (folder / "alternative").touch()
        if case == 21:
            (folder / "vmlinuz").write_bytes(b"")
        if case == 22:
            (folder / "initrd").unlink()
            (folder / "initrd").symlink_to("vmlinuz")
        if case == 23:
            (folder / "system.squashfs").write_bytes(b"changed")
        return media.hashes(folder) == {s: hashlib.sha256(s.encode()).hexdigest()
                                        for s in ("vmlinuz", "initrd", "system.squashfs")}
    if case <= 27:
        iso = root / f"blasto-core-{arch}.iso"
        iso.write_bytes(b"source")
        fingerprint = hashlib.sha256(iso.read_bytes()).hexdigest()
        iso.with_suffix(".iso.sha256").write_text(f"{fingerprint}  {iso.name}\n")
        destination = root / "test.iso"
        if case == 24:
            fingerprint = "0" * 64
        if case == 25:
            iso.write_bytes(b"other")
        if case == 26:
            destination.write_bytes(b"keep")
        if case == 27:
            destination.symlink_to(root / "absent")
        with patch.object(media.preview, "payload", side_effect=AssertionError("Started reading the ISO")):
            media.build(arch, "core", root, fingerprint, destination)
        return True
    return cache_case(root, arch, case)


def cache_case(root, arch, case):
    """Use a local cache with disposable files only, including both older cache modes."""
    for d in ("scripts", "tests/windows", "live", "bin"):
        (root / d).mkdir(parents=True)
    script = root / "scripts/cache-boot"
    shutil.copy2(media.ROOT / "scripts/cache-boot", script)
    curl = root / "bin/curl"
    curl.write_text("#!/bin/sh\nexit 95\n")
    curl.chmod(0o700)
    for name, directory in (("live/boot.sha256", "boot-" + arch), ("tests/windows/efi.sha256", "windows-test"),
                            ("tests/secure-boot.sha256", "secure-test")):
        package = root / "out/cache" / directory / f"test_{arch}.deb"
        package.parent.mkdir(parents=True)
        package.write_text(name)
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        (root / name).write_text(f"{digest}  pool/main/t/test/{package.name}\n")
    options = [[], ["--windows-test"], ["--secure-test"], ["--secure-test", "--windows-test"], ["--signed"]]
    result = subprocess.run([script, *options[case - 28]], cwd=root, capture_output=True,
                            env=dict(os.environ, LC_ALL="C", PATH=str(root / "bin") + ":" + os.environ["PATH"]))
    if result.returncode not in (0, 2):
        raise RuntimeError("Unexpected package cache error")
    targets = [f"boot-{arch}", "windows-test", "secure-test"]
    return result.returncode == 0 and result.stdout == f"out/cache/{targets[case-28]}/test_{arch}.deb: OK\n".encode()


def inputs(arch, case):
    with TemporaryDirectory() as tmp:
        try:
            return int(input_case(Path(tmp).resolve(), arch, case))
        except ValueError:
            return 0


def guest_report(arch, case):
    lines = [b"BLASTO_MEDIA /dev/sr0", b"BLASTO_LIVE_OVERLAY",
             b"BLASTO_EFI SecureBoot=1 SetupMode=0 lockdown=integrity " + arch.encode(),
             b"Boot | uefi | optical", b"BLASTO_GUEST_REPORT_OK", b"BLASTO_CLEAN_BASE",
             b"BLASTO_SESSION_READY", b"BLASTO_OFFLINE_OK"]
    profile = "desktop" if case in (1, 2, 3, 4) else "core"
    if case in (1, 3, 4, 5):
        lines.insert(6, b"BLASTO_VM_CHECK_WINDOW")
    if case == 3:
        lines.insert(6, lines[6])
    if case == 4:
        lines[6], lines[7] = lines[7], lines[6]
    if 6 <= case <= 13:
        lines.pop(case - 6)
    if 14 <= case <= 21:
        lines.insert(case - 14, lines[case - 14])
    if case == 22:
        lines.append(b"BLASTO_CHECK_FAILED")
    if case == 23:
        lines[0] = b"BLASTO_MEDIA /dev/sda"
    if case == 24:
        lines[1], lines[2] = lines[2], lines[1]
    if case == 25:
        lines[2] = lines[2].replace(b"SecureBoot=1", b"SecureBoot=0")
    if case == 26:
        lines[2] = lines[2].replace(b"SetupMode=0", b"SetupMode=1")
    if case == 27:
        lines[2] = lines[2].replace(b"integrity", b"none")
    if case == 28:
        lines[2] += b" extra"
    if case == 29:
        lines[3] = b"Boot | uefi | usb"
    if case == 30:
        lines.insert(3, b"BLASTO_EFI failed")
    if case == 31:
        arch = "amd64" if arch == "arm64" else "arm64"
    if case == 32:
        profile = "recovery"
    if case == 33:
        lines.insert(1, b"Normal Linux startup text")
    data = (b"\r\r\n" if case == 33 else b"\n").join(lines)
    return live.observed(data, arch, profile)


def launcher(root, arch, case):
    profile = "desktop" if case == 35 else "core"
    share = root / "share"
    fw = ("OVMF/OVMF_CODE_4M.ms.fd", "OVMF/OVMF_VARS_4M.ms.fd") if arch == "amd64" else (
        "AAVMF/AAVMF_CODE.ms.fd", "AAVMF/AAVMF_VARS.ms.fd")
    code, template = [share / name for name in fw]
    code.parent.mkdir(parents=True)
    code.write_bytes(b"firmware")
    template.write_bytes(b"enrolled")
    iso = root / ("disk,trial.iso" if case == 36 else "trial.iso")
    iso.write_bytes(b"temporary")
    work = root / "work"
    work.mkdir()
    if case == 37:
        code.symlink_to(code.rename(code.parent / "secure.fd"))
    if case == 38:
        code.symlink_to(code.rename(root / "other.fd"))
    if case == 39:
        template.unlink()
    if case == 40:
        template.write_bytes(b"")
    if case == 41:
        template.unlink()
        template.symlink_to(code)
    if case == 42:
        (work / "vars.fd").write_bytes(b"old")
    if case == 43:
        iso.symlink_to(iso.rename(root / "other.iso"))
    if case == 44:
        profile = "recovery"
    if case == 45:
        arch = "unknown"
    args = live.command(arch, profile, iso, work, share, 42)
    files = [v for k, v in zip(args, args[1:]) if k == "-drive"]
    expected = [f"if=pflash,format=raw,readonly=on,file={code.resolve()}",
                f"if=pflash,format=raw,file={work / 'vars.fd'}",
                f"if=none,id=cd,format=raw,readonly=on,media=cdrom,file={str(iso).replace(',', ',,')}"]
    prefix = (["qemu-system-x86_64", "-machine", "q35,smm=on", "-global",
               "driver=cfi.pflash01,property=secure,value=on"] if arch == "amd64"
              else ["qemu-system-aarch64", "-machine", "virt"])
    devices = [v for k, v in zip(args, args[1:]) if k == "-device"]
    dvd = (["ide-cd,drive=cd,bus=ide.0,bootindex=1"] if arch == "amd64"
           else ["virtio-scsi-pci", "scsi-cd,drive=cd,bootindex=1"])
    if profile == "desktop":
        dvd.extend(("virtio-gpu-pci", "virtio-keyboard-pci", "virtio-tablet-pci"))
    return (args[:len(prefix)] == prefix and files == expected and devices == dvd and "-nodefaults" in args
            and "-netdev" not in args and args.count("-nic") == 1 and args[args.index("-nic") + 1] == "none"
            and (work / "vars.fd").read_bytes() == template.read_bytes() == b"enrolled")


def probe(arch, case):
    if case <= 47:
        command = boot.checks(arch, "core", 0, "none", "live", secure=case == 46)
        raw = gzip.decompress(base64.b64decode(b"".join(command.splitlines()[2:-2])))
        return ((live.ROOT / "tests/secure-check").read_bytes() in raw
                and (live.ROOT / "tests/guest-check").read_bytes() in raw)
    options = [{"usb": True}, {"kvm": True}, {"flash": print}, {"probe": print}, {"ethernet": True},
               {"cpu_model": "max"}, {"kernel": "current"}, {"sample": 1}, {"secure": "no"}][case - 48]
    with patch.object(boot.subprocess, "Popen", side_effect=AssertionError("Unexpected QEMU launch")):
        boot.boot(arch, "live", 1, **{"secure": print, **options})
    return True


def measure(arch, case):
    try:
        if case <= 33:
            return int(guest_report(arch, case))
        if case <= 45:
            with TemporaryDirectory() as tmp:
                return int(launcher(Path(tmp).resolve(), arch, case))
        return int(probe(arch, case))
    except (ValueError, FileNotFoundError, FileExistsError):
        return 0
