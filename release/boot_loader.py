"""Reproduce the live UEFI application using the indexed Debian package and standard live configuration."""
from pathlib import Path
import re
import tempfile

import inventory as inv
from inventory import require
import preview

MODULES = "normal linux iso9660 search search_fs_file part_gpt part_msdos"


def config_bytes(cpu, profile, *, windows=False):
    """Reconstruct the expected live script independently, including the media type."""
    require(cpu in ("amd64", "arm64") and profile in ("core", "desktop") and type(windows) is bool,
            "Unknown live image")
    port = "ttyS0" if cpu == "amd64" else "ttyAMA0"
    linux = f"linux /blasto/vmlinuz console=tty0 console={port},115200 systemd.gpt_auto=0"
    initrd = "initrd /blasto/initrd"
    lines = ["search --no-floppy --file --set=root /blasto/system.squashfs"]
    if profile == "desktop" and not windows:
        lines.extend(("set default=0", "set timeout_style=menu", "set timeout=5"))
        for label, flags in (("", ""), (" (basic graphics)", " nomodeset")):
            lines.extend(("menuentry 'Try or install Blasto OS Desktop" + label + "' {",
                          "    " + linux + flags, "    " + initrd, "}"))
    else:
        lines.extend((f'echo "Starting Blasto OS {profile} ({cpu}) in a temporary session"', linux, initrd, "boot"))
    return ("\n".join(lines) + "\n").encode("ascii")


def rebuild(archive, cpu, profile, package, digest, *, windows=False):
    platform = {"amd64": "x86_64-efi", "arm64": "arm64-efi"}[cpu]
    name = preview.EFI[cpu][0]
    require(profile in ("core", "desktop") and package.arch == cpu and
            package.name == f"grub-efi-{cpu}-bin", "Expected the matching Debian GRUB package")
    config = config_bytes(cpu, profile, windows=windows)
    version = re.fullmatch(rb"grub-mkstandalone \(GRUB\) ([0-9][a-zA-Z0-9.+:~_-]*)\n",
                           inv.capture("grub-mkstandalone", "--version"))
    require(version, "Cannot identify the GRUB builder")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        # Extract the authenticated package in a new directory. Do not install
        # it or run programs from the package or the ISO on the build host.
        inv.capture("dpkg-deb", "-x", archive, root / "debian")
        modules = root / "debian/usr/lib/grub" / platform
        require(modules.resolve() == modules and modules.is_dir() and
                all(p.is_file() and not p.is_symlink() for p in modules.iterdir()),
                "Expected regular files in the GRUB module directory")
        for entry in ("kernel.img", "normal.mod", "linux.mod"):
            require((modules / entry).is_file(), "Missing GRUB input " + entry)
        script = root / "grub.cfg"
        script.write_bytes(config)
        target = root / name
        inv.capture("grub-mkstandalone", f"--directory={modules}", "-O", platform,
                    "--locales=", "--fonts=", "--themes=", f"--modules={MODULES}",
                    "-o", target, f"boot/grub/grub.cfg={script}")
        require(target.is_file() and not target.is_symlink() and target.stat().st_size <= 16 * 1024**2,
                "Expected one UEFI executable")
        data = target.read_bytes()
        preview.check_loader(data, cpu)

    return data, {"file": "EFI/BOOT/" + name, "bytes": len(data), "sha256": inv.sha(data),
                  "config_sha256": inv.sha(config), "package": package.name, "version": package.version,
                  "deb_sha256": digest, "grub_mkstandalone": version[1].decode("ascii")}
