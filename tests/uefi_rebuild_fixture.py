"""Exercise signed-record handling, package extraction and exact byte comparison on local fixtures."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import boot_inputs_fixture as startup
from boot_inputs_fixture import check, fields, inv, put
from dual_installer_fixture import DualMedia
from preview_fixture import loader


def original(cpu, profile, windows=False):
    # Exercise the exact generator invoked by the checkout. Never execute code from the ISO.
    root = Path(__file__).resolve().parents[1]
    expected = 'python3 -IS live/boot_config.py "$arch" "$profile" "$mode" >"$work/grub.cfg"'
    assert (root / "scripts/iso").read_text().splitlines().count(expected) == 1
    kind = "windows" if windows else "blank"
    return subprocess.check_output([sys.executable, "-IS", root / "live/boot_config.py", cpu, profile, kind],
                                   timeout=10)


class Rebuild:
    def __init__(self, cpu, case):
        self.cpu, self.case = cpu, case
        self.platform = "x86_64-efi" if cpu == "amd64" else "arm64-efi"
        self.profile = "desktop" if case in (1, 23, 24, 26, 27, 28, 29, 30, 32, 33) else "core"
        self.windows = case in (26, 27, 31)
        self.config = original(cpu, self.profile, self.windows)
        self.name = f"grub-efi-{cpu}-bin"
        self.capture = inv.capture
        self.called = False

    def populate(self, root, cache, label, records):
        case = self.case
        if case == 2:
            return
        stage = root / "efi"
        put(stage / "DEBIAN/control", fields(self.name, self.cpu, version="2" if case == 6 else "1").encode())
        (stage / "DEBIAN").chmod(0o755)
        modules = stage / "usr/lib/grub" / self.platform
        put(modules / "kernel.img", b"kernel")
        put(modules / "normal.mod", b"normal")
        if case != 8:
            put(modules / "linux.mod", b"linux")
        if case == 9:
            (modules / "run.mod").symlink_to("linux.mod")
        if case == 10:
            (modules / "other").mkdir()
        if case == 25:
            modules.rename(modules.parent / "elsewhere")
            modules.symlink_to("elsewhere")
        source = root / "grub.deb"
        self.capture("dpkg-deb", "--build", "-Znone", "--root-owner-group", stage, source)
        self.digest = check.preview.digest(source)
        size = source.stat().st_size
        if case == 7:
            source.write_bytes(b"x" * size)
        source.rename(cache / self.digest)
        name = "other" if case == 22 else self.name
        cpu = ("amd64" if self.cpu == "arm64" else "arm64") if case == 5 else self.cpu
        pkg = inv.Package(name, "1", cpu, name, "1")
        pin = {3: "a" * 64, 4: ""}.get(case, self.digest)
        records.entries[label, "uefi", self.name] = cpu, pkg, pin
        records.archives[name, "1", cpu] = pkg, self.digest, size

    def execute(self, program, *args, **kwargs):
        if program != "grub-mkstandalone":
            return self.capture(program, *args, **kwargs)
        if args == ("--version",):
            return b"unknown\n" if self.case == 11 else b"grub-mkstandalone (GRUB) 2.12-1\n"
        assert not self.called
        self.called = True
        target = Path(args[-2])
        assert target.name == check.preview.EFI[self.cpu][0] and not target.exists()
        assert args[0].startswith("--directory=")
        folder = Path(args[0].split("=", 1)[1])
        assert folder == target.parent / "debian/usr/lib/grub" / self.platform
        assert (folder / "linux.mod").read_bytes() == b"linux"
        assert args[1:-2] == ("-O", self.platform, "--locales=", "--fonts=", "--themes=",
                             "--modules=normal linux iso9660 search search_fs_file part_gpt part_msdos", "-o")
        cfg = target.parent / "grub.cfg"
        assert args[-1] == f"boot/grub/grub.cfg={cfg}" and cfg.read_bytes() == self.config
        if self.case == 12:
            return b""
        if self.case == 13:
            target.symlink_to(cfg)
        elif self.case == 20:
            with target.open("xb") as stream:
                stream.truncate(16 * 1024**2 + 1)
        elif self.case == 21:
            target.touch()
        elif self.case == 15:
            target.write_bytes(b"MZ")
        else:
            target.write_bytes(loader(self.cpu, 11 if self.case == 14 else 0) + self.config)
        return b""

    def compare(self, expected):
        assert self.called and expected is not None
        data = loader(self.cpu, 11 if self.case == 16 else 0) + self.config
        if self.case == 17:
            data = data[:260] + b"x" + data[261:]
        if self.case == 18:
            data = data[:-1]
        if self.case == 19:
            data += b"\0"
        if self.case == 23:
            data = loader(self.cpu, 0) + original(self.cpu, "core")
        if self.case == 24:
            assert data.count(b"systemd.gpt_auto=0") == 2
            data = data.replace(b"systemd.gpt_auto=0", b"systemd.gpt_auto=1", 1)
        if self.case in (27, 28):
            data = loader(self.cpu, 0) + original(self.cpu, self.profile, not self.windows)
        if self.case in (29, 30, 32, 33):
            old, new = {29: (b"timeout=5", b"timeout=0"), 30: (b" nomodeset", b""),
                        32: (b"default=0", b"default=1"), 33: (b" nomodeset", b" quiet")}[self.case]
            assert data.count(old) == 1
            data = data.replace(old, new)
        check.preview.check_loader(data, self.cpu, expected=expected)

    def verify(self, details):
        data = loader(self.cpu, 0) + self.config
        assert details == {"file": "EFI/BOOT/" + check.preview.EFI[self.cpu][0],
                           "bytes": len(data), "sha256": inv.sha(data), "config_sha256": inv.sha(self.config),
                           "package": self.name, "version": "1", "deb_sha256": self.digest,
                           "grub_mkstandalone": "2.12-1"}


def measure(arch, case):
    example = Rebuild(arch, case)
    with TemporaryDirectory() as tmp, patch.object(inv, "capture", example.execute):
        edition = int(example.profile == "desktop")
        installer = DualMedia(arch, edition) if example.windows else None
        records = startup.run(Path(tmp).resolve(), arch, edition, loader=example,
                              installer=installer, dual=example.windows)
        return int(records == 4)
