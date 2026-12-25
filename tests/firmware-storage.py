#!/usr/bin/env python3
"""Test firmware disk startup separately from Linux using a standalone GRUB marker."""
import argparse
from io import BytesIO
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile

import storage

ROOT = Path(__file__).resolve().parents[1]
BOOT = runpy.run_path(str(ROOT / "tests/install-vm.py"))


def run(*args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=90)


def image(work, arch):
    target, name = (("arm64-efi", "BOOTAA64.EFI") if arch == "arm64"
                    else ("x86_64-efi", "BOOTX64.EFI"))
    prefix = f"grub-efi-{arch}-bin_"
    (digest, path), = (row.split() for row in (ROOT / "live/boot.sha256").read_text().splitlines()
                       if Path(row.split()[1]).name.startswith(prefix))
    deb = ROOT / "out/cache" / ("boot-" + arch) / Path(path).name
    if not deb.is_file() or deb.is_symlink() or hashlib.sha256(deb.read_bytes()).hexdigest() != digest:
        raise ValueError("GRUB package checksum mismatch")
    run("dpkg-deb", "-x", deb, work)
    (work / "grub.cfg").write_text("echo BLASTO_FIRMWARE_OK\nhalt\n")
    run("grub-mkstandalone", "--directory=" + str(work / "usr/lib/grub" / target), "-O", target,
        "--locales=", "--fonts=", "--themes=", "--modules=normal echo halt", "-o", work / name,
        "boot/grub/grub.cfg=" + str(work / "grub.cfg"))
    filesystem = work / "efi"
    run("mkfs.vfat", "-F", "32", "-C", filesystem, "131072")
    run("mmd", "-i", filesystem, "::EFI", "::EFI/BOOT")
    run("mcopy", "-i", filesystem, work / name, f"::EFI/BOOT/{name}")
    disk = work / "disk.raw"
    with disk.open("xb") as dest:
        dest.truncate(256 * 1024 * 1024)
    run("sgdisk", "-n", "1:2048:+128M", "-t", "1:ef00", disk)
    with filesystem.open("rb") as source, disk.open("r+b") as dest:
        dest.seek(1024 * 1024)
        shutil.copyfileobj(source, dest)
    run("qemu-img", "convert", "-f", "raw", "-O", "qcow2", disk, work / "master.qcow2")


def check(work, arch, model):
    directory = work / model
    directory.mkdir()
    shutil.copyfile(work / "master.qcow2", directory / "test.qcow2")
    parent, child = socket.socketpair()
    with parent, child:
        # Only the new test disk is present. Use fresh UEFI variables for
        # every attempt and never attach installer media or a network.
        proc = BOOT["launch"](arch, "core", directory, False, child,
                              controller=model, network=["-nic", "none"])
        try:
            serial = BOOT["Serial"](proc, BytesIO(), 240)
            serial.wait(b"BLASTO_FIRMWARE_OK")
            return "marker"
        except RuntimeError as exc:
            if str(exc) == "UEFI Interactive Shell":
                return "shell"
            raise
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
            proc.stdin.close()
            proc.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    arch = parser.parse_args().arch
    if os.geteuid() == 0:
        parser.error("Use an unprivileged account")
    changed = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        image(work, arch)
        for model in storage.CONTROLLERS:
            if arch == "arm64" and model == "pvscsi":
                print(arch, model, "skipped, no driver in the test kernel")
                continue
            actual = check(work, arch, model)
            print(arch, model, actual, flush=True)
            if (actual == "marker") != storage.bootable(arch, model):
                changed.append(model)
    if changed:
        sys.exit("Recheck firmware support and installer policy for " + ", ".join(changed))


if __name__ == "__main__":
    main()
