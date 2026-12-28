"""Check the real staged installer with a small in-memory live boot fixture."""
from functools import lru_cache
import hashlib
from pathlib import Path
import shutil
import stat
from tempfile import TemporaryDirectory
from unittest.mock import patch

import boot_inputs_fixture as boot
import installer_files as review


@lru_cache(maxsize=8)
def staged(cpu, profile, windows):
    return review.stage(cpu, profile, windows=windows)


def write_stage(tree, cpu, profile, *, windows=False):
    for name in (".", "bin", "dev", "proc", "sys", "run", "newroot", "modules"):
        (tree / name).mkdir(exist_ok=True)
        (tree / name).chmod(0o700)
    (tree / "modules/load").chmod(0o600)
    for name, (mode, payload) in staged(cpu, profile, windows).items():
        target = tree / name
        if stat.S_ISDIR(mode):
            target.mkdir(exist_ok=True)
        else:
            target.write_bytes(payload)
        target.chmod(stat.S_IMODE(mode))


class TestMedia:
    def __init__(self, cpu, case):
        self.cpu = cpu
        self.case = case
        self.profile = "desktop" if case in (1, 16, 17, 18, 19) else "core"

    def prepare(self, tree):
        case = self.case
        write_stage(tree, self.cpu, self.profile)
        live = tree / "install/usr/lib/blasto-live"
        command = tree / "install/usr/bin/blasto-install"
        owner = live / "installed"
        if case == 2:
            command.write_bytes(b"changed")
        elif case == 3:
            (tree / "install/etc/sudoers.d/blasto-live").chmod(0o640)
        elif case == 4:
            (live / "target-kind").write_bytes(b"windows\n")
        elif case == 5:
            (live / "additional").write_bytes(b"unexpected")
        elif case == 6:
            command.unlink()
        elif case == 7:
            command.unlink()
            command.symlink_to("blasto-guest")
        elif case == 8:
            (tree / "install/usr/lib/blasto/guest-check").write_bytes(b"older")
        elif case == 9:
            live.chmod(0o777)
        elif case == 10:
            (tree / "unplanned").mkdir()
        elif case == 11:
            (tree / "bin/busybox").chmod(0o777)
        elif case == 12:
            (tree / "modules/virtio_blk.ko").chmod(0o640)
        elif case == 13:
            (tree / "modules/load").chmod(0o700)
        elif case == 14:
            (tree / "newroot").rmdir()
        elif case == 15:
            (tree / "bin").chmod(0o777)
        elif case == 16:
            (live / "layout.py").unlink()
        elif case == 17:
            (owner / "etc/xdg/autostart/blasto-welcome.desktop").write_bytes(b"different")
        elif case == 18:
            (live / "blasto-products").chmod(0o644)
        elif case == 19:
            (tree / "install/usr/bin/blasto-installer").write_bytes(b"wrong")
        elif case == 20:
            (owner / "usr/lib/blasto/snapshot").write_bytes(b"previous")
        elif case == 21:
            (owner / "etc/apt/apt.conf.d/10blasto-checkpoint").unlink()
        elif case == 22:
            (live / "action").chmod(0o4755)
        elif case == 23:
            (tree / "init").chmod(0o775)
        elif case == 24:
            (tree / "stack-installer.deb").write_bytes(b"extra")
        elif case == 25:
            (live / "credential").write_bytes(b"")
        elif case == 26:
            (tree / "run").rmdir()
            (tree / "run").symlink_to("bin")
        elif case == 27:
            (live / "owner.py").unlink()
            (live / "owner.py").mkdir()

    def report(self, result):
        entries = staged(self.cpu, self.profile, False)
        files = result["files"]
        assert result["entries"] == len(entries) and result["native_paths"] == 15
        assert set(files) == {k for k, (mode, _) in entries.items() if stat.S_ISREG(mode)}
        assert files["install/etc/sudoers.d/blasto-live"]["mode"] == "0440"
        assert files["install/usr/bin/blasto-install"]["mode"] == "0755"
        program = review.ROOT / "out" / f"install-action-{self.cpu}"
        assert files["install/usr/lib/blasto/install-action"]["sha256"] == hashlib.sha256(program.read_bytes()).hexdigest()
        assert ("install/usr/bin/blasto-installer" in files) == (self.profile == "desktop")


def native(cpu, case, root):
    temporary = root / "out"
    temporary.mkdir()
    name = f"common-app-{cpu}"
    for original in (review.ROOT / "out").glob("*-" + cpu):
        if original.is_file() and original.name.split("-" + cpu)[0] in set(review.NATIVE) | {"common-app", "transaction"}:
            shutil.copyfile(original, temporary / original.name)
    program = temporary / name
    if case == 28:
        program.unlink()
    elif case == 29:
        program.write_bytes(b"short")
    elif case == 30:
        program.unlink()
        program.symlink_to(review.ROOT / "out" / name)
    elif case == 31:
        program.write_bytes(b"not a program" * 10)
    elif case == 32:
        other = "amd64" if cpu == "arm64" else "arm64"
        shutil.copyfile(review.ROOT / "out" / f"common-app-{other}", program)
    with patch.object(review, "ROOT", root):
        try:
            return int(len(review.programs("i386" if case == 33 else cpu)) == 15)
        except ValueError:
            return 0


def measure(cpu, case):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp).resolve()
        if case >= 28:
            return native(cpu, case, directory)
        media = TestMedia(cpu, case)
        return int(boot.run(directory, cpu, int(media.profile == "desktop"), installer=media) > 0)
