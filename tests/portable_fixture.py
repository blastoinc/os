"""Check the portable preview using real files, archive operations and digests."""
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import preview
import portable


def stage(folder, name):
    folder.mkdir()
    (folder / "vm.lock").touch()
    iso = folder / name
    iso.write_bytes(b"placeholder for the private test ISO")
    expected = preview.digest(iso)
    (folder / (name + ".sha256")).write_text(f"{expected}  {name}\n")
    return iso


def fixtures(folder):
    for name in portable.DOCUMENTS:
        if name.startswith("inventory/") or name == "packages.tsv":
            file = folder / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"inventory data\n")
    data = b"package notice\n"
    notice = folder / "inventory/notices" / (hashlib.sha256(data).hexdigest() + ".txt")
    notice.parent.mkdir()
    notice.write_bytes(data)
    return notice


def changed(path, hashes, case):
    notice, = (path / "inventory/notices").iterdir()
    if case == 7:
        file = path / "inventory/summary.json"
        file.unlink()
        file.symlink_to("binary-packages.tsv")
    if case == 8:
        os.link(notice, path.parent / "extra")
    if case == 9:
        notice.unlink()
    if case == 10:
        name = "inventory/notices/" + "f" * 64 + ".txt"
        hashes[name] = hashes.pop(notice.relative_to(path).as_posix())
        notice.rename(path / name)
    if case in (11, 12, 13):
        (path / {11: "LICENSE", 12: "packages.tsv", 13: "inventory/linked-sources.tsv"}[case]).unlink()
    if case in (14, 15):
        file, = path.glob("*.iso")
        if case == 14:
            file.unlink()
        else:
            file.write_text("changed after inspection")
    if case in (16, 17):
        (path / ("SHA256SUMS" if case == 16 else "NOTICE")).write_text("changed" if case == 16 else "")
    if case == 38:
        hashes["SHA256SUMS"] = "b" * 64
    return hashes


def damage(candidate, case):
    if case == 22:
        candidate.write_bytes(b"invalid zip")
        return
    with zipfile.ZipFile(candidate) as archive:
        data = [(entry, archive.read(entry)) for entry in archive.infolist()]
    with zipfile.ZipFile(candidate, "w") as archive, warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        for entry, content in data:
            if entry.filename.endswith(".iso"):
                if case == 23:
                    content = b"other"
                if case == 26:
                    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                if case == 27:
                    entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, content)
        if case == 24:
            archive.writestr("../outside", b"extra")
        if case == 25:
            archive.writestr(data[0][0].filename, b"again")


def measure(root, arch, run, case):
    profile = "desktop" if case in (1, 2, 19, 29) else "core"
    name = run("download", "installer", arch, profile)
    folder = root / (arch if profile == "core" else f"desktop-{arch}")
    iso = stage(folder, name)
    if case == 2:
        iso.write_bytes(b"changed")
    if case == 30:
        arch = "i386"
    if case == 39:
        from preview_fixture import installer
        installer(39)
        return 1
    prefix = Path(name).stem + "-preview"
    dest = root / "previews" / (prefix + ".zip")
    if case in (19, 20):
        dest.parent.mkdir()
        if case == 19:
            dest.write_bytes(b"existing")
        else:
            dest.symlink_to(root / "other")
    finish, check, write = preview.finish, portable.check, portable.write

    def inspect(original, path, *args):
        fixtures(path)
        if case == 37:
            raise ValueError("Media audit failed")
        if case in (3, 4, 6, 18, 31):
            extra = {3: "extra", 4: "inventory/session.log", 6: "blasto-desktop-amd64.iso",
                     18: "license", 31: "test:log"}[case]
            (path / extra).write_bytes(b"unwanted")
        if case == 5:
            (path / "empty").mkdir()

    def complete(path, *args):
        return changed(path, finish(path, *args), case)

    def readback(candidate, *args):
        if case == 21:
            dest.write_bytes(b"existing")
        if 22 <= case <= 27:
            damage(candidate, case)
        check(candidate, *args)

    def publish(path, image, hashes, target):
        if case == 32:
            target = target.with_name("other.zip")
        if case == 29 and hasattr(publish, "first"):
            for file in path.rglob("*"):
                os.utime(file, (1000000000, 1000000000))
        publish.first = True
        write(path, image, hashes, target)

    with patch.object(preview, "OUT", root), patch.object(preview, "verify", return_value="1"), \
            patch.object(preview, "inspect", inspect), patch.object(preview, "finish", complete), \
            patch.object(portable, "check", readback), patch.object(portable, "write", publish):
        try:
            result, checksum = preview.build(arch, profile, as_zip=case != 28)
        except (ValueError, OSError):
            if case in (19, 21):
                assert dest.read_bytes() == b"existing"
            elif case == 20:
                assert dest.is_symlink() and not (root / "other").exists()
            elif dest.parent.exists():
                assert not list(dest.parent.iterdir())
            raise
        assert checksum == preview.digest(iso)
        if case == 28:
            assert result.is_dir() and not dest.exists() and (result / name).read_bytes() == iso.read_bytes()
            return 2
        assert dest == result and list(dest.parent.iterdir()) == [dest]
        if case == 29:
            first = dest.read_bytes()
            dest.unlink()
            preview.build(arch, profile, as_zip=True)
            assert dest.read_bytes() == first
            return 3
    with zipfile.ZipFile(dest) as archive:
        assert archive.testzip() is None and all(n.startswith(prefix + "/") for n in archive.namelist())
        assert archive.getinfo(prefix + "/" + name).compress_type == zipfile.ZIP_STORED
        assert archive.read(prefix + "/" + name) == iso.read_bytes()
        assert checksum.encode() in archive.read(prefix + "/README.txt")
        archive.extractall(root / "unpacked")
    subprocess.run(["sha256sum", "--check", "--quiet", "SHA256SUMS"], check=True, cwd=root / "unpacked" / prefix)
    return 1


def build_options(root, arch, case):
    # Never execute the real build commands in an argument validation test.
    scripts = root / "scripts"
    scripts.mkdir()
    command = scripts / "build-iso"
    shutil.copyfile(ROOT / "scripts/build-iso", command)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BLASTO_")}
    if case == 33:
        env["BLASTO_PRODUCT_URL"] = "https://example.invalid"
    if case == 40:
        env["BLASTO_INCLUDE_ENCRYPTION"] = "1"
    if case == 34:
        env["BLASTO_INCLUDE_DOCKER"] = "1"
    args = {35: ["--other"], 36: ["--preview-zip", "--other"]}.get(case, ["--preview-zip"])
    result = subprocess.run(["bash", command, arch, "desktop", *args], env=env, capture_output=True, timeout=10)
    assert result.returncode == 2 and not (root / "out").exists()
    return 4


def exercise(arch, run, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if 33 <= case <= 36 or case == 40:
            return build_options(root, arch, case)
        try:
            return measure(root, arch, run, case)
        except (ValueError, OSError):
            return 0
