#!/usr/bin/env python3
"""Measure memory policies and interrupted package recovery on disposable Core overlays."""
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
import shutil
import socket
import subprocess
import sys
import tempfile
import time

# Hosted KVM runs use an isolated interpreter without site packages.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import core_pressure as pressure
import install_usb
import installed_metrics
import live_kvm

ROOT = Path(__file__).resolve().parents[1]
VM = runpy.run_path(str(ROOT / "tests/install-vm.py"))


def one_boot(console, proc, setting="never"):
    pressure.require(setting in ("never", "mixed"), "Expected a single-boot memory setting")
    option = b" transparent_hugepage=never"
    if setting == "mixed":
        option += b" thp_anon=64K,512K:always"

    def press(data):
        proc.stdin.write(data)
        proc.stdin.flush()

    # Send keys only to this new QEMU process. Never write to grub.cfg.
    original = console.deadline
    console.deadline = min(original, time.monotonic() + 180)
    if console.wait(rb"Blasto OS  \|  Linux 6[.]|Linux version ")[0] == b"Linux version ":
        raise RuntimeError("Missed the temporary boot menu")
    press(b"e")
    console.wait(rb"initrd /@root/boot/initrd\.img-")
    time.sleep(0.6)
    for letter in b"\x0e\x0e\x05" + option:
        press(bytes([letter]))
        time.sleep(0.09)
    console.wait(rb"systemd\.gpt_auto=0 transparent_hugepage=never")
    press(b"\x18")
    info = console.wait(rb"(?i)(command line: [^\r\n]*" + re.escape(option.strip()) +
                        rb"|login:|error: unknown command)")
    if option.strip() not in info[0]:
        raise RuntimeError("Kernel did not receive the one-boot option")
    console.deadline = original


def payload(*, pages=False):
    marker = b"\npage_trial=1\n" if pages else b"\npage_trial=0\n"
    script = (ROOT / "tests/installed-sample").read_bytes() + marker + (ROOT / "tests/core-pressure-guest").read_bytes()
    update = (ROOT / "tests/installed-update").read_bytes()
    pressure.require(script.count(b"INSERT_UPDATE_HERE") == 1, "Missing guest package fixture")
    return script.replace(b"INSERT_UPDATE_HERE", base64.b64encode(update))


def sample(folder, arch, password, setting, timeout, *, kvm=False, pages=False):
    pressure.require(setting in pressure.POLICY and (pages or setting != "mixed"), "Unexpected measurement")
    parent, channel = socket.socketpair()
    with parent, channel, BytesIO() as log:
        start = time.monotonic()
        proc = VM["launch"](arch, "core", folder, False, channel, network=["-nic", "none"], kvm=kvm)
        channel.close()
        try:
            console = VM["Serial"](proc, log, timeout)
            if setting in ("never", "mixed"):
                one_boot(console, proc, setting)
            VM["sign_in"](console, password)
            console.wait(b"BLASTO_CONSOLE_READY")
            failure = b" || printf 'BLASTO_%s_FAILED\\n' TEST"
            console.send(b"stty -echo; export TERM=dumb; printf 'BLASTO_%s_READY\\n' SILENT")
            console.wait(b"BLASTO_SILENT_READY")
            VM["authenticate"](console, password, failure)
            VM["require_clean_packages"](console, failure)
            data = base64.encodebytes(gzip.compress(payload(pages=pages), mtime=0))
            args = f"{arch} core blasto {setting}".encode() + (b" kvm" if kvm else b"")
            console.send(b"set -o pipefail; base64 -d <<'BLASTOSAMPLE' | gzip -d | bash -s -- " +
                         args + failure + b"\n" + data + b"BLASTOSAMPLE")
            console.wait(b"BLASTO_SAMPLE_READY")
            elapsed = time.monotonic() - start
            print(arch, setting, "idle sample started", flush=True)
            console.wait(b"BLASTO_SAMPLE_DONE")
            print(arch, setting, "idle sample completed", flush=True)
            console.wait(b"BLASTO_WORKLOAD_DONE")
            VM["poweroff"](parent, require_kvm=kvm)
            console.wait()
            if proc.wait(timeout=30) or password in log.getvalue():
                raise RuntimeError("Shutdown or credential check failed")
            transcript = log.getvalue()
            body = transcript.split(b"BLASTO_SAMPLE_READY")[-1].split(b"BLASTO_SAMPLE_DONE")[0]
            idle = installed_metrics.read("core", arch, body.decode(errors="replace"), elapsed)
            record, key = pressure.parse(setting, transcript, idle, (folder / "checkpoint").read_bytes(),
                                         pages=pages)
            with (folder / "update-checkpoint").open("xb") as fh:
                fh.write(key)
            if kvm:
                print(arch, setting, "sample verified active KVM via QMP", flush=True)
            return record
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


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_disk(disk):
    subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk], check=True)


