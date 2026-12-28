"""Measure the Windows-path power test on isolated QMP replies and synthetic disk files."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import windows_guest as guest
import windows_image as image
import windows_power as power

GIB = 1024**3
LOW = 204 * GIB
HIGH = 220 * GIB
CAPACITY = 256 * GIB
MAIN = runpy.run_path(str(Path(__file__).with_name("windows-vm")))["main"]


def serial(case):
    show = b"BLASTO_GUI_SHOW "
    copy = b"Copying Debian and the Blasto tools from the read-only image"
    steps = [show + name for name in (b"review", b"products", b"login", b"confirm")]
    steps.append(b"BLASTO_GUI_PROGRESS " + copy)
    profile = "core" if case in (0, 6) else "unknown" if case == 4 else "desktop"
    if case in (0, 5):
        steps = [copy]
    elif case == 2:
        steps.pop()
    elif case == 3:
        steps.append(copy)
    elif case == 7:
        steps.pop(0)
    elif case == 8:
        steps[1], steps[2] = steps[2], steps[1]
    elif case == 9:
        steps.append(steps.pop(3))
    elif case == 10:
        steps[-1] = copy
    elif case >= 11:
        steps.append((b"Configuring local sign-in", b"Preparing the boot menu",
                      b"Creating the first read-only checkpoint", b"Adding the UEFI choice",
                      b"BLASTO_GUI_SHOW complete", b"BLASTO_TEST_FAILED")[case - 11])
    return power.interrupted(b"\r\n".join(steps), profile)


def counters(case):
    stats = {"wr_bytes": 7, "failed_wr_operations": 0}
    row = {"device": "target", "stats": stats}
    dvd = {"device": "cd", "stats": {"wr_bytes": 99000000}}
    rows = {25: [{"device": "target"}], 26: [dvd], 27: [row, row], 28: {}, 29: [row, None]}.get(case, [dvd, row])
    if case == 30:
        stats.pop("wr_bytes")
    elif case in (31, 32):
        stats["wr_bytes"] = True if case == 31 else -1
    elif case == 33:
        stats["failed_wr_operations"] = 1
    elif case == 34:
        stats.pop("failed_wr_operations")
    return power.written(lambda _: rows) == 7


def cut(case):
    calls = []
    size = 4 * 1024**2
    reads = iter({18: [9, 9 + size - 1, 9 + size], 19: [9, 100, 80, 9 + size]}.get(case, [9, 9 + size]))
    status = {"running": case == 21, "status": "running" if case == 22 else "paused"}

    def execute(message):
        command = message["execute"]
        calls.append(command)
        if command == "query-blockstats":
            return [{"device": "target", "stats": {"wr_bytes": next(reads), "failed_wr_operations": 0}}]
        if command == "query-status":
            return None if case == 23 else status
        assert command in ("stop", "quit")

    clocks = [0, 121] if case == 20 else [0, 1, 2, 3, 4]
    with patch.object(power, "time", Mock(monotonic=Mock(side_effect=clocks))):
        power.cut(execute)
    return (calls == ["query-blockstats"] * (3 if case == 18 else 2) + ["stop", "query-status", "quit"])


def extents(case):
    rows = [{"start": 0, "length": LOW, "present": True, "depth": 1},
            {"start": LOW, "length": GIB, "present": True, "depth": 0},
            {"start": LOW + GIB, "length": CAPACITY - LOW - GIB, "present": False, "depth": 0}]
    if case == 36:
        rows[0]["start"] = 1
    elif case == 37:
        rows[1]["start"] -= 1
    elif case == 38:
        rows[1]["length"] = 0
    elif case == 39:
        rows[1]["depth"] = -1
    elif case == 40:
        rows.pop()
    elif case == 41:
        rows[-1]["length"] += 1
    elif case == 42:
        rows[-1]["present"] = 1
    elif case == 43:
        rows[0].pop("start")
    ranges = power.written_ranges(rows)
    return ranges == [(LOW, GIB)]


def layers(root, case):
    disk = root / "test.qcow2"
    image.command("qemu-img", "create", "-q", "-f", "qcow2", disk, "256G")
    if case == 48:
        (root / "interrupted.qcow2").write_bytes(b"existing")
    if case in (49, 51):
        disk.symlink_to(disk.rename(root / "elsewhere"))
    if case == 50:
        (root / "alias").hardlink_to(disk)
    if case == 51:
        return bool(power.digest(disk))
    if case in (48, 49, 50):
        return bool(image.preserve_partial(root))
    if case != 47:
        address = "1G" if case == 46 else "205G"
        image.command("qemu-io", "-f", "qcow2", "-c", f"write -P 0x9f {address} 4k", disk)
    try:
        guest.audit(root, LOW, HIGH)
    except AssertionError:
        return False
    original = power.digest(disk)
    frozen = image.preserve_partial(root)
    image.command("qemu-io", "-r", "-f", "qcow2", "-c", "read -P 0x9f 205G 4k", disk)
    if case == 45:
        image.command("qemu-io", "-f", "qcow2", "-c", "write -P 0x45 205G 4k", disk)
    assert original == power.digest(frozen) and frozen.stat().st_mode & 0o777 == 0o400
    try:
        guest.audit(root, LOW, HIGH, pristine=True)
    except AssertionError:
        return False
    return True


def runner(arch, case):
    profile = "core" if case == 56 else "desktop"
    busy = case != 62
    arguments = ["windows-vm", arch, profile] + (["--interrupt"] if busy else [])
    steps, checks, reads = [], [], []
    source = Mock(side_effect=["iso", "different" if case == 61 else "iso"])

    def variables():
        reads.append(len(steps))
        order = [0x21, 3, 5] if case == 63 else [0x21]
        values = {"Boot0021": SimpleNamespace(data=b"original")}
        if case == 58 and len(steps) >= 4:
            values["Boot0021"].data = b"changed"
        if steps and not busy:
            order.insert(0, 0x100)
            values["Boot0100"] = SimpleNamespace(data=b"added")
        values["BootOrder"] = SimpleNamespace(data=b"".join(i.to_bytes(2, "little") for i in order))
        return values

    def build(cpu, folder, share):
        assert cpu == arch
        (folder / "base.qcow2").write_bytes(b"base")
        (folder / "test.qcow2").write_bytes(b"layer")
        return "AF01-B901-A993-12CC", LOW, HIGH

    def occupy(folder, low):
        assert low == LOW
        (folder / "test.qcow2").rename(folder / "clean.qcow2")
        (folder / "test.qcow2").write_bytes(b"occupied")

    def freeze(folder):
        path = folder / "interrupted.qcow2"
        (folder / "test.qcow2").rename(path)
        (folder / "test.qcow2").write_bytes(b"observer")
        return path

    def exercise(cpu, edition, folder, phase, *args):
        assert cpu == arch and edition == profile
        steps.append(phase)
        disk = folder / "test.qcow2"
        if phase == "occupied":
            assert disk.read_bytes() == b"occupied"
        if phase == "interrupt":
            assert disk.read_bytes() == b"layer"
            disk.write_bytes(b"partial")
        if phase in ("original", "retry"):
            assert disk.read_bytes() == b"observer"
        if case == 59:
            (folder / "base.qcow2").write_bytes(b"changed")
        if case == 60 and phase == "retry":
            (folder / "interrupted.qcow2").write_bytes(b"changed")

    def audit(folder, low, high, *, pristine):
        assert (low, high) == (LOW, HIGH)
        checks.append(pristine)

    stub = SimpleNamespace(build=build, occupy=occupy, preserve_partial=freeze)
    edk2 = SimpleNamespace(Edk2VarStore=lambda _: SimpleNamespace(get_varlist=variables))
    overrides = {"image": source, "windows_image": stub, "exercise": exercise, "audit": audit}
    with (patch.dict(MAIN.__globals__, overrides), patch.object(sys, "argv", arguments),
          patch.dict(sys.modules, {"virt.firmware.varstore": SimpleNamespace(edk2=edk2)}),
          patch.object(os, "geteuid", return_value=1000), patch.object(os, "umask")):
        try:
            MAIN()
        except AssertionError as error:
            if str(error) in ("A protected backing disk changed", "Original Windows boot entry was modified."):
                return False
            raise
    assert source.call_count == 2 and reads == list(range(len(steps) + 1))
    if not busy:
        return steps == ["setup", "windows", "installed", "recover", "restored", "windows"] and checks == [False] * 6
    return (steps == ["occupied", "interrupt", "original", "retry", "original"]
            and checks == [True, False, True, True, True])


def test(arch, case):
    if case < 17:
        return serial(case)
    if case < 24:
        return cut(case)
    if case < 35:
        return counters(case)
    if case < 44:
        return extents(case)
    if case < 52:
        with TemporaryDirectory() as tmp:
            return layers(Path(tmp).resolve(), case)
    if case < 56:
        power.check_desktop("BAD" if case == 53 else "AF01-B901-A993-12CC",
                            b"" if case == 54 else b"test", case == 55)
        return True
    return runner(arch, case)


def measure(arch, case):
    with redirect_stdout(io.StringIO()):
        try:
            return int(test(arch, case))
        except (ValueError, RuntimeError):
            return 0
