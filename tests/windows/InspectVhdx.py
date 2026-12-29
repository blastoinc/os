"""Check the actual Windows reservation after the disposable test VHDX is detached.

A minimal read-only adapter for this test's sparse VHDX. No drives, parent
images, logging replay or writes. Check GPT and NTFS with the live installer's
parser and inspect the backing blocks of both new partitions. See MS-VHDX sections 2.2, 2.5 and 2.6.
"""
from pathlib import Path
import os
import struct
import sys
from types import ModuleType
from unittest.mock import patch
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / name) for name in ("installer", "recovery")]
# checkpoints.require is platform independent. Its Linux lock routines are
# never invoked during a read-only Windows layout check.
if os.name == "nt":
    sys.modules["fcntl"] = ModuleType("fcntl")
import windows_disk as gpt

MIB, GIB = 1 << 20, 1 << 30


def need(ok, detail):
    if not ok:
        raise ValueError(detail)


class Detached:
    def __init__(self, file):
        self.file = file
        self.file_size = file.seek(0, os.SEEK_END)
        need(self.read(0, 8) == b"vhdxfile", "Not a VHDX test file")
        region = self.read(192 * 1024, 65536)
        need(region[:4] == b"regi", "Missing VHDX region table")
        entries = self.entries(region, 8, 16, "I", "<16sQII")
        self.bat, self.bat_size = entries["2dc27766-f623-4200-9d64-115e9bfd4a08"]
        base, length = entries["8b7ca206-4790-4b9a-b8fe-575f050f886e"]
        table = self.read(base, 65536)
        need(table[:8] == b"metadata", "Missing metadata")
        props = self.entries(table, 10, 32, "H", "<16sIIII")

        def prop(key, fmt):
            pos, count = props[key]
            need(pos + count <= length and count == struct.calcsize(fmt), "Bad property")
            return struct.unpack(fmt, self.read(base + pos, count))

        self.block, flags = prop("caa16737-fa36-4d43-b3b6-33f0aa44e76b", "<II")
        self.size, = prop("2fa54224-cd1b-4876-b211-5dbed83bf4b8", "<Q")
        sector, = prop("8141bf1d-a96f-4709-ba47-f233a8faab5f", "<I")
        need(flags == 0 and MIB <= self.block <= 256 * MIB and self.block.bit_count() == 1
             and sector == 512, "Expected a dynamic standalone 512-byte VHDX")
        self.ratio = (1 << 23) * sector // self.block

    def read(self, pos, count):
        self.file.seek(pos)
        data = self.file.read(count)
        need(len(data) == count, "Truncated VHDX")
        return data

    @staticmethod
    def entries(table, offset, pos, kind, fmt):
        count, = struct.unpack_from("<" + kind, table, offset)
        stride = struct.calcsize(fmt)
        need(pos + count * stride <= len(table), "Bad entry count")
        result = {}
        for item in struct.iter_unpack(fmt, table[pos:pos + count * stride]):
            key = str(UUID(bytes_le=item[0]))
            need(key not in result, "Duplicate field")
            result[key] = item[1:3]
        return result

    def mapping(self, start):
        """Interpret only standalone dynamic images from this test and QEMU."""
        need(0 <= start < self.size, "Block outside the test image")
        number, offset = divmod(start, self.block)
        # Each BAT chunk also contains a sector bitmap slot, even though
        # standalone images never use a bitmap to resolve partial payloads.
        entry = (number + number // self.ratio) * 8
        need(entry + 8 <= self.bat_size, "Missing block table entry")
        value, = struct.unpack("<Q", self.read(self.bat + entry, 8))
        state = value & (MIB - 1)
        if value in (0, 2):  # NOT_PRESENT and ZERO, tracked separately
            return state, None
        base = value & -MIB
        need(state == 6 and base >= MIB and base + self.block <= self.file_size,
             "Expected a complete test payload block")
        return state, base + offset

    def pread(self, fd, count, start):
        need(fd is self and start >= 0 and 0 < count <= 16384 and start + count <= self.size,
             "Unexpected metadata range")
        state, pos = self.mapping(start)
        need(state == 6 and start % self.block + count <= self.block, "Missing test metadata block")
        return self.read(pos, count)

    def reservation(self, start, size):
        """Do not silently treat a missing or undefined payload as verified zero data."""
        need(start >= 0 and size > 0 and start + size <= self.size and start % 512 == size % 512 == 0,
             "Invalid reservation range")
        totals = {0: 0, 2: 0, 6: 0}
        end = start + size
        blank = bytes(MIB)
        while start < end:
            state, pos = self.mapping(start)
            length = min(end - start, self.block - start % self.block)
            totals[state] += length
            if state == 6:
                for step in range(0, length, MIB):
                    count = min(length - step, MIB)
                    need(self.read(pos + step, count) == blank[:count], "Nonzero data in a new reservation")
            start += length
        need(sum(totals.values()) == size, "Incomplete reservation scan")
        return totals

    def describe(self):
        # This is a synthetic disk. Print geometry to distinguish a fixture
        # adapter problem from a cross-platform layout mismatch. Do not log
        # identifiers, installation codes, file contents or partition names.
        mbr = self.pread(self, 512, 0)
        slots = [struct.unpack_from("<B3xB3xII", mbr, 446 + 16 * i) for i in range(4)]
        print("Protective MBR", mbr[510:].hex(), "boot/type/start/length", slots,
              "other entries zero", not any(mbr[462:510]), flush=True)
        for pos in [512, self.size - 512]:
            fields = gpt.HEADER.unpack_from(self.pread(self, 512, pos))
            print("GPT layout", fields[0] == b"EFI PART", *fields[1:3], *fields[5:9],
                  *fields[10:13], flush=True)
        entries = self.pread(self, 16384, 1024)
        roles = {getattr(gpt, k).bytes_le: k for k in ("EFI", "MSR", "DATA", "BOOT", "ROOT", "RECOVERY")}
        for kind, _, first, last, flags, _ in gpt.ENTRY.iter_unpack(entries):
            if kind != bytes(16):
                print("GPT member", roles.get(kind, "other"), first, last, hex(flags), flush=True)

    def inspect(self, arch):
        with patch.object(gpt.os, "pread", self.pread, create=True):
            return gpt.inspect(self, self.size, arch)


def main(folder, arch):
    need(arch in ("amd64", "arm64"), "Expected the native media architecture")
    file = folder / "fixture.vhdx"
    need(file.is_file() and file.resolve() == file and folder.name.startswith("blasto-"),
         "Expected only the detached file in the temporary test directory")
    with file.open("rb") as stream:
        disk = Detached(stream)
        need(disk.size == 96 * GIB, "Wrong VHDX size")
        disk.describe()
        layout = disk.inspect(arch)
        need(layout.code == (folder / "handoff.txt").read_text(encoding="ascii").strip(),
             "Windows setup and the live installer computed different codes")
        other = "amd64" if arch == "arm64" else "arm64"
        need(disk.inspect(other).code != layout.code, "Windows code did not distinguish the media CPU")
        print(f"Detached handoff matched {arch} and differed for {other}.")
        need(layout.one(gpt.DATA).size == 57 * GIB and layout.one(gpt.BOOT).start == 58 * GIB
             and layout.capacity == 32 * GIB and layout.one(gpt.RECOVERY).start == 92 * GIB,
             "Unexpected final Windows geometry")
        print("Live installer accepted both GPT copies, NTFS and the Windows code after shrink.")
        for name, kind in (("boot", gpt.BOOT), ("system", gpt.ROOT)):
            part = layout.one(kind)
            counts = disk.reservation(part.start, part.size)
            print(f"Reservation {name}, bytes checked in payload {counts[6]}, "
                  f"explicit zero {counts[2]}, unallocated {counts[0]}")


if __name__ == "__main__":
    need(len(sys.argv) == 3, "Expected the temporary test directory and CPU")
    main(Path(sys.argv[1]).absolute(), sys.argv[2])