def compare(arch, timeout, *, kvm=False, pages=False):
    """Use an independent copy of the first owner installation for each measurement."""
    order = pressure.plan(arch, pages=pages)
    if kvm:
        live_kvm.preflight(arch)
    pressure.require("," not in str(ROOT), "Use a build path without commas for QEMU")
    media = install_usb.media(ROOT, arch, "core")
    out = ROOT / "out"
    prefix = "core-page-sizes" if pages else "core-workload"
    if kvm:
        prefix += "-kvm"
    target = out / f"{prefix}-{arch}.csv"
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)

    def verify():
        pressure.require(install_usb.media(ROOT, arch, "core") == media, "The Core ISO changed")
        pressure.require({p: digest(p) for p in files} == files, "The original guest changed")

    with tempfile.TemporaryDirectory(dir=out, prefix="pressure-") as working:
        base = Path(working)
        disk = base / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "4G"], check=True)
        password = secrets.token_hex(16).encode()
        VM["run"](arch, "core", base, "install", timeout, password=password, network="offline", kvm=kvm)
        check_disk(disk)
        files = {p: digest(p) for p in (disk, base / "vars.fd", base / "checkpoint")}
        for p in files:
            p.chmod(0o400)
        rows = []
        for index, mode in order:
            print(f"{arch} page sizes, {mode}" if pages else f"{arch} pair {index}, {mode}", flush=True)
            verify()
            with tempfile.TemporaryDirectory(dir=base) as location:
                folder = Path(location)
                overlay = folder / "test.qcow2"
                subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", disk, overlay],
                               check=True)
                for name in ("vars.fd", "checkpoint"):
                    shutil.copyfile(base / name, folder / name)
                row = sample(folder, arch, password, mode, timeout, kvm=kvm, pages=pages)
                verify()
                for phase in ("recover", "restored"):
                    VM["run"](arch, "core", folder, phase, timeout, password=password, network="offline",
                              apt=not kvm, kvm=kvm, pressure_restore=kvm)
                check_disk(overlay)
                verify()
                rows.append(dict(row, recovery=True, iso=media["core"], arch=arch, index=index))
        check_disk(disk)
        result = base / "measurements.csv"
        report = pressure.table(arch, media["core"], rows, pages=pages)
        result.write_text(report, encoding="ascii")
        os.link(result, target)
    print("Saved", target)
    if kvm:
        # Only validated rows are public. Do not retain disks, logs or transient owner credentials.
        for line in report.splitlines():
            print("KVM_PAGES_CSV" if pages else "KVM_CSV", line, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("--kvm", action="store_true", help="Require KVM in every guest process")
    parser.add_argument("--page-sizes", action="store_true",
                        help="Compare the default, 64/512 KiB and disabled settings once each")
    parser.add_argument("--timeout", type=int, default=3600, help="Seconds per guest stage (900–7200)")
    args = parser.parse_args()
    if os.getuid() == 0 or os.getuid() != os.geteuid() or not 900 <= args.timeout <= 7200:
        parser.error("Use an unprivileged build account and a timeout from 900 to 7200 seconds")
    os.umask(0o077)
    compare(args.arch, args.timeout, kvm=args.kvm, pages=args.page_sizes)
