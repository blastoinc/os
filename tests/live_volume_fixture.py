"""Exercise the ISO builder, live shell and review tools on local files only."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import boot_loader
import preview
import secure_stage
import uefi_rebuild_fixture as grub

ROOT = Path(__file__).resolve().parents[1]
ID = grub.VOLUME
OTHER = "BLASTO_LIVE_1234567890ABCDEF0123"
NAMES = ("initrd", "system.squashfs", "vmlinuz")


def helpers(file, begin, end):
    script = (ROOT / file).read_text()
    assert script.count(begin) == script.count(end) == 1
    return script[script.index(begin):script.index(end)]


def command(tmp, expression, *args, builder=False):
    if builder:
        fn = helpers("scripts/iso", "live_volume() (", "volume=$(live_volume")
        shell = ["bash", "-euo", "pipefail"]
    else:
        fn = helpers("live/init", "boot_volume() (", 'boot_volume "$(cat /proc/cmdline)"')
        shell = ["/bin/sh"]
    return subprocess.run([*shell, "-c", fn + "\n" + expression, "fixture", *args],
                          cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True, timeout=5)


def files(tmp, cpu):
    for name in NAMES:
        (tmp / name).write_bytes((name + cpu).encode())
    return {n: hashlib.sha256((tmp / n).read_bytes()).hexdigest() for n in NAMES}


def build(tmp, cpu, case):
    hashes = files(tmp, cpu)
    if case == 57:
        (tmp / "system.squashfs").unlink()
        return command(tmp, 'live_volume "$1"', tmp, builder=True).returncode == 0
    actual = command(tmp, 'live_volume "$1"', tmp, builder=True)
    actual.check_returncode()
    label = preview.live_volume(hashes)
    assert actual.stdout == (label + "\n").encode() and len(label) == 32
    if case == 1:
        return preview.live_volume(dict(reversed(list(hashes.items())))) == label
    if 2 <= case <= 4:
        name = {2: "vmlinuz", 3: "initrd", 4: "system.squashfs"}[case]
        (tmp / name).write_bytes(b"changed")
        hashes[name] = preview.digest(tmp / name)
        changed = command(tmp, 'live_volume "$1"', tmp, builder=True)
        changed.check_returncode()
        return changed.stdout != actual.stdout and changed.stdout == (preview.live_volume(hashes) + "\n").encode()
    if case == 5:
        del hashes["vmlinuz"]
    if case == 6:
        hashes["extra"] = hashes["initrd"]
    if case in (7, 8, 9):
        hashes["initrd"] = {7: "a" * 63, 8: "A" * 64, 9: ""}[case]
    return preview.live_volume(hashes) == label


def metadata(case):
    row = "Volume Id    : " + ID
    line = {10: row, 11: "Volume Id :   " + ID + " ", 12: "",
            13: row + "\n" + row, 14: row + "\nVolume Id : " + OTHER,
            15: "Volume Id : BLASTO_LIVE", 16: row[:-1], 17: row + "0",
            18: row.replace("AB1", "ab1"), 19: row.replace("LIVE_", "LIVE-")}[case]
    return bool(preview.volume_id("ISO report\n" + line + "\nEnd\n"))


def argument(tmp, cpu, case):
    arg = "blasto.volume=" + ID
    alt = "blasto.volume=" + OTHER
    empty = "blasto.volume="
    (tmp / arg).touch()
    content = {20: arg, 21: "abc=5 " + arg + " console=tty0",
               22: "other." + alt + " " + arg, 23: "default", 24: arg + " " + arg, 25: alt + " " + arg,
               26: empty + " " + arg, 27: arg + " " + empty, 28: arg[:-1] + "*",
               29: arg[:-1], 30: arg + "0", 31: arg[:-1] + "X", 32: arg.lower(),
               33: "other." + arg, 34: arg + "$(touch bad)",
               35: boot_loader.config_bytes(cpu, "core", ID).decode().splitlines()[2]}[case]
    result = command(tmp, 'boot_volume "$1"', content)
    assert not (tmp / "bad").exists()
    if result.returncode:
        assert not result.stdout
        return False
    assert result.stdout == ID.encode()
    return True


def selection(tmp, case):
    expected = tmp / "expected"
    expected.write_bytes(ID.encode())
    offered = {45: [OTHER, ID], 46: [OTHER, ID], 47: [OTHER, OTHER]}.get(case, [ID])
    order = ["usb", "dvd"] if case == 46 else ["dvd", "usb"]
    accepted = []
    for name, value in zip(order, offered):
        field = {38: b"X" + value[1:].encode(), 39: value[:-1].encode() + b"9",
                 40: value[:-1].encode(), 44: OTHER.encode()}.get(case, value.encode())
        pos = {41: 15, 42: 17}.get(case, 16) * 2048 + 40 + int(case == 43)
        path = tmp / name
        with path.open("xb") as f:
            f.seek(pos)
            f.write(field)
            if case == 36:
                f.truncate(4 * 1024**3)
        result = command(tmp, 'matches_volume "$1" "$2"', path, expected)
        assert result.returncode in (0, 1) and not result.stdout
        if result.returncode == 0:
            accepted.append(name)
    if case in (45, 46):
        assert accepted == order[1:]
    return bool(accepted)


def measure(cpu, case):
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        try:
            if case < 10 or case == 57:
                return int(build(tmp, cpu, case))
            if case < 20:
                return int(metadata(case))
            if case < 36:
                return int(argument(tmp, cpu, case))
            if case < 48:
                return int(selection(tmp, case))
            if case < 52:
                label = preview.live_volume(files(tmp, cpu))
                if case != 48:
                    (tmp / {49: "system.squashfs", 50: "vmlinuz", 51: "initrd"}[case]).write_bytes(b"wrong")
                preview.check_volume(tmp, label)
                return 1
            if case in (52, 53, 56):
                volume = {52: "BLASTO_LIVE", 53: ID[:-1] + "\n", 56: ID.lower()}[case]
                return int(bool(boot_loader.config_bytes(cpu, "desktop", volume)))
            if case == 54:
                return int(boot_loader.config_bytes(cpu, "desktop", ID) == grub.original(cpu, "desktop"))
            assert case == 55
            result = secure_stage.configuration(cpu, "core", ID)
            assert result.count(ID.encode()) == 2
            return int(b"blasto.efi_test=1 " in result and b"blasto.volume=" + ID.encode() in result)
        except ValueError:
            return 0
