"""Windows and Linux handoff measured on sparse files and private firmware data."""
from dataclasses import replace
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

import reserved_bytes_fixture
import windows_fixture
import windows_image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("installer", "recovery", "apps")]
from checkpoints import Refused
import client
import binding
import windows_disk as gpt
import windows_install as setup
import windows_uefi as efi


@lru_cache(maxsize=2)
def windows(arch):
    with TemporaryDirectory() as folder:
        return windows_image.fields(arch, windows_fixture.build(), folder)


def protective(arch, case):
    """Change one property of a sparse Windows handoff before actual inspection."""
    guid, size, parts, _ = windows(arch)
    small_last = size // gpt.SECTOR - 1
    if case in (11, 12):
        size = 3 << 40
    with TemporaryFile() as disk:
        disk.truncate(size)
        fd = disk.fileno()
        windows_image.table(fd, guid, size, parts, windows_span=case != 0)
        windows_image.boot_record(fd, parts)
        edits = {
            2: (458, struct.pack("<I", small_last - 1)),
            3: (458, struct.pack("<I", small_last + 1)),
            4: (454, struct.pack("<I", 2)),
            5: (466, b"\x07"),
            6: (512, bytes(8)),
            7: (size - 33 * 512, bytes(16)),
            8: (446, b"\x80"),
            9: (450, b"\x07"),
            10: (458, bytes(4)),
            12: (458, struct.pack("<I", 0xfffffffe)),
            13: (510, bytes(2)),
            14: (454, bytes(4)),
        }
        if case in edits:
            offset, value = edits[case]
            if os.pwrite(fd, value, offset) != len(value):
                raise OSError("Incomplete fixture write")
        try:
            layout = gpt.inspect(fd, size, arch)
        except Refused:
            return 0
        if layout.disk != guid or layout.size != size:
            raise AssertionError("The MBR changed the GPT disk identity")
        return 1


def inspect(arch, case):
    guid, size, original, code = windows(arch)
    rows = list(original)
    boot, root = rows[4:]
    if case == 6:
        rows[3] = (*rows[3][:2], rows[2][2], rows[3][3])
    if case == 7:
        rows[4] = (boot[0], root[1], *boot[2:])
    if case == 8:
        rows[5] = (UUID(int=8), *root[1:])
    if case == 9:
        rows[4] = (*boot[:3], boot[3] - 512)
    if case == 10:
        rows[5] = (*root[:2], root[2] + gpt.MIB, root[3])
    if case == 11:
        rows[5] = (*root[:3], root[3] + gpt.MIB)
    if case == 12:
        rows.pop(0)
    if case == 14:
        for index, row in enumerate(rows[4:], 4):
            rows[index] = (*row[:2], row[2] + gpt.MIB, row[3])
    if case in (15, 18):
        rows[0] = (rows[0][0], guid if case == 18 else UUID(int=165), *rows[0][2:])
    if case == 19:
        rows[4], rows[5] = rows[5], rows[4]
    with TemporaryFile() as disk:
        fd = disk.fileno()
        disk.truncate(size)
        windows_image.table(fd, guid, size, rows, windows_span=case == 58)
        windows_image.boot_record(fd, original)
        for location in {1: [528], 2: [size - 496], 3: [1024], 4: [1024, size - 33 * 512],
                         5: [466], 13: [original[2][2] + 3], 17: [454]}.get(case, []):
            os.pwrite(fd, bytes([os.pread(fd, 1, location)[0] ^ 1]), location)
        layout = gpt.inspect(fd, size, "x86" if case == 16 else arch)
    if case == 19 and layout.one(gpt.BOOT).number != 6:
        raise AssertionError("Ignored GPT numbering")
    return layout, code


