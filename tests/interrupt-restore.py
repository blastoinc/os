#!/usr/bin/env python3
"""Exercise Btrfs restore boundaries on private, newly installed QEMU disks."""
import argparse
import base64
import gzip
import hashlib
from io import BytesIO
import os
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import tempfile
import time

import restore_interruption as restore

ROOT = Path(__file__).resolve().parents[1]
VM = runpy.run_path(str(ROOT / "tests/install-vm.py"))


def control(arch, folder, timeout, password, mode, stage, key):
    restore.validate(key, stage)
    digest = hashlib.sha256((ROOT / "recovery/checkpoints.py").read_bytes()).hexdigest()
    source = (ROOT / "tests/restore_interruption_guest.py").read_bytes()
    payload = base64.encodebytes(gzip.compress(source, mtime=0))
    args = b" ".join((mode.encode(), stage.encode(), key, digest.encode()))
    parent, child = socket.socketpair()
    with parent, child, BytesIO() as log:
        proc = VM["launch"](arch, "core", folder, False, child, restore_disk=mode)
        child.close()
        try:
            console = VM["Serial"](proc, log, timeout)
            VM["sign_in"](console, password)
            console.wait(b"BLASTO_CONSOLE_READY")
            console.send(b"stty -echo; export TERM=dumb; printf 'BLASTO_%s_READY\\n' SILENT")
            console.wait(b"BLASTO_SILENT_READY")
            failure = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
            VM["authenticate"](console, password, failure)
            print(arch, stage, mode, "control VM signed in", flush=True)
            with VM["monitor"](parent) as execute:
                console.deadline = min(console.deadline, time.monotonic() + 600)
                console.send(b"set -o pipefail; base64 -d <<'BLASTORESTORE' | gzip -d | sudo -n python3 -I - " +
                             args + b" && printf 'BLASTO_%s_DONE\\n' CONTROL" + failure +
                             b"\n" + payload + b"BLASTORESTORE")
                if mode == "restore":
                    state = restore.interrupt(console, key, stage, execute, proc)
                else:
                    state = restore.evidence(console, key, stage, inspect=True)
                    console.wait(b"BLASTO_CONTROL_DONE")
                    execute({"execute": "system_powerdown"})
                    console.wait()
                    if proc.wait(timeout=30):
                        raise RuntimeError("The inspection guest did not shut down")
            if password in log.getvalue():
                raise RuntimeError("Unexpected credential echo")
            return state
        except (TimeoutError, RuntimeError, ValueError):
            with tempfile.NamedTemporaryFile(dir=ROOT / "out", prefix="restore-failure-",
                                             suffix=".log", delete=False) as trace:
                trace.write(log.getvalue().replace(password, b"[redacted]"))
                print("Check the private console log", trace.name, flush=True)
            raise
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=30)
            proc.stdin.close()
            proc.stdout.close()


def image(disk, base=None):
    args = ["qemu-img", "create", "-q", "-f", "qcow2"]
    if base is None:
        args += [disk, "4G"]
    else:
        args += ["-F", "qcow2", "-b", base, disk]
    subprocess.run(args, check=True)


def check(disk):
    subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk], check=True)


def base_install(arch, path, timeout, password, *, target):
    path.mkdir()
    disk = path / "test.qcow2"
    image(disk)
    VM["run"](arch, "core", path, "install", timeout, password=password)
    if target:
        VM["run"](arch, "core", path, "installed", timeout, password=password)
    check(disk)
    return disk


def exercise(arch, folder, timeout, stage, target, controller, password, administrator):
    key = (target.parent / "checkpoint").read_bytes()
    restore.validate(key, stage)
    print(arch, "starting", stage, flush=True)
    previous = None
    for mode in ("restore", "inspect"):
        boot = folder / mode
        boot.mkdir()
        image(boot / "test.qcow2", controller)
        disk = boot / "offline.qcow2"
        if previous is None:
            image(disk, target)
        else:
            previous.rename(disk)
        state = control(arch, boot, timeout, administrator, mode, stage, key)
        check(disk)
        previous = disk
        print(arch, stage, mode, state, flush=True)

    # Boot exactly the disk just inspected, with no secondary device attached.
    disk = folder / "test.qcow2"
    previous.rename(disk)
    (folder / "checkpoint").write_bytes(key)
    if state == "original":
        VM["run"](arch, "core", folder, "unchanged", timeout, password=password)
        VM["run"](arch, "core", folder, "recover", timeout, password=password)
    VM["run"](arch, "core", folder, "restored", timeout, password=password)
    check(disk)
    print(arch, stage, "passed read-only inspection, owner sign-in, boot and home checks", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--stage", choices=restore.STAGES, help="Limit a diagnostic run to one boundary")
    args = parser.parse_args()
    if not os.geteuid() or args.timeout < 60:
        parser.error("Use an unprivileged account and a positive boot timeout of at least 60 seconds")
    os.umask(0o077)
    out = ROOT / "out"
    iso = out / args.arch / f"blasto-core-{args.arch}.iso"
    if iso.is_symlink() or not iso.is_file():
        parser.error("Keep the original local Core ISO in place")
    with iso.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if iso.with_suffix(".iso.sha256").read_text() != f"{digest}  {iso.name}\n":
        parser.error("Core ISO checksum mismatch")
    print(args.arch, "Core", digest, flush=True)
    with tempfile.TemporaryDirectory(dir=out, prefix="restore-") as tmp:
        folder = Path(tmp)
        password = secrets.token_hex(16).encode()
        administrator = secrets.token_hex(16).encode()
        target = base_install(args.arch, folder / "target", args.timeout, password, target=True)
        controller = base_install(args.arch, folder / "controller", args.timeout, administrator, target=False)
        for stage in ((args.stage,) if args.stage else restore.STAGES):
            with tempfile.TemporaryDirectory(dir=folder, prefix=stage + "-") as work:
                exercise(args.arch, Path(work), args.timeout, stage, target, controller, password, administrator)
        check(target)
        check(controller)


if __name__ == "__main__":
    main()
