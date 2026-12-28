"""Exercise the EFI trial with private files, synthetic firmware values and an isolated fake sysfs."""
from dataclasses import replace
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from installer_fixture import Refused, install
from kernel_fixture import folder, system_file, write
import debian_efi as check

UUID = "550e8400-e29b-41d4-a716-446655440000"


def programs(arch):
    tag = {"amd64": "x64", "arm64": "aa64"}[arch]
    return {"BOOT" + tag.upper() + ".EFI": b"test shim " + arch.encode(),
            "grub" + tag + ".efi": b"test disk GRUB " + arch.encode()}


def prepare(root, arch, case):
    live, sys = root / "live", root / "sys"
    pair = live / "test-efi"
    kind = {20: "windows\n", 21: "other\n"}.get(case, "blank\n")
    write(live / "target-kind", kind)
    key = "blasto.efi_test=1"
    value = {1: "", 41: "", 42: "", 51: "", 52: key + " " + key, 53: "blasto.efi_test=0",
             54: "blasto.efi_test", 55: "blasto.efi_test_other=1", 57: "blasto.efi_test=x"}.get(case, key)
    write(root / "cmdline", f"console=tty0 {value} systemd.gpt_auto=0\n")
    if case in (1, 41, 42, 50, 55, 56, 57, 58):
        return
    shim, grub = (pair / name for name in programs(arch))
    pair.mkdir()
    for name, content in programs(arch).items():
        (pair / name).write_bytes(content)
    if case == 2:
        shim.unlink()
    elif case in (3, 46):
        grub.unlink()
    elif case == 4:
        write(pair / "grub.cfg", "other")
    elif case == 5:
        shim.write_bytes(b"other")
    elif case == 6:
        grub.write_bytes(b"optical")
    elif case == 7:
        grub.write_bytes(grub.read_bytes()[:-1])
    elif case == 8:
        shim.write_bytes(b"")
    elif case == 9:
        with grub.open("wb") as stream:
            stream.truncate(8 * 1024**2 + 1)
    elif case == 10:
        shim.rename(root / "elsewhere")
        shim.symlink_to(root / "elsewhere")
    elif case == 11:
        grub.unlink()
        grub.mkdir()
    elif case == 12:
        pair.chmod(0o777)
    elif case == 13:
        grub.chmod(0o666)
    elif case in (14, 15, 48):
        pair.rename(root / "other")
        if case == 48:
            pair.write_bytes(b"not a folder")
        else:
            pair.symlink_to(root / ("other" if case == 14 else "missing"))
    elif case == 49:
        old = shim.read_bytes()
        shim.write_bytes(grub.read_bytes())
        grub.write_bytes(old)

    interface = sys / "class/net"
    interface.mkdir(parents=True)
    if case != 25:
        (interface / "lo").mkdir()
    if case == 24:
        (interface / "eth0").mkdir()
    for name, status, first in (("SecureBoot", 1, 26), ("SetupMode", 0, 31)):
        path = sys / "firmware/efi/efivars" / (name + check.NAMESPACE)
        path.parent.mkdir(parents=True, exist_ok=True)
        if case != first:
            data = {1: bytes([1 - status]), 2: b"", 3: bytes([status, 0]), 4: b"\2"}
            path.write_bytes(b"\6\0\0\0" + data.get(case - first, bytes([status])))
    if case != 36:
        state = "[none] integrity confidentiality" if case == 35 else "none [integrity] confidentiality"
        write(sys / "kernel/security/lockdown", state + "\n")


def examine(root, arch, case):
    other = "arm64" if arch == "amd64" else "amd64"
    if case in range(37, 43) or case in (56, 58):
        op = {37: "install", 38: "check-efi", 39: "repair-efi", 40: "restore",
              41: "repair-efi", 42: "install", 56: "repair-efi", 58: "preview"}[case]
        check.check_action(op, case in (37, 42))
        return 1
    if case == 46:
        # Never attempt to open any disk, even if the check unexpectedly accepts the pair.
        with patch.object(install, "preflight", return_value=("6.12", arch)), \
                patch.object(install, "detect", side_effect=AssertionError("unexpected disk scan")):
            install.install(None, None, None, None, None)
            return 1

    pair = check.prepare("other" if case == 16 else arch)
    if pair is None:
        assert case in (1, 55), "Test media cannot fall back to the ordinary loader"
        return 1
    assert case not in (1, 55)
    if case == 43:
        pair = replace(pair, shim=b"changed")
    if case == 44:
        (root / "live/test-efi").rename(root / "removed")
    if case == 45:
        with patch.object(install, "run", side_effect=AssertionError("unexpected format")):
            install.populate(*([None] * 8), windows=object(), pair=pair)
            return 1
    work = root / "stage"
    work.mkdir()
    if case == 47:
        (work / "grub.cfg").symlink_to(root / "outside")
    paths = pair.stage(work, UUID + "\nboot" if case == 18 else UUID, other if case == 17 else arch)
    if case == 19:
        pair.stage(work, UUID, arch)
    shim, grub = programs(arch)
    assert paths == [work / name for name in ("grub.cfg", grub, shim)]
    assert paths[0].read_bytes() == (f"search --no-floppy --fs-uuid --set=root {UUID}\n"
                                     "configfile /@root/boot/blasto.cfg\n").encode()
    assert {p.name: p.read_bytes() for p in paths[1:]} == programs(arch)
    return 1


def measure(arch, case):
    pins = {arch: tuple((name, hashlib.sha256(data).hexdigest()) for name, data in programs(arch).items())}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        prepare(root, arch, case)
        machine = {22: "none", 23: "vmware"}.get(case, "qemu")
        with patch.multiple(check, LIVE=root / "live", SYS=root / "sys", CMDLINE=root / "cmdline",
                            PROGRAMS=pins,
                            directory=folder, regular=system_file), patch.object(check, "run", return_value=machine):
            try:
                result = examine(root, arch, case)
            except (Refused, OSError):
                result = 0
            assert not (root / "outside").exists()
            if case in (18, 43):
                assert not list((root / "stage").iterdir())
            return result
