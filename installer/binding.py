"""Bind filesystem tools to one already-open block device on Linux.

Reopening /dev/vda (even through /proc/self/fd) can follow a reused device
number after hot removal. LOOP_CONFIGURE takes the backing file descriptor
itself. Keep both handles open through unmount, including on error paths.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import os
from pathlib import Path
import stat
import struct

from checkpoints import require

# Linux uapi linux/fs.h and linux/loop.h on amd64 and arm64.
BLKGETDISKSEQ = 0x80081280
BLKGETSIZE64 = 0x80081272
LOOP_CTL_GET_FREE = 0x4C82
LOOP_CONFIGURE = 0x4C0A
LOOP_GET_STATUS64 = 0x4C05
LO_FLAGS_READ_ONLY = 1
LO_FLAGS_AUTOCLEAR = 4
LO_FLAGS_PARTSCAN = 8
# loop_config: fd, block_size, loop_info64 (through lo_flags, then
# file_name, crypt_name, encrypt_key, init), reserved[8].
CONFIG = struct.Struct("=II5Q4I64x64x32x16x64x")
OPEN = os.O_CLOEXEC | os.O_NOFOLLOW


def number(fd, request):
    return struct.unpack("=Q", fcntl.ioctl(fd, request, bytes(8)))[0]


def check_source(disk, fd):
    info = os.fstat(fd)
    dev = f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
    require(stat.S_ISBLK(info.st_mode) and dev == disk.major_minor and
            number(fd, BLKGETDISKSEQ) == disk.sequence and
            number(fd, BLKGETSIZE64) == disk.size, "The open disk changed.")
    sys = Path("/sys/block") / disk.name
    require(int((sys / "diskseq").read_text()) == disk.sequence and
            (sys / "dev").read_text().strip() == disk.major_minor,
            "The virtual disk was removed or replaced.")


@contextmanager
def exclusive(disk, write):
    fd = os.open(disk.path, OPEN | os.O_EXCL | (os.O_RDWR if write else os.O_RDONLY))
    try:
        check_source(disk, fd)
        yield fd
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Mapping:
    disk: object
    source: int
    holder: int
    path: Path
    sequence: int
    region: tuple | None = None
    writable: bool = False

    def check(self):
        check_source(self.disk, self.source)
        sys = Path("/sys/block") / self.path.name
        size = self.disk.size
        if self.region is not None:
            offset, size = self.region
            status = fcntl.ioctl(self.holder, LOOP_GET_STATUS64, bytes(232))
            flags, = struct.unpack_from("=I", status, 52)
            require(struct.unpack_from("=QQ", status, 24) == (offset, size) and
                    not (flags & LO_FLAGS_PARTSCAN) and
                    bool(flags & LO_FLAGS_READ_ONLY) != self.writable,
                    "The temporary partition mapping changed.")
        require(number(self.holder, BLKGETSIZE64) == size and
                number(self.holder, BLKGETDISKSEQ) == self.sequence and
                int((sys / "diskseq").read_text()) == self.sequence and
                self.path.stat().st_rdev == os.fstat(self.holder).st_rdev,
                "The temporary disk mapping changed.")

    def part(self, index):
        require(self.region is None, "A bounded partition cannot have child disks.")
        return Path(f"{self.path}p{index}")


@contextmanager
def mapped(disk, source, write, *, region=None):
    check_source(disk, source)
    offset, limit = 0, 0
    if region is not None:
        offset, limit = region
        require(type(offset) is int and type(limit) is int and offset > 0 and limit > 0
                and offset % 512 == limit % 512 == 0 and offset + limit <= disk.size,
                "Invalid partition boundaries.")
    control = os.open("/dev/loop-control", OPEN | os.O_RDWR)
    try:
        index = fcntl.ioctl(control, LOOP_CTL_GET_FREE)
    finally:
        os.close(control)
    path = Path(f"/dev/loop{index}")
    holder = os.open(path, OPEN | os.O_RDWR)
    try:
        flags = LO_FLAGS_AUTOCLEAR | (LO_FLAGS_PARTSCAN if region is None else 0)
        if not write:
            flags |= LO_FLAGS_READ_ONLY
        config = CONFIG.pack(source, 512, 0, 0, 0, offset, limit, 0, 0, 0, flags)
        # Atomic setup fails if another consumer claimed the loop device.
        fcntl.ioctl(holder, LOOP_CONFIGURE, config)
        view = Mapping(disk, source, holder, path, number(holder, BLKGETDISKSEQ), region, write)
        view.check()
        yield view
        view.check()
        if write:
            os.fsync(holder)
            os.fsync(source)
            view.check()
    finally:
        os.close(holder)
