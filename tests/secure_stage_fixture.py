"""Inspect the real supplemental archive, using tiny synthetic inputs and no VM disks."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from debian_efi_fixture import programs
from installer_fixture import Refused
import secure_live_fixture
import secure_stage as stage


def config(arch, case):
    profile = "desktop" if case in (1, 7) else "core"
    volume = "BLASTO_LIVE_AB1234567890ABCDEF01"
    original = stage.boot_loader.config_bytes(arch, profile, volume)
    if case == 2:
        arch = "other"
    if case == 3:
        profile = "other"
    if case in (4, 5, 6, 7):
        command = b"linux /blasto/vmlinuz console=tty0\n"
        ramdisk = b"initrd /blasto/initrd\n"
        original = {4: ramdisk, 5: command, 6: command * 2 + ramdisk,
                    7: command + ramdisk + command[:-1] + b" nomodeset\n" + ramdisk}[case]
        with patch.object(stage.boot_loader, "config_bytes", return_value=original):
            actual = stage.configuration(arch, profile, volume)
    else:
        actual = stage.configuration(arch, profile, volume)
    token = b"blasto.efi_test=1 "
    extra = b" /boot/debian-efi.cpio.gz"
    return (actual.count(token) == actual.count(extra) == original.count(b"linux /blasto/vmlinuz ") > 0
            and actual.replace(token, b"").replace(extra, b"") == original)


def sources(root, arch, case):
    paths = {name: root / name for name in programs(arch)}
    for name, data in programs(arch).items():
        paths[name].write_bytes(data)
    shim, grub = paths.values()
    if case == 9:
        paths.pop(grub.name)
    if case == 10:
        paths["other"] = shim
    if case == 11:
        shim.symlink_to(shim.rename(root / "elsewhere"))
    if case == 12:
        grub.unlink()
        grub.mkdir()
    if case in (13, 14):
        with shim.open("wb") as stream:
            stream.truncate(0 if case == 13 else 8 * 1024**2 + 1)
    if case == 15:
        (root / "pack" / stage.PREFIX).mkdir(parents=True)
    return paths


def archive(root, arch, case):
    paths = sources(root, arch, case)
    out = root / "extra.gz"
    out.write_bytes(stage.encode(paths, arch, root / "pack"))
    if case in (30, 31, 32):
        check = root / "read"
        expected = root / stage.EXTRA
        expected.parent.mkdir()
        if case == 32:
            out.write_bytes(b"invalid")
        expected.write_bytes(out.read_bytes() + (b"x" if case == 31 else b""))
        check.write_bytes(out.read_bytes())
        with patch.object(stage, "capture") as reader:
            stage.readback(root / "trial.iso", root, check, arch)
        assert reader.call_args.args[-2:] == ("/boot/debian-efi.cpio.gz", check)
        return True
    items = stage.early_files.entries(out)
    prefix = stage.PREFIX
    shim, grub = [prefix + "/" + name for name in paths]
    if case in (16, 17):
        items[shim if case == 16 else grub] = (0o100400, 1, b"other")
    elif case == 18:
        items[shim], items[grub] = items[grub], items[shim]
    elif case == 19:
        items["install"] = items[prefix]
    elif case == 20:
        items.pop(prefix)
    elif case in (21, 22, 23):
        items[prefix] = {21: (0o40755, 2, b""), 22: (0o40700, 0, b""), 23: (0o40700, 2, b"x")}[case]
    elif case in (24, 25, 26):
        mode, count = {24: (0o100600, 1), 25: (0o100400, 2), 26: (0o120400, 1)}[case]
        items[shim] = mode, count, items[shim][2]
    elif case == 27:
        items[shim.lower()] = items.pop(shim)
    elif case == 28:
        arch = "amd64" if arch == "arm64" else "arm64"
    elif case == 29:
        arch = "other"
    stage.validate(items, arch)
    return (set(items) == {prefix, shim, grub}
            and all(items[prefix + "/" + k] == (0o100400, 1, v) for k, v in programs(arch).items()))


def base(root, arch, case):
    paths = sources(root, arch, case)
    original, output = root / "initrd", root / "extra.gz"
    original.write_bytes(b"original")
    if case == 37:
        output.write_bytes(b"protected")
    items = {stage.PREFIX + ("/shim" if case == 34 else ""): None} if case in (33, 34) else {}
    read = stage.early_files.entries
    with patch.object(stage.early_files, "entries", side_effect=lambda p: items if p == original else read(p)), \
            patch.object(stage.early_files, "checked", return_value=({"busybox": b"data"}, b"load")) as early, \
            patch.object(stage.installer_files, "verify") as verify:
        if case == 36:
            verify.side_effect = ValueError("old installer")
        if case == 38:
            early.side_effect = ValueError("new init")
        try:
            stage.supplement(arch, "core", original, paths, output)
        finally:
            assert original.read_bytes() == b"original"
            if case == 37:
                assert output.read_bytes() == b"protected"
            if case in (33, 34, 36, 38):
                assert not output.exists()
        early.assert_called_once_with(items, (stage.ROOT / "live/init").read_bytes())
        verify.assert_called_once_with(items, {"busybox": b"data"}, arch, "core")
    return len(read(output)) == 3


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        pins = {a: tuple((n, hashlib.sha256(d).hexdigest()) for n, d in programs(a).items())
                for a in ("amd64", "arm64")}
        try:
            if case < 8:
                return int(config(arch, case))
            if case >= 39:
                return int(secure_live_fixture.build_packages(root, arch, (13, 10, 15, 14)[case - 39], disk=True))
            with patch.object(stage.debian_efi, "PROGRAMS", pins):
                return int((base if case >= 33 else archive)(root, arch, case))
        except (OSError, ValueError, Refused):
            return 0
