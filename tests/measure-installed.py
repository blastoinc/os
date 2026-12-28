#!/usr/bin/env python3
"""Measure a disposable Btrfs owner install over five offline cold starts."""
import argparse
import base64
import gzip
import hashlib
from io import BytesIO
import json
import os
import re
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import tempfile
import time

import installed_metrics
import qemu_samples
import reduced_memory

ROOT = Path(__file__).resolve().parents[1]
VM = runpy.run_path(str(ROOT / "tests/install-vm.py"))


def sample(folder, arch, profile, password, timeout, *, workload=None, number=None):
    parent, channel = socket.socketpair()
    with parent, channel, BytesIO() as log:
        start = time.monotonic()
        proc = VM["launch"](arch, profile, folder, False, channel, reduced=workload is not None)
        channel.close()
        try:
            console = VM["Serial"](proc, log, timeout, desktop=profile == "desktop")
            VM["sign_in"](console, password)
            console.wait(b"BLASTO_CONSOLE_READY")
            failure = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
            console.send(b"stty -echo; export TERM=dumb; printf 'BLASTO_%s_READY\\n' SILENT")
            console.wait(b"BLASTO_SILENT_READY")
            VM["authenticate"](console, password, failure)
            if profile == "desktop":
                with VM["monitor"](parent) as execute:
                    VM["type_owner"](console, execute, password, failure)
            guest = (ROOT / "tests/installed-sample").read_bytes()
            args = f"{arch} {profile}".encode()
            if number is not None:
                args += f" blasto --host qemu {number}".encode()
            elif workload is not None:
                guest += b"\n" + (ROOT / "tests/installed-workload").read_bytes()
                args += f" blasto {reduced_memory.memory(profile)} {workload}".encode()
            payload = base64.encodebytes(gzip.compress(guest, mtime=0))
            # Start the host marker on its own line even after a shell prompt.
            separate = b"echo; " if number is not None else b""
            console.send(b"set -o pipefail; " + separate + b"base64 -d <<'BLASTOSAMPLE' | gzip -d | bash -s -- " +
                         args + failure + b"\n" + payload + b"BLASTOSAMPLE")
            console.wait(b"BLASTO_SAMPLE_READY")
            elapsed = time.monotonic() - start
            console.wait(b"BLASTO_SAMPLE_DONE")
            if workload is not None:
                console.wait(b"LOW_WORK_OK")
            if profile == "desktop":
                console.send(b"DISPLAY=:0 lxqt-leave --shutdown")
            else:
                VM["poweroff"](parent)
            console.wait()
            if proc.wait(timeout=30) or password in log.getvalue():
                raise RuntimeError("Guest shutdown or input check failed")
            if number is not None:
                return f"{elapsed:.2f}", qemu_samples.capture(log.getvalue())
            body = log.getvalue().split(b"BLASTO_SAMPLE_READY")[-1].split(b"BLASTO_SAMPLE_DONE")[0]
            result = installed_metrics.read(profile, arch, body.decode(errors="replace"), elapsed)
            if workload is not None:
                result["workload"] = reduced_memory.read(
                    profile, workload, log.getvalue().decode(errors="replace"))
            return result
        except RuntimeError:
            # Never print the serial transcript or the private owner login.
            detail = re.search(rb"LOW_TEST_ERROR line [0-9]+|BLASTO_SAMPLE_(?:ERROR line [0-9]+|TIMEOUT (?:core|lxqt-panel|pcmanfm-qt|openbox|xprop))\b",
                               log.getvalue())
            if detail:
                print(detail[0].decode(), flush=True)
            raise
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


def measure(arch, profile, timeout, *, reduced=False, record=False):
    if reduced and record:
        raise ValueError("Choose either idle records or reduced-memory workloads")
    out = ROOT / "out"
    directory = out / (arch if profile == "core" else "desktop-" + arch)
    iso = directory / f"blasto-{profile}-{arch}.iso"
    with iso.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if iso.with_suffix(".iso.sha256").read_text() != f"{digest}  {iso.name}\n":
        raise ValueError("Unexpected installation media checksum")
    name = "workload" if reduced else "installed"
    if record:
        name = "recorded"
    target = out / f"{name}-{profile}-{arch}.json"
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=out, prefix="measure-") as tmp:
        folder = Path(tmp)
        disk = folder / "test.qcow2"
        size = "4G" if profile == "core" else "8G"
        subprocess.run(["qemu-img", "create", "-f", "qcow2", disk, size], check=True)
        password = secrets.token_hex(16).encode()
        for phase in ("install", "installed"):
            VM["run"](arch, profile, folder, phase, timeout, password=password)
        samples = []
        for index in range(reduced_memory.BOOTS if reduced else 5):
            result = sample(folder, arch, profile, password, timeout,
                            workload=index + 1 if reduced else None, number=index + 1 if record else None)
            print(arch, profile, index + 1, "collected" if record else result, flush=True)
            samples.append(result)
        subprocess.run(["qemu-img", "check", "-f", "qcow2", disk], check=True)
        if record:
            summary = qemu_samples.report(arch, profile, samples)
        elif reduced:
            summary = reduced_memory.report(profile, samples)
        else:
            summary = installed_metrics.summarize(samples)
        report = {"architecture": arch, "profile": profile, "layout": "btrfs-root-v1",
                  "installer_sha256": digest, **summary}
        temporary = folder / "samples.json"
        temporary.write_text(json.dumps(report, indent=2) + "\n")
        os.link(temporary, target)
    print("Saved", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--profile", choices=("core", "desktop"), required=True)
    parser.add_argument("--timeout", type=int, default=3600)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record-samples", action="store_true",
                      help="Verify five numbered QEMU starts and retain just their measurement records")
    mode.add_argument("--reduced-memory", action="store_true",
                      help="After normal setup, run two offline workloads with 512 MiB Core or 1 GiB Desktop")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Use an unprivileged build account")
    measure(args.arch, args.profile, args.timeout, reduced=args.reduced_memory, record=args.record_samples)
