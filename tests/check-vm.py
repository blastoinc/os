#!/usr/bin/env python3
"""Regression tests for guest inventory, disk locking and the QEMU console."""
import os
from pathlib import Path
import pty
import select
import shutil
import signal
import subprocess
import tempfile
import time


def inventory(work):
    status = work / "status"
    status.write_text("\n".join(
        f"Package: {name}\nVersion: 1\nArchitecture: amd64\nStatus: {state}\n"
        for name, state in [("blasto-hw", "install ok installed"),
                            ("kernel", "hold ok installed"), ("other", "deinstall ok config-files")]))
    lines = subprocess.check_output(["python3", "vm/inventory.py", status], text=True).splitlines()
    assert lines == ["blasto-hw\t1\tamd64", "kernel\t1\tamd64"], lines
    print("Inventory preserves held packages")


def concurrency(work, env):
    # Block before the seed and disk have been created, then start a second provision.
    checksum = work / "sha512sum"
    checksum.write_text("#!/bin/sh\necho ready\nread -r done\nexit 1\n")
    checksum.chmod(0o755)
    args = ["scripts/vm", "amd64", "provision"]
    with subprocess.Popen(args, cwd=work, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as first:
        try:
            assert select.select([first.stdout], [], [], 5)[0]
            assert first.stdout.readline() == b"ready\n"
            second = subprocess.run(args, cwd=work, env=env, capture_output=True,
                                    input=b"", timeout=5)
            assert second.returncode and b"VM already in use" in second.stderr, second
            assert not (work / "out/amd64/core.qcow2").exists()
        finally:
            first.communicate(input=b"stop\n", timeout=5)
    print("Concurrent provisioning blocked before disk creation")


def console(work, env):
    # Run real QEMU with the launcher's console options, no guest disk and no CPU activity.
    emulator = shutil.which("qemu-system-x86_64")
    if not emulator:
        raise RuntimeError("Install qemu-system-x86")
    wrapper = work / "qemu-system-x86_64"
    env["TEST_QEMU"] = emulator
    wrapper.write_text("""#!/bin/bash
set -eu
opts=()
while (( $# )); do
    case $1 in
        -serial|-chardev|-mon) opts+=("$1" "$2"); shift 2 ;;
        *) shift ;;
    esac
done
exec "$TEST_QEMU" -machine none -S -nodefaults -display none "${opts[@]}"
""")
    wrapper.chmod(0o755)
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(work)
        os.execve("scripts/vm", ["scripts/vm", "amd64", "offline"], env)

    def expect(token):
        end = time.monotonic() + 10
        data = b""
        while time.monotonic() < end and token not in data:
            if select.select([fd], [], [], 0.2)[0]:
                data += os.read(fd, 4096)
        assert token in data, data[-500:]

    try:
        # QEMU disables terminal signal handling after initialization.
        import termios
        end = time.monotonic() + 10
        while termios.tcgetattr(fd)[3] & termios.ICANON and time.monotonic() < end:
            time.sleep(0.05)
        os.write(fd, b"\x03\x01c")
        expect(b"(qemu)")
        os.write(fd, b"info status\r")
        expect(b"VM status")
        busy = subprocess.run(["scripts/vm", "amd64", "offline"], cwd=work, env=env,
                              input=b"", capture_output=True, timeout=5)
        assert busy.returncode and b"VM already in use" in busy.stderr
    finally:
        os.kill(pid, signal.SIGTERM)
        os.waitpid(pid, 0)
        os.close(fd)
    print("Ctrl+C preserves QEMU and the lifetime disk lock")


def reject_mixed_outage_runs():
    import contextlib
    import io
    import runpy
    from unittest.mock import patch
    import sys
    main = runpy.run_path("tests/install-vm.py")["main"]
    desktop = ["--profile", "desktop"]
    cases = [[], [*desktop, "--fixture-apps"], [*desktop, "--test-trial-link", "vibe"],
             [*desktop, "--boot-only"], [*desktop, "--network-test", "internet"],
             [*desktop, "--install-docker"], [*desktop, "--kernel-recover"]]
    for arch in ("amd64", "arm64"):
        for options in cases:
            argv = ["install-vm.py", arch, "--fixture-outage", *options]
            with patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err, \
                    patch.object(Path, "mkdir", side_effect=AssertionError("Created test output")), \
                    patch.object(subprocess, "Popen", side_effect=AssertionError("Started a guest")):
                try:
                    main()
                except SystemExit as exc:
                    assert exc.code == 2 and "error:" in err.getvalue()
                else:
                    raise AssertionError("Allowed incompatible outage exercise")
    print("Isolated outage test requires a new Desktop VM without external networking")


reject_mixed_outage_runs()
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "scripts").mkdir()
    (root / "out/cache").mkdir(parents=True)
    shutil.copy("scripts/vm", root / "scripts/vm")
    environment = dict(os.environ, BLASTO_PROFILE="core", PATH=directory + os.pathsep + os.environ["PATH"])
    environment.pop("BLASTO_QMP_FD", None)
    inventory(root)
    concurrency(root, environment)
    console(root, environment)
