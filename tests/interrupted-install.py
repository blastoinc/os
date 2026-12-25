#!/usr/bin/env python3
"""Cut power in a disposable Core VM before its first checkpoint completes."""
import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import runpy
import signal
import socket
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VM = runpy.run_path(str(ROOT / "tests/install-vm.py"))


@contextmanager
def live(folder, arch, timeout):
    parent, child = socket.socketpair()
    with parent, child, (folder / "console.log").open("xb") as log:
        proc = VM["launch"](arch, "core", folder, True, child)
        child.close()
        try:
            console = VM["Serial"](proc, log, timeout)
            console.wait(b"BLASTO_CONSOLE_READY")
            console.send(b"stty -echo; export TERM=dumb")
            yield proc, console, parent
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=30)
            proc.stdin.close()
            proc.stdout.close()


def interrupt(folder, arch, timeout):
    with live(folder, arch, timeout) as (proc, console, parent):
        with VM["monitor"](parent) as execute:
            console.send(b"blasto-install --preview-account || printf 'BLASTO_%s_FAILED\\n' TEST")
            phrase = console.wait(rb"(?:^|[\r\n])(INSTALL vda [0-9a-f]{8})\r?\n").group(1)
            console.send(phrase)
            console.wait(b"Creating the first read-only checkpoint")
            # Freeze the guest before cutting power. Never ask the guest to sync.
            execute({"execute": "stop"})
            if proc.poll() is not None:
                raise RuntimeError("The guest shut down before the interruption")
            proc.kill()
            if proc.wait(timeout=30) != -signal.SIGKILL:
                raise RuntimeError("Expected an abrupt VM stop")
        print(arch, "interrupted during initial checkpoint", flush=True)


def inspect(folder):
    disk = folder / "test.qcow2"
    # Read just the fixed 128 MiB FAT partition at sector 2048. Do not mount it.
    partition = folder / "efi.img"
    opts = ("driver=raw,offset=1048576,size=134217728,file.driver=qcow2,"
            "file.file.driver=file,file.file.filename=" + str(disk).replace(",", ",,"))
    subprocess.run(["qemu-img", "check", "-f", "qcow2", disk], check=True)
    subprocess.run(["qemu-img", "convert", "--image-opts", "-O", "raw", opts, partition], check=True)
    subprocess.run(["fsck.fat", "-n", partition], check=True)
    if subprocess.check_output(["mdir", "-a", "-b", "-i", partition, "::/"]).strip():
        raise RuntimeError("Interrupted installation published EFI entries")
    print("Blank EFI partition confirmed", flush=True)


def retry(folder, arch, timeout):
    disk = folder / "test.qcow2"
    overlay = folder / "retry"
    overlay.mkdir()
    target = overlay / "test.qcow2"
    subprocess.run(["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", disk, target], check=True)
    with live(overlay, arch, timeout) as (proc, console, parent):
        # Require the specific refusal. A generic tool error is not sufficient.
        console.send(b"if blasto-install --preview-account </dev/null; then printf 'BLASTO_%s_FAILED\\n' TEST; "
                     b"else printf 'BLASTO_%s_REFUSED\\n' RETRY; fi")
        console.wait(rb"Disk not eligible \(contains-data\)")
        console.wait(b"BLASTO_RETRY_REFUSED")
        VM["poweroff"](parent)
        console.wait()
        if proc.wait(timeout=30):
            raise RuntimeError("Retry VM failed")
    subprocess.run(["qemu-img", "compare", "-f", "qcow2", "-F", "qcow2", disk, target], check=True)
    print(arch, "refused retry and preserved every sector")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--timeout", type=int, default=3600)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Use an unprivileged account")
    out = ROOT / "out"
    media = out / args.arch / f"blasto-core-{args.arch}.iso"
    with media.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if media.with_suffix(".iso.sha256").read_text() != f"{digest}  {media.name}\n":
        parser.error("Core ISO checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="interrupt-", dir=out) as work:
        folder = Path(work)
        subprocess.run(["qemu-img", "create", "-f", "qcow2", folder / "test.qcow2", "4G"], check=True)
        interrupt(folder, args.arch, args.timeout)
        inspect(folder)
        retry(folder, args.arch, args.timeout)


if __name__ == "__main__":
    main()
