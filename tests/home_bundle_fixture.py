"""Measure package staging using synthetic index records and real data-only Debian archives."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vm"))
import home_bundle as bundle


def example(work, source, arch, case):
    other = "arm64" if arch == "amd64" else "amd64"
    rows, versions = [], {}
    for i, name in enumerate(("cryptsetup-bin", "libcryptsetup12", "systemd-cryptsetup")):
        version = "257.1-1~deb13u1" if i == 2 else ("2.7-1" if case == 20 else "2:2.7-1")
        filename = f"{name}_{version.split(':')[-1]}_{arch}.deb"
        label, cpu = name, arch
        if i == 1:
            if case == 12:
                label = "other-package"
            if case == 13:
                cpu = other
            if case == 14:
                version = "2:2.7-2"
            if case == 15:
                version = "3:2.7-1"
        tree = work / name
        (tree / "DEBIAN").mkdir(parents=True)
        (tree / "DEBIAN").chmod(0o755)
        (tree / "DEBIAN/control").write_text(
            f"Package: {label}\nVersion: {version}\nArchitecture: {cpu}\nInstalled-Size: 1\n"
            "Maintainer: Test <example@example.invalid>\nDescription: Test data only\n")
        (tree / "sample").write_text(name)
        file = source / filename
        subprocess.run(["dpkg-deb", "-Znone", "--root-owner-group", "--build", tree, file],
                       check=True, stdout=subprocess.DEVNULL, timeout=20)
        if case == 11 and i == 1:
            file.write_bytes(file.read_bytes()[:-1024])
        checksum = sha256(file.read_bytes()).hexdigest()
        rows.append((checksum, filename, bundle.package_path(name, arch, filename, bundle.POOLS)))
        versions[name] = version
    return rows, versions


def exercise(arch, case):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source, target = root / "cache", root / "packages"
        source.mkdir()
        rows, versions = example(root, source, arch, case)
        digest, filename, remote = rows[-1]
        file = source / filename
        if case == 1:
            (source / "unrelated.deb").write_bytes(b"ignored")
        elif case == 2:
            arch = "i386"
        elif case == 3:
            rows.pop()
        elif case == 4:
            rows.append(rows[-1])
        elif case == 5:
            rows[-1] = (digest, filename, "pool/main/other/" + filename)
        elif case == 6:
            wrong = filename.split("_")[0] + "_257.1-1~deb13u1_i386.deb"
            rows[-1] = (digest, wrong, remote.replace(filename, wrong))
            file.rename(source / wrong)
        elif case == 7:
            rows.append((digest, f"other_1_{arch}.deb", "other"))
        elif case == 8:
            file.unlink()
        elif case == 9:
            file.write_bytes(file.read_bytes() + b"changed")
        elif case == 10:
            file.symlink_to(file.rename(root / "alternate"))
        elif case == 16:
            target.mkdir()
            (target / "keep").write_text("keep")
        elif case == 17:
            target.symlink_to(root / "missing")
        elif case == 18:
            source.symlink_to(source.rename(root / "other"), target_is_directory=True)
        elif case == 21:
            rows[-1] = (digest[:63], filename, remote)
        copy = shutil.copyfile

        def copied(src, dest):
            copy(src, dest)
            if case == 22:
                dest.write_bytes(b"broken copy")

        def approved(cpu, pools):
            if case == 19:
                raise ValueError("Index not authenticated")
            return rows

        with patch.object(bundle.optional, "approved", side_effect=approved), \
                patch.object(bundle.shutil, "copyfile", side_effect=copied):
            try:
                if case >= 23:
                    assert bundle.verify_cache(arch, source) == versions and not target.exists()
                    if case == 24:
                        file.write_bytes(file.read_bytes() + b"changed")
                    assert bundle.verify_cache(arch, source) == versions and not target.exists()
                result = bundle.stage(arch, source, target)
            except (OSError, ValueError, subprocess.CalledProcessError):
                if case == 16:
                    assert (target / "keep").read_text() == "keep"
                elif case == 17:
                    assert target.is_symlink() and not (root / "missing").exists()
                else:
                    assert not target.exists()
                return 0
        assert result == versions
        assert {p.name for p in target.iterdir()} == {"SHA256SUMS", *(r[1] for r in rows)}
        assert (target / "SHA256SUMS").read_text() == "".join(sorted(
            f"{sha}  {name}\n" for sha, name, _ in rows))
        for sha, name, _ in rows:
            assert sha256((target / name).read_bytes()).hexdigest() == sha
        return 1
