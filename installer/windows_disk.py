"""Read and cross-check both GPT copies before trusting the Windows reservation."""
from dataclasses import dataclass, replace
import hashlib
import os
import struct
from uuid import UUID
import zlib

from checkpoints import require

SECTOR = 512
MIB = 1 << 20
GIB = 1 << 30
EFI = UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b")
MSR = UUID("e3c9e316-0b5c-4db8-817d-f92df00215ae")
DATA = UUID("ebd0a0a2-b9e5-4433-87c0-68b6b72699c7")
RECOVERY = UUID("de94bba4-06d1-4d40-a16a-bfd50179d6ac")
BOOT = UUID("d8225ec9-1512-4826-9104-05a9376faf34")
ROOT = UUID("622e59a7-8331-4eea-97a4-c3cdb76e9bf5")
HEADER = struct.Struct("<8sIIIIQQQQ16sQIII")
ENTRY = struct.Struct("<16s16sQQQ72s")
EMPTY = bytes(16)


@dataclass(frozen=True)
class Part:
    number: int
    kind: UUID
    guid: UUID
    start: int
    size: int

    @property
    def end(self):
        return self.start + self.size

    @property
    def record(self):
        return f"{self.kind}:{self.guid}:{self.start}:{self.size}"


@dataclass(frozen=True)
class Layout:
    disk: UUID
    size: int
    parts: tuple[Part, ...]
    arch: str
    fingerprint: bytes

    def one(self, kind):
        return next(p for p in self.parts if p.kind == kind)

    @property
    def capacity(self):
        return self.one(BOOT).size + self.one(ROOT).size

    @property
    def code(self):
        fields = ("blasto-dual-v1", self.arch, str(self.disk), str(self.size),
                  *(p.record for p in self.parts))
        digest = hashlib.sha256("|".join(fields).encode("ascii")).hexdigest().upper()
        return "-".join(digest[i:i + 4] for i in range(0, 16, 4))


def read(fd, start, length):
    data = os.pread(fd, length, start)
    require(len(data) == length, "Incomplete partition information.")
    return data


def header(raw, current, backup, entries, last):
    (magic, version, length, crc, reserved, location, other, low, high, disk,
     table, count, width, array_crc) = HEADER.unpack_from(raw)
    require((magic, version, length, reserved, location, other, table, count, width) ==
            (b"EFI PART", 0x10000, HEADER.size, 0, current, backup, entries, 128, ENTRY.size)
            and 34 <= low < high <= last - 33 and disk != EMPTY,
            "Use a standard Windows GPT with matching primary and backup headers.")
    require(zlib.crc32(raw[:16] + bytes(4) + raw[20:length]) == crc, "Damaged GPT header.")
    return low, high, UUID(bytes_le=disk), array_crc


def partitions(raw, low, high, disk):
    found = []
    ids = {disk, UUID(int=0)}
    for number, row in enumerate(ENTRY.iter_unpack(raw), 1):
        kind, uid, first, last, flags, name = row
        if kind == EMPTY:
            require(uid == EMPTY and not (first or last or flags or any(name)),
                    "Ambiguous unused GPT entry.")
            continue
        role, guid = UUID(bytes_le=kind), UUID(bytes_le=uid)
        require(low <= first <= last <= high and guid not in ids, "Invalid partition extent or identity.")
        ids.add(guid)
        if role in (BOOT, ROOT):
            require(flags in (0, 1 << 63), "Unexpected attributes on the Blasto reservation.")
        found.append(Part(number, role, guid, first * SECTOR, (last - first + 1) * SECTOR))
    found.sort(key=lambda p: p.start)
    require(all(a.end <= b.start for a, b in zip(found, found[1:])), "Overlapping GPT entries.")
    kinds = [p.kind for p in found]
    require(all(kinds.count(k) == 1 for k in (EFI, MSR, DATA, BOOT, ROOT))
            and kinds.count(RECOVERY) <= 2 and len(kinds) == 5 + kinds.count(RECOVERY),
            "Expected one Windows installation and exactly one reserved Blasto pair.")
    return tuple(found)


def inspect(fd, size, arch):
    require(arch in ("amd64", "arm64") and size >= 32 * GIB and size % SECTOR == 0,
            "Unsupported Windows disk size or architecture.")
    last = size // SECTOR - 1
    mbr = read(fd, 0, SECTOR)
    # Windows can set SizeInLBA to all ones even on a small GPT disk.
    # It is only a protective marker. Derive extents from both GPTs below.
    start, span = struct.unpack_from("<II", mbr, 454)
    require(mbr[510:] == b"\x55\xaa" and mbr[446] == 0 and mbr[450] == 0xee
            and start == 1 and span in (last, 0xffffffff)
            and mbr[462:510] == bytes(48), "Hybrid and legacy partition tables are unsupported.")
    primary = read(fd, SECTOR, SECTOR)
    backup = read(fd, last * SECTOR, SECTOR)
    first = header(primary, 1, last, 2, last)
    require(header(backup, last, 1, last - 32, last) == first, "The two GPT headers disagree.")
    low, high, disk, crc = first
    table = read(fd, 2 * SECTOR, 128 * ENTRY.size)
    other = read(fd, (last - 32) * SECTOR, len(table))
    require(table == other and zlib.crc32(table) == crc, "The partition arrays differ or are corrupt.")
    layout = Layout(disk, size, partitions(table, low, high, disk), arch,
                    hashlib.sha256(mbr + primary + table + other + backup).digest())
    efi, msr, data, boot, root = (layout.one(k) for k in (EFI, MSR, DATA, BOOT, ROOT))
    require(efi.size >= 64 * MIB and max(efi.end, msr.end) <= data.start and data.end <= boot.start
            and boot.start % MIB == 0 and boot.size == 128 * MIB and boot.end == root.start
            and layout.capacity in (16 * GIB, 32 * GIB, 64 * GIB, 128 * GIB),
            "Unexpected Windows or Blasto partition geometry.")
    # A consistent GPT does not prove that Windows shrank the filesystem.
    # Locate both records using only the previously checked partition bounds.
    require(data.size >= 2 * SECTOR, "No room for both Windows boot records.")
    ntfs = read(fd, data.start, SECTOR)
    require(ntfs[3:11] == b"NTFS    " and ntfs[510:] == b"\x55\xaa" and ntfs[11:13] == b"\x00\x02",
            "No unencrypted 512-byte NTFS Windows partition. Stop here.")
    # The supported NTFS layout reserves the last logical sector for the
    # backup. Never use a length taken from NTFS to address the device.
    sectors, = struct.unpack_from("<Q", ntfs, 40)
    require(sectors == data.size // SECTOR - 1,
            "The NTFS length disagrees with the Windows partition. Stop and check Windows.")
    require(read(fd, data.end - SECTOR, SECTOR) == ntfs,
            "The Windows backup boot sector is missing or different. Stop and check Windows.")
    # A matching pair can also change between preview and commit. Bind the
    # verified bytes to Linux confirmation without changing the Windows code.
    return replace(layout, fingerprint=hashlib.sha256(layout.fingerprint + ntfs).digest())
