"""Exercise EFI setup and repair using regular files in a private directory."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kernel_fixture import folder, system_file, write
import bootmenu
import checkpoints

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "installer"), str(ROOT / "apps")]
import efi

OUTCOMES = ("confirm-efi", "add-loader", "cancelled", "refused", "keep-existing",
            "wrong-cpu", "wrong-menu", "wrong-disk", "unexpected-files")


def measure(arch, run, scenario):
    other = "arm64" if arch == "amd64" else "amd64"
    loader, foreign = efi.EFI[arch][1], efi.EFI[other][1]
    uuid, fat = "550e8400-e29b-41d4-a716-446655440000", "CAFE-1234"
    kernel, prior = "6.12.100+deb13-" + arch, "6.12.99+deb13-" + arch
    layout, consent = "paired-offline", "matched"
    with TemporaryDirectory() as temp, patch.object(efi, "regular", system_file), \
            patch.object(efi, "directory", folder), patch.object(checkpoints, "directory", folder), \
            patch.object(checkpoints, "regular", system_file):
        root, esp = Path(temp) / "system", Path(temp) / "esp"
        tree = esp / "EFI/BOOT"
        tree.mkdir(parents=True)
        target = tree / loader
        if scenario in (25, 26, 27):
            source = Path(temp) / "source"
            if scenario != 27:
                write(source, "complete")
            if scenario == 26:
                write(target, "preserve")
            try:
                efi.publish(source, target)
            except FileExistsError:
                assert target.read_text() == "preserve" and list(tree.iterdir()) == [target]
                return 11
            except FileNotFoundError:
                assert not list(tree.iterdir())
                return 12
            assert target.read_text() == "complete" and list(tree.iterdir()) == [target]
            return 10

        write(root / "etc/blasto-root", (uuid if scenario != 18 else "other") + "\n")
        mount = f"UUID={fat} /boot/efi vfat umask=0077 0 2\n"
        write(root / "etc/fstab", mount * (2 if scenario == 17 else 1))
        write(root / "var/lib/dpkg/status", "Package: fixture\n")
        for name in (kernel, prior):
            write(root / f"boot/vmlinuz-{name}", "kernel")
            write(root / f"boot/initrd.img-{name}", "initrd")
            write(root / f"usr/lib/modules/{name}/modules.dep", "modules")
        menu = bootmenu.render(uuid, arch, [kernel, prior], desktop=scenario >= 32)
        if scenario == 33:
            menu = menu.replace(" nomodeset", "")
        elif scenario == 34:
            menu = menu.replace("menu v2", "menu v9")
        elif scenario == 35:
            menu = menu.replace("menu v2", "menu v1")
        elif scenario == 36:
            (root / f"boot/initrd.img-{kernel}").unlink()
        if scenario == 20:
            menu += "extra\n"
        write(root / "boot/blasto.cfg", menu)
        if scenario in (0, 4):
            consent = "inspect"
        elif scenario == 2:
            consent = "cancel"
        elif scenario == 3:
            consent = "mismatch"
        elif scenario == 8:
            layout = "unverified"
        if scenario in (4, 5):
            write(target, "unknown")
        elif scenario == 9:
            write(esp / "EFI/Vendor/loader.efi", "keep")
        elif scenario == 10:
            write(tree / "blasto-unfinished", "partial")
        elif scenario == 11:
            tree.rename(tree.with_name("unexpected"))
        elif scenario == 12:
            write(tree / foreign, "keep")
        elif scenario == 13:
            target.mkdir()
        elif scenario == 14:
            tree.rmdir()
            tree.parent.rmdir()
        elif scenario == 15:
            target.symlink_to(root / "etc/fstab")
        elif scenario == 16:
            fat = "CAFE-4321"
        elif scenario == 19:
            fat = "INVALID"
        elif scenario == 21:
            (root / f"boot/vmlinuz-{kernel}").unlink()
        elif scenario == 22:
            (root / f"boot/initrd.img-{kernel}").unlink()
        elif scenario == 23:
            write(root / f"usr/lib/modules/{kernel}/modules.dep", "")
        elif scenario == 24:
            (root / "boot/blasto.cfg").chmod(0o666)
        elif scenario == 28:
            write(esp / "unknown.txt", "keep")
        elif scenario == 29:
            tree.rmdir()
        elif scenario == 30:
            fat = fat.lower()
        elif scenario == 31:
            (root / f"boot/vmlinuz-{prior}").unlink()
        try:
            menu_arch = efi.menu_arch(root, uuid, fat)
        except (checkpoints.Refused, FileNotFoundError):
            return 9
        machine = {6: "other", 7: other}.get(scenario, arch)
        status = efi.state(esp, loader)
        return OUTCOMES.index(run("efi-action", machine, menu_arch, layout, status, consent))
