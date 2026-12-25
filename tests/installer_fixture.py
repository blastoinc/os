"""Exercise the real scanner and installer binding against disposable files.

Only the native policy runs in a subprocess. No devices are opened and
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

        scan_region = target.scan_region
        reports = []

        def scan(handle, start, amount, report):
            assert (handle, start, amount) == (fd, 0, size)
            return scan_region(handle, start, length, report)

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
                patch.object(target, "scan_region", scan), \
                patch.object(install, "run", stage), \
                patch.object(install, "subprocess", SimpleNamespace(run=lambda cmd, **kw: stage(*cmd, **kw), DEVNULL=-3)):
            try:
                with target.verified_disk(disk, answer, reports.append) as view:
                    assert reports == [{"region": "disk", "percent": 100}]
                    if scenario >= 18:
                        try:
                            install.initialize(view, "6.1", arch, after_scan, None, None)
                        except Formatted:
                            assert writes == ["sfdisk", "mkfs.fat", "mkfs.btrfs"]
            except (Refused, BlockingIOError):
                if scenario in (1, 2, 3):
                    assert not reports and seen == ["candidate", "unknown" if scenario == 3 else "occupied"]
                assert len(writes) == {19: 1, 20: 2, 21: 1}.get(scenario, 0)
                return 1
            if seen != ["candidate", "zeroed"] or saved != [holder, fd]:
                raise AssertionError("Both policy checks and flushes must complete")
            return 0


def status(case):
    from client import print_progress, progress_details

    values = [
        ({"region": "disk", "percent": 35}, "Checking the virtual disk · 35%", 35),
        ({"region": "boot", "percent": 100}, "Checking the Blasto boot partition · 100%", 100),
        ({"region": "system", "percent": 0}, "Checking the Blasto system partition · 0%", 0),
        ("Copying the system", "Copying the system", None),
    ]
    invalid = [
        {"region": "efi", "percent": 10},
        *({"region": "disk", "percent": n} for n in (101, -1, True, 10.5)),
        {"percent": 5}, {"region": "disk", "percent": 10, "total": 100}, None,
        {"region": [], "percent": 100},
    ]
    value, label, percent = values[case] if case < len(values) else (invalid[case - len(values)], None, None)
    with patch("builtins.print") as output:
        try:
            print_progress(value)
        except ValueError:
            output.assert_not_called()
            return 0
        output.assert_called_once_with(label, flush=True)
    assert progress_details(value) == (label, percent)
    return 3


def scan(case):
    """Exercise the same positioned reads on synthetic whole files and partition ranges."""
    if case >= 29:
        return status(case - 29)
    size = 1024**2
    start = 512 if case in (7, 8, 9, 25, 26) else (5 * 1024**3 if case == 27 else 0)
    length = {0: 512, 1: size, 21: 25 * size, 23: 4 * size}.get(case, 2 * size + 512)
    invalid = {14: (0, 0), 15: (0, -512), 16: (-512, 512), 17: (1, 512),
               18: (0, 513), 19: (2**63 - 512, 512), 20: (0, 512.0)}
    with TemporaryFile() as data:
        fd = data.fileno()
        end = start + length
        data.truncate(end - 1 if case == 10 else end + 512)
        marks = {3: 0, 4: end - 1, 5: size - 1, 6: size, 7: start - 1, 8: end, 9: 0,
                 23: size + 1, 25: start, 26: end - 1, 27: start - 1, 28: end}
        if case in marks:
            assert os.pwrite(fd, b"x", marks[case]) == 1
        cursor = data.seek(end if case == 28 else 0)
        requests, percentages = [], []
        verified = 0
        read = os.pread

        def probe(handle, count, pos):
            nonlocal verified
            assert case not in invalid and handle == fd
            assert pos == start + verified and 0 < count <= min(size, end - pos)
            requests.append((pos, count))
            if case == 12 or (case == 13 and len(requests) == 2):
                raise OSError("simulated I/O failure")
            block = read(handle, count - (case == 11), pos)
            if len(block) == count and block == bytes(count):
                verified += count
            return block

        def report(value):
            if case == 24:
                raise BrokenPipeError("closed progress channel")
            assert 0 < value <= 100 and value * length <= verified * 100
            assert not percentages or percentages[-1] < value
            percentages.append(value)

        with patch.object(target, "os", SimpleNamespace(pread=probe)):
            try:
                outcome = target.scan_region(fd, *invalid.get(case, (start, length)), None if case == 22 else report)
            except BrokenPipeError:
                assert case == 24 and verified < length
                return 0
        assert case != 24 and data.tell() == cursor
        assert len(percentages) <= 20
        if case == 21:
            assert percentages == list(range(5, 101, 5))
        if case == 23:
            assert len(requests) == 2
        if outcome == "zeroed":
            assert verified == length and (case == 22 or percentages[-1] == 100)
        else:
            assert 100 not in percentages
        return {"unknown": 0, "zeroed": 1, "occupied": 2}[outcome]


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