def variables(layout, case, folder):
    esp = layout.one(gpt.EFI)
    # Build a Windows-shaped entry independently of the production publisher.
    path = r"\EFI\Microsoft\Boot\bootmgfw.efi"
    if case == 22:
        path = path.lower()
    if case == 28:
        path = r"\EFI\Other\bootmgfw.efi"
    name = (path + "\0").encode("utf-16-le")
    nodes = b"\x01\x01\x06\x00\x00\x0a" if case == 23 else b""
    nodes += struct.pack("<BBHIQQ16sBB", 4, 1, 42, esp.number, esp.start // 512,
                         esp.size // 512, bytes(16) if case == 27 else esp.guid.bytes_le, 2, 2)
    nodes += struct.pack("<BBH", 4, 4, 4 + len(name)) + name + b"\x7f\xff\x04\x00"
    entry = struct.pack("<IIH", 7, 0 if case == 26 else 1, len(nodes))
    entry += "Windows Boot Manager\0".encode("utf-16-le") + nodes
    if case == 21:
        entry += b"WINDOWS\0\0\0"
    old = efi.option_path(folder, 2)
    old.write_bytes(entry)
    other = efi.option_path(folder, 3)
    other.write_bytes(entry if case == 24 else efi.ATTR + b"other")
    order = folder / ("BootOrder" + efi.NAMESPACE)
    order.write_bytes(efi.ATTR + (b"\x03\x00" if case == 25 else b"\x03\x00\x02\x00") +
                      (b"\x03" if case == 30 else b""))
    if case == 29:
        (folder / ("SecureBoot" + efi.NAMESPACE)).write_bytes(b"\x06\0\0\0\x01")
    if case == 31:
        efi.option_path(folder, 256).write_bytes(b"existing choice")
    if case == 32:
        other.write_bytes(efi.entry(layout.one(gpt.BOOT), efi.TITLE, efi.BLASTO))
    return order, old, other, entry


def boot_choice(arch, case):
    layout, _ = inspect(arch, 0)
    with TemporaryDirectory() as folder:
        return publication(layout, case, Path(folder))


def publication(layout, case, folder):
    """Observe the actual registration writes on temporary EFI variables."""
    order, old, other, entry = variables(layout, 20, folder)
    if case in (14, 15):
        # Put the original two entries last so the whole order must be read.
        extra = list(range(0x200, 0x200 + (254 if case == 14 else 255)))
        for index in extra:
            efi.option_path(folder, index).write_bytes(efi.ATTR + struct.pack("<H", index))
        order.write_bytes(efi.ATTR + struct.pack(f"<{len(extra)}H", *extra) + order.read_bytes()[4:])
    inactive = efi.option_path(folder, 40)
    if case == 10:
        inactive.write_bytes(efi.ATTR + b"inactive")
    data = order.read_bytes()
    candidate = efi.option_path(folder, 256)
    try:
        plan = efi.inspect(layout, folder)
    except Refused:
        assert case == 15 and not candidate.exists() and order.read_bytes() == data
        return 0
    replacement = efi.ATTR + b"changed"
    if case in (8, 9):
        disk = SimpleNamespace(name="vda", identity="fixture")

        def phrase():
            fresh = efi.inspect(layout, folder)
            return setup.Review(layout, fresh, "ABCD-1234").phrase(disk)

        first = phrase()
        assert first == phrase()
        (other if case == 8 else candidate).write_bytes(replacement)
        return 3 if phrase() != first and order.read_bytes() == data else 0

    expected = efi.ATTR + struct.pack("<H", 256) + data[4:]
    alternate = efi.ATTR + struct.pack("<H", 2)
    secure = folder / ("SecureBoot" + efi.NAMESPACE)
    if case == 7:
        other.write_bytes(replacement)
    if case == 10:
        inactive.write_bytes(replacement)
    if case == 20:
        secure.write_bytes(b"\x06\0\0\0\x01")
    if case == 21:
        order.write_bytes(alternate)

    writes = []
    write = efi.write_variable

    def observe(path, body, new):
        writes.append(path)
        if case == 17 and not new:
            raise Refused("Order update refused")
        write(path, body, new)
        if new:
            if case == 1:
                candidate.write_bytes(replacement)
            if case == 2:
                candidate.unlink()
            if case == 3:
                other.write_bytes(entry)
            if case == 4:
                other.write_bytes(replacement)
            if case == 5:
                old.write_bytes(replacement)
            if case == 6:
                secure.write_bytes(b"\x06\0\0\0\x01")
            if case == 18:
                candidate.write_bytes(b"")
            if case == 19:
                other.unlink()
        elif case == 11:
            other.write_bytes(replacement)
        elif case == 12:
            order.write_bytes(alternate)
        elif case == 13:
            candidate.write_bytes(replacement)
        elif case == 16:
            old.write_bytes(replacement)

    before = {p: p.read_bytes() for p in folder.iterdir()}
    with patch.object(efi, "write_variable", observe):
        try:
            efi.register(layout, plan, folder)
        except (Refused, FileNotFoundError):
            assert old.read_bytes() == (replacement if case in (5, 16) else entry)
            if not writes:
                assert not candidate.exists() and order.read_bytes() == before[order]
                return 0
            if case in (11, 12, 13, 16):
                assert writes == [candidate, order]
                assert order.read_bytes() == (alternate if case == 12 else expected)
                return 4
            assert writes == ([candidate, order] if case == 17 else [candidate])
            assert order.read_bytes() == data
            return 2
    assert writes == [candidate, order] and order.read_bytes() == expected
    assert all(p.read_bytes() == body for p, body in before.items() if p != order)
    assert candidate.read_bytes() == efi.entry(layout.one(gpt.BOOT), efi.TITLE, efi.BLASTO)
    return 1


def firmware(layout, case, folder):
    order, old, other, entry = variables(layout, case, folder)
    plan = efi.inspect(layout, folder)
    if case == 33:
        order.write_bytes(efi.ATTR + b"\x02\x00")
    if case == 34:
        old.write_bytes(entry + b"X")
    if case == 35:
        original = efi.write_variable
        replacement = efi.ATTR + b"\x02\x00"

        def changed(path, data, new):
            original(path, data, new)
            if new:
                order.write_bytes(replacement)
        with patch.object(efi, "write_variable", changed):
            try:
                efi.register(layout, plan, folder)
            except Refused:
                if order.read_bytes() == replacement and old.read_bytes() == entry:
                    return 4
                raise
        raise AssertionError("Late firmware change was lost")
    efi.register(layout, plan, folder)
    expected_id = 257 if case == 31 else 256
    candidate = efi.option_path(folder, expected_id).read_bytes()
    if (old.read_bytes() != entry or order.read_bytes() != efi.ATTR +
            struct.pack("<HHH", expected_id, 3, 2) or layout.one(gpt.BOOT).guid.bytes_le not in candidate or
            "\\EFI\\Blasto\\chooser.efi\0".encode("utf-16-le") not in candidate):
        raise AssertionError("Boot order or chooser changed")
    return 3


def mapping(layout, case):
    part = layout.one({46: gpt.EFI, 48: gpt.EFI, 49: gpt.DATA, 52: gpt.EFI}.get(case, gpt.ROOT))
    if case == 50:
        part = replace(part, size=-512)
    if case == 51:
        part = replace(part, start=layout.size - 512)
    write = case not in (46, 52)
    disk = SimpleNamespace(size=layout.size)
    handles, writes = [], []

    def handle(path, flags):
        if str(path) not in ("/dev/loop-control", "/dev/loop4"):
            raise AssertionError("Unexpected file opened")
        handles.append(str(path))
        return 21 if str(path) == "/dev/loop-control" else 22

    class Node(type(Path())):
        def read_text(self):
            return "600"

        def stat(self):
            return SimpleNamespace(st_rdev=os.makedev(7, 4))

    def ioctl(fd, request, data=None):
        if request == binding.LOOP_CTL_GET_FREE:
            return 4
        if request == binding.LOOP_CONFIGURE:
            expected = 4 if write else 5
            if (fd != 22 or struct.unpack_from("<II", data) != (20, 512) or
                    struct.unpack_from("<QQ", data, 32) != (part.start, part.size) or
                    struct.unpack_from("<I", data, 60) != (expected,)):
                raise AssertionError("Unexpected loop configuration")
            writes.append(data)
            return 0
        if request == binding.LOOP_GET_STATUS64:
            status = bytearray(232)
            struct.pack_into("<QQ", status, 24, part.start + (512 if case == 47 else 0), part.size)
            struct.pack_into("<I", status, 52, 4 if write or case == 52 else 5)
            return bytes(status)
        if request == binding.BLKGETSIZE64:
            return struct.pack("<Q", part.size + (512 if case == 53 else 0))
        if request == binding.BLKGETDISKSEQ:
            return struct.pack("<Q", 601 if case == 54 else 600)
        raise AssertionError("Unexpected ioctl")

    with patch.object(binding, "check_source"), patch.object(binding, "Path", Node), \
            patch.object(binding.os, "open", handle), patch.object(binding.os, "close"), \
            patch.object(binding.os, "fsync"), patch.object(binding.os, "fstat", return_value=Node("/").stat()), \
            patch.object(binding.fcntl, "ioctl", ioctl):
        try:
            with setup.volume(disk, 20, part, write) as view:
                view.check()
        finally:
            if case in (48, 49, 50, 51) and handles:
                raise AssertionError("Opened a device before checking bounds or role")
    if len(writes) != 1:
        raise AssertionError("Expected one mapping")
    return 8


def desktop_monitor(case):
    """Exercise the real keyboard and display calls using an in-memory QMP conversation."""
    import windows_guest

    phase = "restored" if case in (60, 63) else "installed"
    credential = b"cafe"
    sent, requests, prompts = [], [], []
    keys = len("blasto") + len(credential) + 2
    greeting = {} if case == 61 else {"QMP": {}}
    replies = [greeting, {"return": {}}] + [{"return": {}}] * (keys + 1)
    if case in (62, 63):
        replies[2 if case == 62 else -1] = {"error": {}}
    stream = BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in replies))
    frame = b"P6\n8 8\n255\n" + bytes(range(192))

    def respond(row):
        request = json.loads(row)
        requests.append(request)
        if request["execute"] == "screendump":
            path = Path(request["arguments"]["filename"])
            assert path.parent.parent == folder and path.name == phase + ".ppm"
            if case != 63:
                path.write_bytes(frame)

    parent = SimpleNamespace(settimeout=lambda _: None, makefile=lambda _: stream, sendall=respond)
    console = SimpleNamespace(send=sent.append, wait=prompts.append)
    try:
        with TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            windows_guest.show_desktop(console, parent, folder, phase, credential)
            assert (folder / (phase + ".ppm")).read_bytes() == frame
    except RuntimeError as error:
        if case == 61:
            assert str(error) == "QMP handshake failed" and not requests
        else:
            assert error.args == ("QMP command failed", "input-send-event" if case == 62 else "screendump")
        assert stream.closed and not any(b"lxqt-leave" in line for line in sent)
        return 0
    assert stream.closed and prompts == [b"BLASTO_TTY_READY"] * 2 + [b"BLASTO_PANEL_OK"]
    assert [m["execute"] for m in requests] == ["qmp_capabilities"] + ["input-send-event"] * keys + ["screendump"]
    assert sent[-1] == b"DISPLAY=:0 lxqt-leave --shutdown"
    return 9


