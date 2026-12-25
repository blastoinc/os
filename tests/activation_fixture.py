"""Exercise setup ordering, native checkpoint policy and the real EFI publisher."""
from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from installer_fixture import install, Refused
from kernel_fixture import folder, system_file, write
import bootmenu
import checkpoints
import efi_file


def measure(arch, run, case):
    uuid = "550e8400-e29b-41d4-a716-446655440000"
    kernel = "6.12.100+deb13-" + arch
    events = []
    payload = b"Test loader " + arch.encode()
    with TemporaryDirectory() as name:
        work = Path(name)
        top, esp = work / "system", work / "efi"
        esp.mkdir()
        root = top / "@root"
        status = root / "var/lib/dpkg/status"
        dual = case >= 20
        fat = "A1B2-C3D4" if dual else None
        target = esp / ("EFI/Blasto/chooser.efi" if dual else "EFI/BOOT/" + install.EFI[arch][1])
        snapshot = top / "saved"
        if dual and case != 21:
            write(root / "etc/growroot-disabled", "fixed")
        if dual and case != 22:
            write(snapshot / "etc/growroot-disabled", "fixed")
        if case in (17, 23):
            write(target, "preserve")
        write(root / "etc/blasto-root", uuid + "\n")
        write(root / "etc/fstab", "fixture\n")
        write(status, "installed\n")
        write(root / f"boot/vmlinuz-{kernel}", "linux")
        write(root / f"boot/initrd.img-{kernel}", "initramfs")
        write(root / f"usr/lib/modules/{kernel}/modules.dep", "drivers")

        def menu(path, disk, cpu, op, requested, running):
            assert (path, disk, cpu, op, requested, running) == (root, uuid, arch, "setup", kernel, kernel)
            if case == 1:
                raise Refused("kernel menu")
            write(root / "boot/blasto.cfg", bootmenu.render(uuid, arch, [kernel]))

        def build(output, disk, cpu, *, windows_fat):
            assert output == work / install.EFI[arch][1] and (disk, cpu, windows_fat) == (uuid, arch, fat)
            output.write_bytes(b"" if case == 15 else payload)
            if case == 2:
                raise OSError("loader")

        class Store:
            def __init__(self, path):
                assert path == top
                self.uuid = "other" if case == 3 else uuid

            def create(self, name, reserve):
                assert name == kernel and reserve == 128
                action = run("snapshot", "btrfs-root-v1", "busy" if case == 6 else "consistent",
                             "639" if case == 4 else "640", "63" if case == 5 else "64", str(reserve))
                if action != "create-checkpoint" or case == 7:
                    raise Refused("checkpoint")
                self.files = checkpoints.boot_files(root, name)
                return "first"

            def verify(self, key):
                assert key == "first"
                if case == 8:
                    raise Refused("verification")
                if case == 10:
                    status.write_text("changed")
                events.append("verified")
                return snapshot, {"files": self.files, "kernel": "other" if case == 9 else kernel}

        def flush(*args):
            assert args[:2] == ("sync", "-f")
            if args[2] == top:
                assert events == ["verified"]
                if case == 11:
                    raise OSError("root sync")
                events.append("synced")
            else:
                assert args[2] == esp and target.read_bytes() == payload
                if case == 19:
                    raise OSError("EFI sync")
                events.append("published")

        class View:
            def check(self):
                if case == 12 and events == ["verified", "synced"] or case == 14 and events[-1:] == ["mounted"]:
                    raise Refused("changed device")

        @contextmanager
        def mount(part, path, options):
            assert part == "esp" and path == esp and events == ["verified", "synced"]
            if case == 13:
                raise OSError("mount")
            events.append("mounted")
            yield esp
            events.append("unmounted")

        copy = efi_file.shutil.copyfileobj

        def transfer(src, dest):
            if case == 16:
                dest.write(src.read(2))
            else:
                copy(src, dest)

        with patch.multiple(install, publish=menu, build_loader=build, Store=Store, run=flush, mounted=mount), \
                patch.multiple(checkpoints, regular=system_file, directory=folder), \
                patch.object(efi_file.shutil, "copyfileobj", transfer), \
                patch.object(efi_file.os, "fsync", side_effect=OSError("flush") if case == 18 else os.fsync):
            try:
                key = install.finish(View(), top, work, "esp", uuid, kernel, arch, lambda _: None,
                                     windows_fat=fat)
            except (OSError, Refused, ValueError):
                if case in (21, 22):
                    assert events == ["verified"]
                if case in (12, 14):
                    assert (case == 12 and "mounted" not in events) or (case == 14 and events[-1] == "mounted")
                if not target.exists():
                    assert not any(p.is_file() for p in esp.rglob("*"))
                    return 0
                if target.read_bytes() == b"preserve":
                    return 2
                assert target.read_bytes() == payload
                return 3
            assert events == ["verified", "synced", "mounted", "published", "unmounted"]
            assert key == "first" and list(target.parent.iterdir()) == [target]
            assert target.read_bytes() == payload
            assert not dual or not (esp / "EFI/BOOT").exists()
            return 1
