"""Construct a sparse synthetic Windows GPT disk. Never use an existing device."""
import errno
import hashlib
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
from uuid import UUID
import zlib

ROOT = Path(__file__).resolve().parents[1]
SECTOR = 512
GIB = 1 << 30


def fields(arch, probe, folder):
    # The real Windows planner supplies the geometry and code. Probe case 1
    # uses a purely in-memory provider with a 16 GiB reservation.
    record, code, result = subprocess.check_output(
        ["mono", probe, arch, "1", folder], text=True, timeout=30).splitlines()
    version, cpu, guid, size, *rows = record.split("|")
    if (version, cpu, result, len(rows), int(size)) != ("blasto-dual-v1", arch, "2", 6, 256 * GIB):
        raise ValueError("Unexpected layout from the Windows planner fixture")
    parts = [tuple(row.split(":")) for row in rows]
    return UUID(guid), int(size), [(UUID(t), UUID(g), int(o), int(n)) for t, g, o, n in parts], code


def table(fd, guid, capacity, parts, *, windows_span=False):
    last = capacity // SECTOR - 1
    sector = bytearray(SECTOR)
    sector[450] = 0xee
    struct.pack_into("<II", sector, 454, 1, 0xffffffff if windows_span else min(last, 0xffffffff))
    sector[510:] = b"\x55\xaa"
    os.pwrite(fd, sector, 0)
    entries = bytearray(128 * 128)
    for i, (kind, uid, start, size) in enumerate(parts):
        struct.pack_into("<16s16sQQQ", entries, i * 128, kind.bytes_le, uid.bytes_le,
                         start // SECTOR, (start + size) // SECTOR - 1, 0)
    for here, there, offset in [(1, last, 2), (last, 1, last - 32)]:
        h = bytearray(SECTOR)
        struct.pack_into("<8sIIIIQQQQ16sQIII", h, 0, b"EFI PART", 0x10000, 92, 0, 0,
                         here, there, 34, last - 33, guid.bytes_le, offset, 128, 128, zlib.crc32(entries))
        struct.pack_into("<I", h, 16, zlib.crc32(h[:92]))
        os.pwrite(fd, h, here * SECTOR)
        os.pwrite(fd, entries, offset * SECTOR)


def boot_record(fd, parts):
    ntfs = bytearray(SECTOR)
    ntfs[3:13] = b"NTFS    \x00\x02"
    start, size = parts[2][2:]
    ntfs[13] = 8
    struct.pack_into("<Q", ntfs, 40, size // SECTOR - 1)
    ntfs[510:] = b"\x55\xaa"
    for offset in (start, start + size - SECTOR):
        if os.pwrite(fd, ntfs, offset) != SECTOR:
            raise OSError("Incomplete test boot record")


def command(*args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=300)


def copy(source, to, offset):
    with source.open("rb") as stream:
        fd, position = stream.fileno(), 0
        while position < source.stat().st_size:
            try:
                position = os.lseek(fd, position, os.SEEK_DATA)
            except OSError as error:
                if error.errno == errno.ENXIO:
                    return
                raise
            end = os.lseek(fd, position, os.SEEK_HOLE)
            while position < end:
                data = os.pread(fd, min(1 << 20, end - position), position)
                if not data or os.pwrite(to, data, position + offset) != len(data):
                    raise OSError("Incomplete fixture write")
                position += len(data)


def stub(arch, work, image, length):
    # Use an independent Debian EFI Hello World program. Do not put a second
    # copy of GRUB behind GRUB or confuse a returned shell with Windows.
    digest, name = next(s.split() for s in (ROOT / "tests/windows/efi.sha256").read_text().splitlines()
                        if s.endswith("_" + arch + ".deb"))
    package = ROOT / "out/cache/windows-test" / Path(name).name
    with package.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Use the pinned GNU EFI test package")
    command("dpkg-deb", "-x", package, work / "fixture")
    loader = work / "fixture/usr/lib/gnuefi/apps/t.efi"
    command("mkfs.fat", "-F", "32", "-i", "5ACD1879", "-C", image, str(length // 1024))
    command("mmd", "-i", image, "::EFI", "::EFI/Microsoft", "::EFI/Microsoft/Boot")
    command("mcopy", "-i", image, loader, "::EFI/Microsoft/Boot/bootmgfw.efi")


def firmware(arch, folder, esp, share):
    from virt.firmware.efi import devpath
    from virt.firmware.varstore import edk2
    template = "OVMF/OVMF_VARS_4M.fd" if arch == "amd64" else "AAVMF/AAVMF_VARS.fd"
    store = edk2.Edk2VarStore(str(share / template))
    items = store.get_varlist()
    if items:
        raise ValueError("Expected a blank firmware template")
    _, uid, start, size = esp
    disk = devpath.DevicePathElem()
    disk.set_gpt(1, start // SECTOR, size // SECTOR, str(uid))
    path = devpath.DevicePath.filepath(r"\EFI\Microsoft\Boot\bootmgfw.efi")
    path.insert(0, disk)
    items.set_boot_entry(0x21, "Windows Boot Manager", path)
    items.create("BootOrder").set_boot_order([0x21])
    store.write_varstore(str(folder / "vars.fd"), items)


def boot_media(arch, folder):
    """One-time selection, equivalent to picking the ISO in the firmware menu."""
    from virt.firmware.efi import devpath
    from virt.firmware.varstore import edk2
    storage = edk2.Edk2VarStore(str(folder / "vars.fd"))
    items = storage.get_varlist()
    path = "BOOTX64.EFI" if arch == "amd64" else "BOOTAA64.EFI"
    items.set_boot_entry(0x20, "Blasto test media", devpath.DevicePath.filepath("\\EFI\\BOOT\\" + path))
    items.set_boot_next(0x20)
    storage.write_varstore(str(folder / "new.fd"), items)
    (folder / "new.fd").replace(folder / "vars.fd")


def occupy(folder, low):
    """Seed the first sector of the new system area, then monitor a clean overlay."""
    disk = folder / "test.qcow2"
    occupied = folder / "occupied.qcow2"
    command("qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b",
            folder / "base.qcow2", occupied)
    offset = low + 128 * 1024 * 1024
    command("qemu-io", "-f", "qcow2", "-c", f"write -P 0x51 {offset} 512", occupied)
    disk.rename(folder / "clean.qcow2")
    command("qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", occupied, disk)
    command("qemu-io", "-r", "-f", "qcow2", "-c", f"read -P 0x51 {offset} 512", disk)


def preserve_partial(folder):
    """Keep the interrupted disk read-only underneath a new, empty write layer."""
    disk = folder / "test.qcow2"
    frozen = folder / "interrupted.qcow2"
    if (disk.resolve() != disk or not disk.is_file() or disk.stat().st_nlink != 1
            or frozen.is_symlink() or frozen.exists()):
        raise ValueError("Expected one private interrupted test disk")
    disk.rename(frozen)
    frozen.chmod(0o400)
    command("qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", frozen, disk)
    return frozen


def corrupt_ntfs(fd, start, size, fault):
    """Simulate an incomplete resize inside a fresh, sparse planner fixture."""
    end = start + size - SECTOR
    first = os.pread(fd, SECTOR, start)
    if (fault not in ("stale", "missing") or start < 0 or size < 2 * SECTOR
            or len(first) != SECTOR or first[3:11] != b"NTFS    "
            or first != os.pread(fd, SECTOR, end)
            or struct.unpack_from("<Q", first, 40)[0] != size // SECTOR - 1):
        raise ValueError("Expected two intact NTFS records in the test fixture")
    if fault == "stale":
        data = struct.pack("<Q", (size + 34 * GIB) // SECTOR - 1)
        writes = [(start + 40, data), (end + 40, data)]
    else:
        writes = [(end, bytes(SECTOR))]
    for offset, data in writes:
        if os.pwrite(fd, data, offset) != len(data):
            raise OSError("Incomplete NTFS test fault")


def build(arch, folder, share, *, ntfs_error=None):
    from windows_fixture import build as planner
    guid, capacity, parts, code = fields(arch, planner(), folder)
    with TemporaryDirectory(dir=folder) as temp:
        work = Path(temp)
        efi = work / "test-esp.fat"
        stub(arch, work, efi, parts[0][3])
        ntfs = work / "test-data.ntfs"
        _, _, start, size = parts[2]
        with ntfs.open("xb") as stream:
            stream.truncate(size)
        command("mkntfs", "-F", "-Q", "-s", "512", "-p", str(start // SECTOR), "-S", "63", "-H", "255",
                "-L", "TEST_WINDOWS", ntfs)
        base = work / "disk.raw"
        with base.open("x+b") as stream:
            stream.truncate(capacity)
            table(stream.fileno(), guid, capacity, parts, windows_span=True)
            copy(efi, stream.fileno(), parts[0][2])
            copy(ntfs, stream.fileno(), start)
            if ntfs_error:
                corrupt_ntfs(stream.fileno(), start, size, ntfs_error)
            os.pwrite(stream.fileno(), b"RECOVERY_CANARY", parts[3][2])
        command("qemu-img", "convert", "-f", "raw", "-O", "qcow2", base, folder / "base.qcow2")
    firmware(arch, folder, parts[0], share)
    command("qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b",
            folder / "base.qcow2", folder / "test.qcow2")
    return code, parts[4][2], parts[5][2] + parts[5][3]
