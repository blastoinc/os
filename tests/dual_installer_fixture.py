"""Compare dedicated dual-boot payloads using only disposable archives."""
import hashlib
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest.mock import patch

import boot_inputs_fixture as boot
import installer_files as review
from installer_files_fixture import write_stage


class DualMedia:
    def __init__(self, cpu, case):
        self.cpu = cpu
        self.case = case
        self.profile = "desktop" if case in (1, 3, 9, 12, 16, 17, 20) else "core"

    def prepare(self, tree):
        case = self.case
        write_stage(tree, self.cpu, self.profile, windows=case != 2)
        lib = tree / "install/usr/lib"
        live = lib / "blasto-live"
        native = lib / "blasto/windows-action"
        other = "arm64" if self.cpu == "amd64" else "amd64"
        if case == 4:
            (live / "target-kind").write_bytes(b"blank\n")
        elif case == 5:
            (live / "target-kind").unlink()
        elif case == 6:
            native.write_bytes(b"changed")
        elif case == 7:
            native.unlink()
        elif case == 8:
            native.chmod(0o644)
        elif case in (9, 10, 11):
            (live / ("windows_disk.py", "windows_uefi.py", "windows_install.py")[case - 9]).write_bytes(b"earlier")
        elif case == 12:
            source = review.ROOT / "installer/blasto-installer.desktop"
            (tree / "install/usr/local/share/applications/blasto-installer.desktop").write_bytes(source.read_bytes())
        elif case == 13:
            (tree / "BlastoSetup.exe").write_bytes(b"extra")
        elif case == 14:
            (tree / "install/usr/bin/blasto-installer").write_bytes(b"desktop")
        elif case == 15:
            (tree / "install/usr/bin/blasto-install").write_bytes(b"wrong version")
        elif case == 16:
            path = live / "windows_uefi.py"
            path.unlink()
            path.symlink_to("windows_disk.py")
        elif case == 17:
            (live / "installed/usr/lib/blasto/common-app").unlink()
        elif case == 18:
            shutil.copyfile(review.ROOT / "out" / f"windows-action-{other}", native)
        elif case == 19:
            (tree / "additional").mkdir()
        elif case == 20:
            (live / "target-kind").chmod(0o600)
        elif case == 21:
            (live / "windows_uefi.py").unlink()

    def report(self, result):
        assert result["target"] == "windows" and result["native_paths"] == 16
        files = result["files"]
        for name in ("windows_disk.py", "windows_uefi.py", "windows_install.py"):
            expected = (review.ROOT / "installer" / name).read_bytes()
            entry = files["install/usr/lib/blasto-live/" + name]
            assert entry["sha256"] == hashlib.sha256(expected).hexdigest() and entry["mode"] == "0644"
        image = review.ROOT / "out" / f"windows-action-{self.cpu}"
        tool = files["install/usr/lib/blasto/windows-action"]
        assert tool["sha256"] == hashlib.sha256(image.read_bytes()).hexdigest() and tool["mode"] == "0755"
        assert files["install/usr/lib/blasto-live/target-kind"]["sha256"] == hashlib.sha256(b"windows\n").hexdigest()
        shortcut = "install/usr/local/share/applications/blasto-installer.desktop"
        assert (shortcut in files) == (self.profile == "desktop")
        if shortcut in files:
            expected = (review.ROOT / "installer/blasto-windows.desktop").read_bytes()
            assert files[shortcut]["sha256"] == hashlib.sha256(expected).hexdigest()


def builds(cpu, case, root):
    folder = root / "out"
    folder.mkdir()
    for name in set(review.NATIVE) | {"common-app", "transaction"}:
        program = review.ROOT / "out" / f"{name}-{cpu}"
        shutil.copyfile(program, folder / program.name)
    if case in (22, 25):
        other = "amd64" if cpu == "arm64" else "arm64"
        source = f"windows-action-{other if case == 22 else cpu}"
        shutil.copyfile(review.ROOT / "out" / source, folder / f"windows-action-{cpu}")
    with patch.object(review, "ROOT", root):
        try:
            result = review.programs(cpu, windows=case != 24)
        except ValueError:
            return 0
    return int(len(result) == (15 if case == 24 else 16))


def measure(cpu, case):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp).resolve()
        if case >= 22:
            return builds(cpu, case, directory)
        media = DualMedia(cpu, case)
        return int(boot.run(directory, cpu, int(media.profile == "desktop"), installer=media, dual=case != 3) > 0)
