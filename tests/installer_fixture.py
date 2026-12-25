"""Exercise the real scanner and installer binding against disposable files.

Only cmp and the native policy run as subprocesses. No devices are opened and
no system tools can write to a block device in these tests.
"""
from dataclasses import replace
from pathlib import Path
import os
import stat
import struct
import subprocess
import sys
from tempfile import TemporaryFile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "recovery"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps"))
from checkpoints import Refused
import binding
import install
from layout import layout
import target


class Formatted(Exception):
    """Stop the simulated installation before any mounts."""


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
                       "occupied" if scenario == 7 else "candidate", "qemu", 41)
    final = replace(disk, identity="abcdef12") if scenario == 4 else disk
    answer = "INSTALL vda 01234567" if scenario == 6 else disk.confirmation
    length = 65536
    with TemporaryFile() as stream:
        stream.truncate(length - (scenario == 3))
        if scenario in (1, 2):
            stream.seek(length - 1 if scenario == 1 else 0)
            stream.write(b"x")
        stream.seek(0)
        seen, writes, saved = [], [], []
        fd = holder = None
        sequence = disk.sequence
        loop_sequence = 42

        def open_device(path, flags):
            nonlocal fd, holder
            if str(path) == "/dev/loop-control":
                return os.dup(stream.fileno())
            if str(path) == "/dev/loop3":
                holder = os.dup(stream.fileno())
                return holder
            if path != disk.path or flags != os.O_RDWR | os.O_NOFOLLOW | os.O_EXCL | os.O_CLOEXEC:
                raise AssertionError("Unexpected device access")
            if scenario in (6, 7) or fd is not None:
                raise AssertionError("Ineligible or repeated disk open")
            if scenario == 14:
                raise BlockingIOError
            fd = os.dup(stream.fileno())
            return fd

        def ioctl(handle, request, data=None):
            os.fstat(handle)
            if request == binding.LOOP_CTL_GET_FREE:
                return 3
            if request == binding.LOOP_CONFIGURE:
                assert handle == holder and len(data) == 304
                assert struct.unpack_from("=II", data) == (fd, 512)
                assert struct.unpack_from("=I", data, 60) == (12,)
                os.fstat(fd)
                if scenario == 17:
                    raise BlockingIOError
                return 0
            if request == binding.BLKGETSIZE64:
                return struct.pack("=Q", size + (512 if scenario == 16 else 0))
            assert request == binding.BLKGETDISKSEQ
            return struct.pack("=Q", 42 if handle == holder else disk.sequence + (scenario == 15))

        class Node(type(Path())):
            def read_text(self):
                return {"/sys/block/vda/diskseq": str(sequence),
                        "/sys/block/vda/dev": disk.major_minor,
                        "/sys/block/loop3/diskseq": str(loop_sequence)}[str(self)]

            def stat(self):
                return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(7, 3))

        def observe(command, *args):
            if command != target.POLICY:
                raise AssertionError(command)
            seen.append(args[3])
            return subprocess.check_output([*prefix, tool, *args], text=True, timeout=30).strip()

        def scan(cmd, **kwargs):
            assert cmd == ["/usr/bin/cmp", "-s", "-n", str(size), "-", "/dev/zero"]
            assert kwargs["stdin"] == fd
            return subprocess.run([*cmd[:3], str(length), *cmd[4:]], **kwargs)

        def after_scan(message):
            nonlocal sequence
            if scenario == 18:
                sequence += 1

        def stage(cmd, *args, **kwargs):
            nonlocal sequence, loop_sequence
            os.fstat(fd)
            os.fstat(holder)
            if cmd == "udevadm":
                if len(writes) == 3:
                    raise Formatted
                return
            if cmd == "lsblk":
                assert str(args[-1]) in ("/dev/loop3p1", "/dev/loop3p2")
                return "loop3"
            if cmd == "blockdev":
                assert str(args[-1]) == "/dev/loop3"
                return
            assert sequence == disk.sequence and loop_sequence == 42
            expected = {"sfdisk": "/dev/loop3", "mkfs.fat": "/dev/loop3p1", "mkfs.btrfs": "/dev/loop3p2"}
            assert str(args[-1]) == expected[cmd]
            writes.append(cmd)
            if (scenario == 19 and cmd == "sfdisk") or (scenario == 20 and cmd == "mkfs.fat"):
                sequence += 1
            if scenario == 21:
                loop_sequence += 1

        def info(handle):
            os.fstat(handle)
            if handle == holder:
                return Node().stat()
            return SimpleNamespace(st_mode=stat.S_IFREG if scenario == 13 else stat.S_IFBLK,
                                   st_rdev=os.makedev(254, 1 if scenario == 5 else 0))

        fake_os = SimpleNamespace(open=open_device, fstat=info, close=os.close, fsync=saved.append,
                                  major=os.major, minor=os.minor, O_RDONLY=os.O_RDONLY, O_RDWR=os.O_RDWR,
                                  O_EXCL=os.O_EXCL)
        with patch.object(binding, "os", fake_os), patch.object(binding, "Path", Node), \
                patch.object(binding, "fcntl", SimpleNamespace(ioctl=ioctl)), \
                patch.object(target, "run", observe), patch.object(target, "detect", return_value=final), \
                patch.object(target, "subprocess", SimpleNamespace(run=scan)), \
                patch.object(install, "run", stage), \
                patch.object(install, "subprocess", SimpleNamespace(run=lambda cmd, **kw: stage(*cmd, **kw), DEVNULL=-3)):
            try:
                with target.verified_disk(disk, answer) as view:
                    if scenario >= 18:
                        try:
                            install.initialize(view, "6.1", arch, after_scan, None, None)
                        except Formatted:
                            assert writes == ["sfdisk", "mkfs.fat", "mkfs.btrfs"]
            except (Refused, BlockingIOError):
                assert len(writes) == {19: 1, 20: 2, 21: 1}.get(scenario, 0)
                return 1
            if seen != ["candidate", "zeroed"] or saved != [holder, fd]:
                raise AssertionError("Both policy checks and flushes must complete")
            return 0


def display(width, height):
    """Use the same geometry as the installer. GTK rendering is tested separately."""
    try:
        window = layout(width, height)
    except ValueError:
        return 0
    assert 0 < window.width <= min(780, max(1, width - 40))
    assert 0 < window.height <= min(620, max(1, height - 64))
    if window.side:
        assert window.width - 2 * window.margin - window.side >= 500
    return {0: 1, 152: 2, 218: 3}[window.side]