@lru_cache(maxsize=2)
def detached(arch):
    """Read a C# plan from a converted disk using each CPU, keeping everything else fixed."""
    guid, size, parts, code = windows(arch)
    with TemporaryDirectory() as folder:
        source = Path(folder) / "test.raw"
        target = Path(folder) / "test.vhdx"
        with source.open("xb") as disk:
            disk.truncate(size)
            windows_image.table(disk.fileno(), guid, size, parts, windows_span=True)
            windows_image.boot_record(disk.fileno(), parts)
        subprocess.run(["qemu-img", "convert", "-f", "raw", "-O", "vhdx", "-o",
                        "subformat=dynamic,block_size=1048576", source, target], check=True, timeout=90)
        with target.open("rb") as stream:
            reader = reserved_bytes_fixture.Detached(stream)
            other = "amd64" if arch == "arm64" else "arm64"
            return tuple(6 if reader.inspect(cpu).code == code else 0 for cpu in (arch, other))


def windows_host(arch, case):
    """Measure the wizard conditions or stop live discovery before opening a disk."""
    if case < 30:
        outcome = windows_fixture.measure(arch, 100 + case)
        if outcome not in (0, 6):
            raise AssertionError("The Windows host probe reached an unexpected step")
        return int(outcome == 6)

    import install_usb_fixture
    import target

    name, status, source = (
        ("qemu", 0, "cd"),
        ("kvm", 0, "cd"),
        ("microsoft", 0, "cd"),
        ("vmware", 0, "cd"),
        ("parallels", 0, "cd"),
        ("oracle", 0, "cd"),
        ("none", 1, "cd"),
        ("none", 0, "cd"),
        ("", 0, "cd"),
        ("kvm", 1, "cd"),
        ("qemu", 2, "cd"),
        ("unrecognized", 0, "cd"),
        ("docker", 0, "cd"),
        ("qemu\nvmware", 0, "cd"),
        ("microsoft ", 0, "cd"),
        ("microsoft", 0, "rw"),
        ("qemu", 0, "disk"),
        ("vmware", 0, "usb"),
        ("parallels", 0, "other"),
        ("oracle", 0, "suffix"),
        ("kvm", 0, "two"),
        ("qemu", 0, "absent"),
    )[case - 30]
    cd = "iso9660 /dev/sr0 ro,nosuid 11:0"
    mount = {
        "cd": cd, "rw": "iso9660 /dev/sr0 rw 11:0",
        "disk": "iso9660 /dev/vda ro 252:0", "usb": "iso9660 /dev/sda ro 8:0",
        "other": "ext4 /dev/sr0 ro 11:0", "suffix": "iso9660 /dev/sr0p1 ro 11:0",
        "two": cd + "\n" + cd, "absent": "",
    }[source]

    class Enumerated(Exception):
        pass

    def paths(path):
        if path == "/sys/firmware/efi":
            return SimpleNamespace(is_dir=lambda: True)
        if path == "/sys/block":
            return SimpleNamespace(iterdir=enumerate_disks)
        raise AssertionError("Unexpected host access")

    def enumerate_disks():
        raise Enumerated

    def find(*args):
        assert args[:2] == ("findmnt", "-nro") and args[3] == "-M"
        if args[2] == "FSTYPE" and args[4] == "/":
            return "overlay"
        if args[2] == "FSTYPE,OPTIONS":
            return {"media": "iso9660 ro", "base": "ext4 ro"}[args[4].name]
        assert args[4] == target.LIVE / "media"
        assert args[2] == "FSTYPE,SOURCE,OPTIONS,MAJ:MIN"
        return mount

    def detect(args, **kwargs):
        assert args == ["systemd-detect-virt", "--vm"]
        return SimpleNamespace(returncode=status, stdout=name + "\n")

    with TemporaryDirectory() as folder:
        sysfs = Path(folder)
        install_usb_fixture.select(sysfs, 22)
        boot_device = target.boot_device
        assert boot_device("iso9660 /dev/sda ro 8:0", sysfs) == ("usb", "sda")
        with (patch.object(target, "os", SimpleNamespace(geteuid=lambda: 0)),
              patch.object(target, "Path", paths), patch.object(target, "run", find),
              patch.object(target, "subprocess", SimpleNamespace(run=detect)),
              patch.object(target, "boot_device", lambda value: boot_device(value, sysfs))):
            try:
                target.detect(windows=True)
            except Enumerated:
                return 2
            except Refused:
                return 0
    raise AssertionError("Windows host fixture cannot return a real disk")


