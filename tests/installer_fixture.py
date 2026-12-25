"""Inspect real byte patterns with cmp and a substitute for kernel device metadata.

The test never opens a host disk. Only a temporary, unlinked, regular file is
used as the input to the scanner.
"""
from dataclasses import replace
from pathlib import Path
import os
import stat
import subprocess
import sys
from tempfile import TemporaryFile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "recovery"))
from checkpoints import Refused
import target


def guard(arch, scenario):
    models = {
        8: ("qemu", "vda", "", "", "BLASTO-TARGET"),
        9: ("kvm", "vda", "", "", ""),
        10: ("none", "sda", "Virtual HDD", "", ""),
        11: ("microsoft", "sda", "Virtual Disk", "unknown", ""),
        12: ("unknown", "nvme0n1", "VBOX HARDDISK", "", ""),
    }
    if scenario in models:
        return int(not target.supported(*models[scenario]))
    tool = Path(__file__).resolve().parents[1] / "out" / f"install-action-{arch}"
    prefix = [] if arch == "amd64" else ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")]
    size = 4 * 1024**3
    disk = target.Disk("vda", "aabbccdd", size, "VirtIO", "core", "254:0",
                       "occupied" if scenario == 7 else "candidate", "qemu")
    final = replace(disk, identity="abcdef12") if scenario == 4 else disk
    answer = "INSTALL vda 01234567" if scenario == 6 else disk.confirmation
    # Use a small, bounded test stream with an equivalent full-length check.
    length = 65536
    with TemporaryFile() as stream:
        stream.truncate(length - (scenario == 3))
        if scenario in (1, 2):
            stream.seek(length - 1 if scenario == 1 else 0)
            stream.write(b"x")
        stream.seek(0)
        seen = []

        def open_device(path, flags):
            if path != Path("/dev/vda") or flags != os.O_RDONLY | os.O_NOFOLLOW | os.O_EXCL | os.O_CLOEXEC:
                raise AssertionError("Unexpected device access")
            if scenario in (6, 7):
                raise AssertionError("Read attempted on an ineligible disk")
            if scenario == 14:
                raise BlockingIOError
            return os.dup(stream.fileno())

        def observe(command, *args):
            if command != target.POLICY:
                raise AssertionError(command)
            seen.append(args[3])
            return subprocess.check_output([*prefix, tool, *args], text=True, timeout=30).strip()

        real_run = target.subprocess.run

        def scan(cmd, **kwargs):
            if cmd[0] == "/usr/bin/cmp":
                if cmd != ["/usr/bin/cmp", "-s", "-n", str(size), "-", "/dev/zero"]:
                    raise AssertionError(cmd)
                cmd = list(cmd)
                cmd[3] = str(length)
            return real_run(cmd, **kwargs)

        info = SimpleNamespace(st_mode=stat.S_IFREG if scenario == 13 else stat.S_IFBLK,
                               st_rdev=os.makedev(254, 1 if scenario == 5 else 0))
        fake_os = SimpleNamespace(open=open_device, fstat=lambda fd: info, close=os.close,
                                  major=os.major, minor=os.minor, O_RDONLY=os.O_RDONLY,
                                  O_NOFOLLOW=os.O_NOFOLLOW, O_EXCL=os.O_EXCL, O_CLOEXEC=os.O_CLOEXEC)
        with patch.object(target, "os", fake_os), patch.object(target, "run", observe), \
                patch.object(target, "detect", return_value=final), \
                patch.object(target, "subprocess", SimpleNamespace(run=scan)):
            try:
                target.check_blank(disk, answer)
            except (Refused, BlockingIOError):
                return 1
            if seen != ["candidate", "zeroed"]:
                raise AssertionError("Did not run both native checks")
            return 0
