"""Exercise both native hook policies, menu generation and checkpoint digests."""
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "recovery"))
import checkpoints
import bootmenu
from checkpoints import Refused, require


def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


def system_file(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size and info.st_uid == os.geteuid()
            and not info.st_mode & 0o022, "Unusable file")
    return path


def folder(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o022, "Unusable directory")
    return info


def exercise(arch, scenario, *, prefix):
    root_id = "550e8400-e29b-41d4-a716-446655440000"
    new = "6.12.100+deb13-" + arch
    old = "6.12.99+deb13-" + arch
    foreign = "6.12.101+deb13-" + ("arm64" if arch == "amd64" else "amd64")
    policy = (*prefix, ROOT / "out" / f"kernel-action-{arch}")

    def read(*cmd):
        if cmd[0] == "lsinitramfs":
            return cmd[1].read_text()
        return subprocess.check_output(cmd, text=True, timeout=30).strip()

    with TemporaryDirectory() as tmp, patch.object(bootmenu, "regular", system_file), \
            patch.object(bootmenu, "directory", folder), patch.object(bootmenu, "run", read), \
            patch.object(checkpoints, "directory", folder), patch.object(checkpoints, "regular", system_file):
        root = Path(tmp)
        config = root / "boot/blasto.cfg"
        write(root / "etc/fstab", "test\n")
        write(root / "etc/blasto-root", root_id)
        write(root / "var/lib/dpkg/status", "status\n")
        write(root / "usr/lib/blasto/bootmenu.py", "# installed\n")
        for name in (old, new, foreign):
            write(root / "boot" / ("vmlinuz-" + name), name)
            write(root / "boot" / ("initrd.img-" + name),
                  f"usr/lib/modules/{name}/kernel/fs/btrfs/btrfs.ko.zst\n")
            write(root / "usr/lib/modules" / name / "modules.dep", name)
        initial = bootmenu.render(root_id, arch, [old])
        write(config, initial)
        config.chmod(0o644)
        event, requested, running = "postinst", new, old
        image = root / "boot" / ("vmlinuz-" + new)
        initrd = root / "boot" / ("initrd.img-" + new)
        desktop = scenario >= 23
        if desktop:
            write(root / "usr/bin/startlxqt", "# Desktop\n")
            # Existing version 1 menus stay readable even on a Desktop installation.
            assert bootmenu.recorded(initial, root_id, old) == [old]
        if scenario in (0, 23):
            image.unlink()
            event, requested = "setup", old
        elif scenario in (2, 25):
            event = "initrd"
        elif scenario in (3, 27):
            initrd.unlink()
        elif scenario == 4:
            initrd.write_text("no matching Btrfs support")
        elif scenario == 5:
            initrd.write_text(initrd.read_text().replace(new, old))
        elif scenario == 6:
            (root / "usr/lib/modules" / new / "modules.dep").write_text("")
        elif scenario == 7:
            image.unlink()
            image.symlink_to("vmlinuz-" + old)
        elif scenario == 8:
            image.chmod(0o666)
        elif scenario == 9:
            (root / "boot" / ("vmlinuz-" + old)).unlink()
        elif scenario == 10:
            event, requested = "prerm", old
        elif scenario in (11, 12, 26):
            running = new
            event, requested = ("prerm" if scenario == 11 else "postrm"), old
            if scenario == 12:
                (root / "boot" / ("vmlinuz-" + old)).unlink()
        elif scenario == 13:
            requested = foreign
        elif scenario == 14:
            requested = "6.12 invalid-" + arch
        elif scenario == 15:
            event = "unknown"
        elif scenario == 16:
            running, requested = new, old
        elif scenario == 17:
            image.unlink()
            (root / "boot" / ("vmlinuz-" + old)).unlink()
        elif scenario == 22:
            event = "postrm"
            requested = old

        def publish():
            return bootmenu.publish(root, root_id, arch, event, requested, running, policy=policy)

        try:
            if scenario == 18:
                with patch.object(bootmenu.os, "replace", side_effect=OSError("Full disk")):
                    publish()
            names = publish()
        except (Refused, OSError) as error:
            if isinstance(error, OSError) and (scenario != 18 or str(error) != "Full disk"):
                raise
            assert config.read_text() == initial and not list(config.parent.glob(".blasto-*"))
            return 0
        assert names == bootmenu.recorded(config.read_text(), root_id, running)
        assert foreign not in config.read_text() and stat.S_IMODE(config.stat().st_mode) == 0o644
        original = config.stat().st_ino
        assert publish() == names and config.stat().st_ino == original
        before = checkpoints.boot_files(root, running)
        for name in names:
            assert f"boot/initrd.img-{name}" in before and f"boot/vmlinuz-{name}" in before
        program = config.read_text()
        normal = bootmenu.render(root_id, arch, names)
        if desktop:
            assert program.startswith("# Blasto kernel menu v2 " + arch + "\n")
            assert program.splitlines()[1:4] == ["set default=0", "set timeout_style=menu", "set timeout=4"]
            # Check every ordinary entry before the extra entry. The latter must reuse the default pair.
            lines = program.splitlines()
            assert lines[1:-4] == normal.splitlines()[1:] and program.count("nomodeset") == 1
            assert lines[-4:] == [f"menuentry 'Blasto OS  |  Basic graphics  |  Linux {names[0]}' {{",
                                  lines[6] + " nomodeset", lines[7], "}"]
            if scenario >= 28:
                other = names[1]
                without = "\n".join(lines[:-4]) + "\n"
                last = "\n".join(lines[-4:]) + "\n"
                altered = (
                    program.replace("menu v2", "menu v1"),
                    program.replace("menu v2", "menu v3"),
                    program.replace(" nomodeset", ""),
                    program + last,
                    without + last.replace(names[0], other),
                    without + last.replace("initrd.img-" + names[0], "initrd.img-" + other),
                    program.replace("systemd.gpt_auto=0", "systemd.gpt_auto=0 nomodeset", 1),
                    program.replace("set default=0", "set default=2"),
                    without + last.replace(root_id, "00000000-1111-2222-3333-444444444444"),
                    without,
                    program.replace(" nomodeset", " nomodeset quiet"),
                    program.replace("Basic graphics", "Default"),
                )[scenario - 28]
                assert altered != program
                config.write_text(altered)
                try:
                    checkpoints.boot_files(root, running)
                except Refused:
                    return 4
                raise AssertionError("Changed Desktop entry accepted")
        else:
            assert program == normal and program.startswith("# Blasto kernel menu v1 " + arch + "\n")
            assert "nomodeset" not in program and program.count("menuentry ") == len(names)
        if scenario in (19, 20, 21):
            if scenario == 19:
                initrd.write_text(secrets.token_hex(16))
            elif scenario == 20:
                config.write_text(config.read_text().replace("set default=0", "set default=1"))
            else:
                (root / "etc/blasto-root").write_text("unknown")
            try:
                after = checkpoints.boot_files(root, running)
            except Refused:
                return 4
            assert before != after
            return 4
        if names == [old]:
            return 1
        if names == [new, old]:
            return 2
        if names == [new]:
            return 3
        raise AssertionError(names)
