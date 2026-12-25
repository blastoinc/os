"""Use real Windows resources, Mono and ZIPs, replacing only the large OS disk."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile

import portable_fixture
import preview_fixture

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import compile_setup
import preview
import windows_kit as kit


def installer(case):
    names = ["init", "bin/busybox", "install/usr/bin/blasto-install", "install/usr/bin/blasto-guest",
             "install/usr/lib/blasto-live/guest_report.py", "install/usr/lib/blasto/guest-check",
             preview.TARGET, *sorted(preview.DUAL)]
    native = "install/usr/lib/blasto/windows-action"
    if case == 9:
        names.remove(native)
    if 10 <= case <= 12:
        names.remove("install/usr/lib/blasto-live/windows_" + ("uefi", "disk", "install")[case - 10] + ".py")
    if case == 13:
        names.remove(preview.TARGET)
    if case in (15, 16):
        names.append(preview.TARGET if case == 15 else native)
    if case in (18, 19, 20):
        names.append("install/usr/lib/blasto-live/" +
                     ("products.json", "vibe.deb", "product-test-ca.pem")[case - 18])
    desktop = case == 34
    if desktop:
        names += ["install/usr/bin/blasto-installer", "install/usr/local/share/applications/blasto-guest.desktop"]
    owner = preview_fixture.owner_files(desktop)
    if case == 33:
        del owner[1]
    if case == 34:
        owner.pop()
    if case == 35:
        owner.append(preview_fixture.owner_files(True)[-1])
    preview.check_initrd(names + owner, "desktop" if desktop else "core", windows=True,
                         kind=b"blank\n" if case == 14 else b"windows\n")
    return 1


def resource(root, arch, case):
    file = root / f"blasto-core-{arch}.iso"
    file.write_bytes(b"adjacent ISO fixture")
    expected = kit.binding(arch, "core", preview.digest(file))
    record = root / "media"
    record.write_bytes(expected)
    app = compile_setup.wizard(root, None if case == 24 else record)
    check = compile_setup.verifier(root)
    if case == 22:
        file.write_bytes(b"different ISO fixture")
    if case == 23:
        file.rename(root / "other.iso")
    if case == 25:
        expected = expected.replace(b"core", b"desktop")
    if case == 26:
        other = b"amd64" if arch == "arm64" else b"arm64"
        expected = expected.replace(arch.encode(), other)
    try:
        kit.readback(check, app, expected)
    except subprocess.CalledProcessError as error:
        if error.returncode != 1 or case not in (22, 23, 24):
            raise
        return 0
    return 2


def archive(root, arch, case):
    profile = "desktop" if case == 1 else "core"
    guest = root / (arch if profile == "core" else f"desktop-{arch}")
    guest.mkdir()
    (guest / "vm.lock").touch()
    name = f"blasto-{profile}-{arch}.iso"
    image = portable_fixture.stage(root / f"dual-{profile}-{arch}", name)
    output = root / "windows-kits" / (image.stem + "-windows.zip")
    if case == 2:
        image.write_bytes(b"different")
    if case in (4, 5):
        output.parent.mkdir()
        if case == 4:
            output.write_bytes(b"existing")
        else:
            output.symlink_to(root / "unexpected")
    if case == 6:
        source = root / "neighbor"
        image.rename(source)
        image.symlink_to(source)

    def inspection(original, dest, iso, cpu, edition, kernel, temp, *, windows):
        assert windows and original == guest and (cpu, edition) == (arch, profile)
        assert iso.name == name and iso.read_bytes() == image.read_bytes()
        if case == 3:
            raise ValueError("Inspection refused")
        portable_fixture.fixtures(dest)
        if case == 7:
            (dest / "other.exe").write_bytes(b"unexpected program")

    finish = preview.finish

    def record(dest, *args, **kwargs):
        if case == 8:
            (dest / "BlastoSetup.exe").write_bytes(b"modified")
        return finish(dest, *args, **kwargs)

    write = preview.portable.write

    def package(dest, *args, **kwargs):
        if case == 27:
            (dest / "BlastoSetup.exe").unlink()
        return write(dest, *args, **kwargs)

    with patch.object(preview, "OUT", root), patch.object(preview, "verify", return_value="1"), \
            patch.object(preview, "inspect", inspection), patch.object(preview, "finish", record), \
            patch.object(preview.portable, "write", package):
        try:
            saved, checksum, exe = kit.build(arch, profile)
        except ValueError:
            if case == 4:
                assert output.read_bytes() == b"existing"
            elif case == 5:
                assert output.is_symlink() and not (root / "unexpected").exists()
            else:
                assert not list(output.parent.iterdir())
            raise
        assert saved == output and checksum == preview.digest(image)
        with zipfile.ZipFile(saved) as zipped:
            zipped.extractall(root / "staged")
        folder = root / "staged" / output.stem
        app = folder / "BlastoSetup.exe"
        info = (folder / "README.txt").read_text()
        assert "UNSIGNED DEVELOPMENT BUILD" in info and name in info and checksum in info
        assert preview.digest(app) == exe
        kit.readback(compile_setup.verifier(root), app, kit.binding(arch, profile, checksum))
        subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=folder, check=True)
        return 3


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        try:
            if case >= 36:
                change = ("mode", "autostart", "foreign")[case - 36]
                return preview_fixture.staged(arch, "core" if case == 36 else "desktop", windows=True, change=change)
            if case in (31, 32):
                return preview_fixture.staged(arch, "desktop" if case == 32 else "core", windows=True)
            if 9 <= case <= 20 or case >= 33:
                return installer(case)
            if 21 <= case <= 26:
                return resource(root, arch, case)
            if case == 28:
                kit.binding(arch, "desktop", "A" * 64)
                return 2
            if case in (29, 30):
                # Use a copy with no dependent scripts. Never start a real build.
                (root / "scripts").mkdir()
                script = root / "scripts/build-iso"
                shutil.copyfile(ROOT / "scripts/build-iso", script)
                flag = "BLASTO_PRODUCT_URL" if case == 29 else "BLASTO_INCLUDE_DOCKER"
                result = subprocess.run(["bash", script, arch, "desktop", "--windows-kit"],
                                        env={"PATH": os.environ["PATH"], flag: "1"},
                                        capture_output=True, timeout=10)
                return 4 if result.returncode == 2 and not (root / "out").exists() else 0
            return archive(root, arch, case)
        except ValueError:
            return 0