def measure(arch, case):
    if case >= 59:
        return desktop_monitor(case)
    try:
        layout, code = inspect(arch, case)
        if case < 20 or case == 58:
            return 1 if layout.code == code else 2
        if case <= 35:
            with TemporaryDirectory() as folder:
                return firmware(layout, case, Path(folder))
        if case in (36, 37):
            text = efi.menu(str(layout.disk), "bad\nid" if case == 36 else "A1B2-C3D4")
            if ("set default=0" not in text or "set timeout=10" not in text or
                    text.index("Windows Boot Manager") > text.index("Blasto OS") or
                    "chainloader ($win)/EFI/Microsoft/Boot/bootmgfw.efi" not in text or
                    "configfile /@root/boot/blasto.cfg" not in text):
                raise AssertionError("Incomplete boot menu")
            return 5
        if case < 42:
            phrase = "INSTALL vda 1234abcd"
            plan = {"confirmation": phrase}
            if case != 41:
                plan["windows"] = {}
            answer = phrase + {38: "", 39: " XYZ"}.get(case, " " + code)
            return 6 if client.confirmed(plan, answer) else 0
        if case <= 44:
            with TemporaryFile() as f:
                f.truncate(2048)
                part = replace(layout.one(gpt.BOOT), start=512, size=1024)
                if case != 42:
                    os.pwrite(f.fileno(), b"x", 1535 if case == 43 else 1536)
                return 7 if setup.empty(f.fileno(), part) else 0
        if case <= 54:
            return mapping(layout, case)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "etc").mkdir()
            marker = root / setup.GROWROOT
            if case == 56:
                marker.symlink_to(root / "outside")
            if case != 57:
                setup.protect(root)
            setup.protected(root)
            if not (root / "etc/growroot-disabled").is_file():
                raise AssertionError("Missing cloud-initramfs guard")
            return 7
    except Refused:
        return 0
