"""Model a small set of BAT and payload cases in private QEMU VHDX copies."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import runpy
import struct
import subprocess
from tempfile import TemporaryDirectory
from uuid import UUID

adapter = runpy.run_path(str(Path(__file__).with_name("windows") / "InspectVhdx.py"))
Detached, gpt = adapter["Detached"], adapter["gpt"]
MIB, GIB = 1 << 20, 1 << 30
BOUNDARY = 4 << 30  # The first BAT sector bitmap slot with 512-byte sectors.


@lru_cache(maxsize=2)
def image(sparse):
    with TemporaryDirectory() as folder:
        path = Path(folder) / "sample.vhdx"
        mode = "off" if sparse else "on"
        subprocess.run(["qemu-img", "create", "-q", "-f", "vhdx", "-o",
                        f"block_size={MIB},block_state_zero={mode}", path, "8G"], check=True)
        # Two nonzero sectors surround an empty range in the same backed block.
        subprocess.run(["qemu-io", "-f", "vhdx", "-c", f"write -q -P 85 {BOUNDARY} 512",
                        "-c", f"write -q -P 85 {BOUNDARY + MIB - 512} 512", path], check=True)
        return path.read_bytes()


@lru_cache(maxsize=3)
def boundary_image(shift, block):
    """Write two boot sectors and one sector just outside the reservation."""
    with TemporaryDirectory() as folder:
        path = Path(folder) / "shrink.vhdx"
        boot = Path(folder) / "sector"
        sector = bytearray(512)
        sector[3:13] = b"NTFS    \x00\x02"
        sector[510:] = b"\x55\xaa"
        boot.write_bytes(sector)
        subprocess.run(["qemu-img", "create", "-q", "-f", "vhdx", "-o",
                        f"block_size={block},block_state_zero=on", path, "96G"], check=True)
        subprocess.run(["qemu-io", "-f", "vhdx",
                        "-c", f"write -q -s sector {GIB + shift} 512",
                        "-c", f"write -q -s sector {58 * GIB + shift - 512} 512",
                        "-c", f"write -q -P 85 {90 * GIB + shift} 512", path], cwd=folder, check=True)
        return path.read_bytes()


def boundary(case):
    shift = 0 if case in (23, 32) else MIB
    block = MIB if case == 40 else 2 * MIB
    file = BytesIO(boundary_image(shift, block))
    disk = Detached(file)
    start = 58 * GIB + shift
    end = start + 32 * GIB
    placement = "aligned" if case in (23, 31) else "unknown" if case == 39 else "shared"
    layout = gpt.Layout(UUID(int=1), disk.size, (
        gpt.Part(3, gpt.DATA, UUID(int=3), GIB + shift + (512 if case == 34 else 0),
                 57 * GIB - (512 if case == 33 else 0)),
        gpt.Part(5, gpt.BOOT, UUID(int=5), start + (512 if case == 36 else 0), 128 * MIB),
        gpt.Part(6, gpt.ROOT, UUID(int=6), start + 128 * MIB + (512 if case == 37 else 0),
                 32 * GIB - 128 * MIB - (512 if case == 38 else 0)),
        gpt.Part(4, gpt.RECOVERY, UUID(int=4), 92 * GIB + shift + (512 if case == 35 else 0), GIB),
    ), "amd64", bytes(32))
    # Edit only an in-memory copy, using the expected BAT stride of a
    # standalone image with 512-byte sectors, including bitmap slots.
    damage = {24: start, 25: start + MIB - 1, 26: end - MIB, 27: end - 1,
              28: start - 1, 29: start - 512 + 48, 30: start - 512}
    if case in damage:
        offset = damage[case]
        entry = disk.bat + 8 * (offset // block + offset // (4 * GIB))
        file.seek(entry)
        value, = struct.unpack("<Q", file.read(8))
        assert value & (MIB - 1) == 6
        if case == 30:
            file.seek(entry)
            file.write(struct.pack("<Q", 2))
        else:
            file.seek((value & -MIB) + offset % block)
            file.write(b"\x01")
    before = file.getvalue()
    try:
        results = disk.reservations(layout, placement)
    except ValueError:
        return 0
    finally:
        assert file.getvalue() == before
    assert results["boot"] == {0: 0, 2: 128 * MIB - shift, 6: shift}
    assert results["system"] == {0: 0, 2: 32 * GIB - 128 * MIB - shift, 6: shift}
    return 3 if results["boot"][6] else 2


def measure(case):
    if case >= 22:
        return boundary(case)
    file = BytesIO(image(case == 0))
    disk = Detached(file)
    entry = disk.bat + 8 * (BOUNDARY // MIB + 1)
    file.seek(entry)
    value, = struct.unpack("<Q", file.read(8))
    assert value & (MIB - 1) == 6
    backing = value & -MIB
    start, size = BOUNDARY + 512, MIB - 1024
    if case in (0, 1, 7, 8, 9, 10, 11, 12, 13, 14, 21):
        start, size = 0, MIB
    if case in (3, 4):
        file.seek(backing + (512 if case == 3 else MIB - 513))
        file.write(b"\x01")
    if case in (5, 6):
        start, size = BOUNDARY - 512, 1024
        if case == 6:
            file.seek(backing)
            file.write(bytes(512))
    invalid = {7: 7, 8: 1, 9: 3, 10: value | 16, 11: backing, 12: value, 21: 6}
    if case in invalid:
        file.seek(disk.bat)
        file.write(struct.pack("<Q", invalid[case]))
        if case == 12:
            file.truncate(backing + MIB - 1)
            disk = Detached(file)
    if case == 13:
        disk.bat_size = 7
    start, size = {15: (disk.size - 512, 512), 16: (disk.size - 512, 1024),
                   17: (1, 512), 18: (0, 511), 19: (0, 0), 20: (-512, 512)}.get(case, (start, size))
    before = file.getvalue()
    try:
        if case == 14:
            disk.pread(disk, 512, 0)
            raise AssertionError("Unallocated test metadata accepted")
        totals = disk.reservation(start, size)
    except ValueError:
        return 0
    finally:
        assert file.getvalue() == before
    if totals[0] == size:
        return 1
    if totals[2] == size:
        return 2
    assert totals == ({0: 0, 2: 512, 6: 512} if case == 6 else {0: 0, 2: 0, 6: size})
    return 3
