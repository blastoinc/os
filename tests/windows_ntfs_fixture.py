"""Read two boot records from a sparse planner disk. No filesystem mount or device."""
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import windows_image
from windows_live_fixture import Refused, gpt, setup, windows


def phrase(layout):
    firmware = SimpleNamespace(new_order=b"order", choices=b"unchanged")
    disk = SimpleNamespace(name="vda", identity="test")
    return setup.Review(layout, firmware, "fat").phrase(disk)


def write(fd, data, offset):
    if os.pwrite(fd, data, offset) != len(data):
        raise OSError("Incomplete test record")


def measure(arch, case):
    guid, size, original, code = windows(arch)
    rows = list(original)
    kind, key, start, length = rows[2]
    if case == 1:
        length -= gpt.MIB
    if case in (2, 3):
        start += gpt.MIB
        length -= gpt.MIB
    if case == 4:
        length = 512
    rows[2] = kind, key, start, length
    end = start + length - 512
    expected = length // 512 - 1
    with TemporaryDirectory() as folder:
        image = Path(folder) / "test.raw"
        with image.open("xb") as stream:
            stream.truncate(size)
            windows_image.table(stream.fileno(), guid, size, rows, windows_span=case in (2, 20))
            windows_image.boot_record(stream.fileno(), rows)
        with image.open("rb") as stream:
            first = bytearray(os.pread(stream.fileno(), 512, start))
            last = bytearray(os.pread(stream.fileno(), 512, end))
            assert first == last and struct.unpack_from("<Q", first, 40)[0] == expected
            if case in (21, 22, 23, 24, 25):
                saved = gpt.inspect(stream.fileno(), size, arch)

        # Change the two records independently. A matching, stale pair is
        # possible when a partition changed without a filesystem resize.
        lengths = {3: expected + 2048, 5: 0, 6: expected - 1, 7: expected + 1,
                   9: expected + (1 << 32), 10: (1 << 64) - 1}
        if case in lengths:
            for record in (first, last):
                struct.pack_into("<Q", record, 40, lengths[case])
        if case == 12:
            first[:] = bytes(512)
        if case == 13:
            last[40] ^= 1
        if case in (14, 23):
            last[0] ^= 1
        if case == 15:
            last[511] ^= 1
        if case == 16:
            last[88] ^= 1
        if case in (17, 18, 19):
            for record in (first, last):
                record[{17: 3, 18: 12, 19: 510}[case]] ^= 1
        if case in (21, 22, 24):
            for record in (first, last):
                record[72 if case != 22 else 100] ^= 1
        if case == 25:
            first[72] ^= 1
        with image.open("r+b") as stream:
            for offset, record in [(start, first), (end, last)]:
                write(stream.fileno(), record, offset)
            if case in (8, 11):
                fault = "stale" if case == 8 else "missing"
                windows_image.corrupt_ntfs(stream.fileno(), start, length, fault)
                a = os.pread(stream.fileno(), 512, start)
                b = os.pread(stream.fileno(), 512, end)
                if case == 8:
                    assert a == b and struct.unpack_from("<Q", a, 40)[0] == expected + 34 * gpt.GIB // 512
                else:
                    assert a == first and b == bytes(512)
            if case in (26, 27):
                # An intact copy in a neighboring sector is not the backup.
                offset = end + (512 if case == 26 else -512)
                write(stream.fileno(), last, offset)
                write(stream.fileno(), bytes(512), end)

        with image.open("rb") as stream:
            fd = stream.fileno()
            reads = []
            read = os.pread

            def observe(file, count, offset):
                assert file == fd
                if 34 * 512 <= offset < size - 33 * 512:
                    assert count == 512 and offset in (start, end)
                    reads.append(offset)
                    if (case == 28 and offset == end) or (case == 29 and offset == start):
                        return read(file, 511, offset)
                return read(file, count, offset)

            with patch.object(gpt.os, "pread", observe):
                try:
                    layout = gpt.inspect(fd, size, arch)
                except Refused:
                    return 0
                assert reads == [start, end] and layout.one(gpt.DATA).end == end + 512
                if case in (21, 22, 24):
                    assert saved.code == layout.code == code
                    assert saved.fingerprint != layout.fingerprint and phrase(saved) != phrase(layout)
                    if case == 24:
                        part = SimpleNamespace(source=fd, check=lambda: None)
                        try:
                            setup.Pair(part, part, saved).check()
                        except Refused as error:
                            assert "changed during setup" in str(error)
                            return 4
                        raise AssertionError("Accepted changed records during installation")
                    return 3
                if case == 20:
                    assert gpt.inspect(fd, size, arch) == layout
                    assert reads == [start, end, start, end]
                return 1 if layout.code == code else 2
