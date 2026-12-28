"""Exercise setup ordering, native checkpoint policy and the real EFI publisher."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from installer_fixture import install, Refused
from kernel_fixture import folder, system_file, write
import bootmenu
import checkpoints
import debian_efi
import efi_file


def measure(arch, run, case):
    uuid = "550e8400-e29b-41d4-a716-446655440000"
    kernel = "6.12.100+deb13-" + arch
    events = []
    payload = b"Test loader " + arch.encode()
    enrolled = case >= 24
    shim, grub = (name for name, _ in debian_efi.PROGRAMS[arch])
    disk_grub = b"disk program " + arch.encode()
    pins = {arch: ((shim, hashlib.sha256(payload).hexdigest()), (grub, hashlib.sha256(disk_grub).hexdigest()))}
    other = "arm64" if arch == "amd64" else "amd64"
    pair = debian_efi.Pair(other if case == 39 else arch, b"changed" if case == 35 else payload, disk_grub)
    config = (f"search --no-floppy --fs-uuid --set=root {uuid}\nconfigfile /@root/boot/blasto.cfg\n").encode()
    written = []
    with TemporaryDirectory() as name:
        work = Path(name)
        top, esp = work / "system", work / "efi"
        esp.mkdir()
        root = top / "@root"
        status = root / "var/lib/dpkg/status"
        dual = 20 <= case <= 23 or case == 40
        fat = "A1B2-C3D4" if dual else None
        target = esp / ("EFI/Blasto/chooser.efi" if dual else "EFI/BOOT/" + install.EFI[arch][1])
        snapshot = top / "saved"
        if dual and case != 21:
            write(root / "etc/growroot-disabled", "fixed")
        if dual and case != 22:
            write(snapshot / "etc/growroot-disabled", "fixed")
        if case in (17, 23, 34):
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
            assert not enrolled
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
                if action != "create-checkpoint" or case in (7, 25):
                    raise Refused("checkpoint")
                self.files = checkpoints.boot_files(root, name)
                return "first"

            def verify(self, key):
                assert key == "first"
                if case in (8, 26):
                    raise Refused("verification")
                if case in (10, 27):
                    status.write_text("changed")
                events.append("verified")
                return snapshot, {"files": self.files, "kernel": "other" if case == 9 else kernel}

        def flush(*args):
            assert args[:2] == ("sync", "-f")
            if args[2] == top:
                assert events == ["verified"]
                if case in (11, 28):
                    raise OSError("root sync")
                events.append("synced")
            else:
                assert args[2] == esp and target.read_bytes() == payload
                if case in (19, 38):
                    raise OSError("EFI sync")
                events.append("published")

        class View:
            def check(self):
                if (case in (12, 29) and events == ["verified", "synced"] or
                        case == 14 and events[-1:] == ["mounted"] or
                        case == 36 and written == ["grub.cfg"] or case == 37 and written == ["grub.cfg", grub]):
                    raise Refused("changed device")

        @contextmanager
        def mount(part, path, options):
            assert part == "esp" and path == esp and events == ["verified", "synced"]
            if case in (13, 30):
                raise OSError("mount")
            events.append("mounted")
            yield esp
            events.append("unmounted")

        copy = efi_file.shutil.copyfileobj

        def transfer(src, dest):
            if case == 16 or (enrolled and case == 31 + len(written) and case <= 33):
                dest.write(src.read(2))
            else:
                copy(src, dest)

        def copy_entry(src, dst):
            assert events == ["verified", "synced", "mounted"]
            if enrolled:
                assert src.name == dst.name == ("grub.cfg", grub, shim)[len(written)]
                assert dst.parent == target.parent and not target.exists()
            efi_file.publish(src, dst)
            written.append(dst.name)

        def contents():
            return {p.name: p.read_bytes() for p in target.parent.iterdir()}

        with patch.multiple(install, publish=menu, build_loader=build, Store=Store, run=flush, mounted=mount,
                            publish_loader=copy_entry), patch.object(debian_efi, "PROGRAMS", pins), \
                patch.multiple(checkpoints, regular=system_file, directory=folder), \
                patch.object(efi_file.shutil, "copyfileobj", transfer), \
                patch.object(efi_file.os, "fsync", side_effect=OSError("flush") if case == 18 else os.fsync):
            try:
                key = install.finish(View(), top, work, "esp", uuid, kernel, arch, lambda _: None,
                                     windows_fat=fat, pair=pair if enrolled else None)
            except (OSError, Refused, ValueError):
                if case in (21, 22):
                    assert events == ["verified"]
                if case in (12, 14, 29):
                    assert (case in (12, 29) and "mounted" not in events) or (case == 14 and events[-1] == "mounted")
                if case in (32, 33, 36, 37):
                    expected = {"grub.cfg": config}
                    if case in (33, 37):
                        expected[grub] = disk_grub
                    assert list(expected) == written and expected == contents()
                    return 3 + len(written)
                if not target.exists():
                    assert not any(p.is_file() for p in esp.rglob("*"))
                    return 0
                if target.read_bytes() == b"preserve":
                    return 2
                assert target.read_bytes() == payload
                return 3
            assert events == ["verified", "synced", "mounted", "published", "unmounted"]
            if enrolled:
                assert written == ["grub.cfg", grub, shim]
                assert contents() == {"grub.cfg": config, grub: disk_grub, shim: payload}
            else:
                assert list(target.parent.iterdir()) == [target]
            assert key == "first"
            assert target.read_bytes() == payload
            assert not dual or not (esp / "EFI/BOOT").exists()
            return 1
