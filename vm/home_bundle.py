"""Prepare the Debian packages for an optional encrypted home without running them."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import optional
from pins import ARCHES, package_path, require
from refresh import digest

POOLS = {"cryptsetup-bin": "c/cryptsetup", "libcryptsetup12": "c/cryptsetup",
         "systemd-cryptsetup": "s/systemd"}


def version(file, name, arch):
    """Debian pool filenames omit an epoch such as the 2 in 2:2.7.5-2."""
    def control(field):
        return subprocess.check_output(["dpkg-deb", "--field", file, field],
                                       stdin=subprocess.DEVNULL, text=True, timeout=30).strip()
    value = control("Version")
    require(control("Package") == name and control("Architecture") == arch and
            re.fullmatch(r"(?:[0-9]+:)?[a-zA-Z0-9.+~-]+", value) and
            file.name == f"{name}_{value.split(':')[-1]}_{arch}.deb",
            "Unexpected Debian package identity")
    subprocess.run(["dpkg-deb", "--contents", file], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=60)
    return value


def stage(arch, source, target):
    """Publish one exact set from a pinned signed index. Ignore unrelated cache entries."""
    require(arch in ARCHES and source.is_dir() and not source.is_symlink(), "Missing home package cache")
    require(not target.exists() and not target.is_symlink(), "Move the previous package set aside")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        pending = Path(tmp) / "packages"
        pending.mkdir()
        rows, versions = [], {}
        for checksum, filename, remote in optional.approved(arch, POOLS):
            name = filename.partition("_")[0]
            require(name not in versions and remote == package_path(name, arch, filename, POOLS)
                    and re.fullmatch("[0-9a-f]{64}", checksum), "Unexpected home package record")
            original = source / filename
            require(original.is_file() and not original.is_symlink(), f"Missing package {name}")
            copy = pending / filename
            shutil.copyfile(original, copy)
            require(digest(copy) == checksum, f"Changed package {name}")
            versions[name] = version(copy, name, arch)
            rows.append(f"{checksum}  {filename}\n")
        require(versions.keys() == POOLS.keys(), "Incomplete home package set")
        require(versions["libcryptsetup12"] == versions["cryptsetup-bin"],
                "Inconsistent cryptsetup versions")
        (pending / "SHA256SUMS").write_text("".join(sorted(rows)), encoding="ascii")
        pending.rename(target)
    return versions


def verify_cache(arch, source):
    """Check reusable ISO inputs without occupying a standalone export destination."""
    with tempfile.TemporaryDirectory() as tmp:
        return stage(arch, source, Path(tmp) / "verified")
