#!/usr/bin/env python3
"""Simulate a sudden VM stop during a local APT package configuration."""
import argparse
import base64
import gzip
import hashlib
from io import BytesIO
import os
from pathlib import Path
import re
import runpy
import secrets
import socket
import subprocess
import tempfile

import power_update

ROOT = Path(__file__).resolve().parents[1]
VM = runpy.run_path(str(ROOT / "tests/install-vm.py"))


def upgrade(folder, arch, timeout, password):
    parent, child = socket.socketpair()
    with parent, child, BytesIO() as log:
        proc = VM["launch"](arch, "core", folder, False, child)
        child.close()
        try:
            console = VM["Serial"](proc, log, timeout)
            VM["sign_in"](console, password)
            console.wait(b"BLASTO_CONSOLE_READY")
            console.send(b"stty -echo; export TERM=dumb; printf 'BLASTO_%s_READY\\n' SILENT")
            console.wait(b"BLASTO_SILENT_READY")
            failure = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
            VM["authenticate"](console, password, failure)
            print(arch, "authenticated in the new Core installation", flush=True)
            data = (ROOT / "tests/installed-update").read_bytes()
            payload = base64.encodebytes(gzip.compress(data, mtime=0))
            with VM["monitor"](parent) as execute:
                console.send(b"set -o pipefail; base64 -d <<'BLASTOAPT' | gzip -d | bash -s -- power-loss" +
                             failure + b"\n" + payload + b"BLASTOAPT")
                key, free = power_update.interrupt(console, (folder / "checkpoint").read_bytes(), execute, proc)
            if password in log.getvalue():
                raise RuntimeError("Unexpected console input echo")
            (folder / "update-checkpoint").write_bytes(key)
            print(arch, "APT blocked at", free, "MiB free. Version 1 and read-only snapshots unchanged.")
            print(arch, "interrupted while configuring version 2", flush=True)
        except (TimeoutError, RuntimeError):
            stopped = re.search(rb"BLASTO_PACKAGE_CHECK_FAILED ([0-9]{1,5})", log.getvalue())
            if stopped:
                print(arch, "guest check failed at tests/installed-update line", int(stopped[1]), flush=True)
            raise
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=30)
            proc.stdin.close()
            proc.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--timeout", type=int, default=3600)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Use an unprivileged account")
    out = ROOT / "out"
    iso = out / args.arch / f"blasto-core-{args.arch}.iso"
    with iso.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if iso.with_suffix(".iso.sha256").read_text() != f"{digest}  {iso.name}\n":
        parser.error("Core ISO checksum mismatch")
    with tempfile.TemporaryDirectory(dir=out, prefix="power-") as tmp:
        folder = Path(tmp)
        disk = folder / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-f", "qcow2", disk, "4G"], check=True)
        password = secrets.token_hex(16).encode()
        VM["run"](args.arch, "core", folder, "install", args.timeout, password=password)
        upgrade(folder, args.arch, args.timeout, password)
        subprocess.run(["qemu-img", "check", "-f", "qcow2", disk], check=True)
        for phase in ("recover", "restored"):
            VM["run"](args.arch, "core", folder, phase, args.timeout, password=password, apt=True)
        power_update.confirm((folder / "restored.log").read_bytes())
        subprocess.run(["qemu-img", "check", "-f", "qcow2", disk], check=True)
        print(args.arch, "restored version 1 and verified version 2 in the displaced root")


if __name__ == "__main__":
    main()
