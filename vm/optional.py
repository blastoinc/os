"""Find optional packages only in the pinned, signed Debian index for one CPU."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import tempfile

from pins import ARCHES, package_path, packages, require
from refresh import digest, get, records, release, verify

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "out/cache"
APP_LIBS = {"libnotify4": "libn/libnotify", "libnss3": "n/nss"}


def approved(arch, pools):
    require(arch in ARCHES, "Unsupported CPU")
    pins = {name: sha for sha, name, _ in packages((ROOT / "vm/sources.sha256").read_text())}
    signed = CACHE / "InRelease"
    require(digest(signed) == pins["InRelease"], "Run scripts/fetch with the reviewed Debian pins")
    with tempfile.TemporaryDirectory() as tmp:
        data = verify(signed, Path(tmp) / "Release")
        _, hashes = release(data, datetime.now(timezone.utc))
    expected = hashes[f"main/binary-{arch}/Packages.xz"]
    require(expected[0] == pins[f"{arch}/Packages.xz"], "Signed and pinned indexes differ")
    found = records(CACHE / arch / "Packages.xz", arch, expected, pools)
    for product in pools:
        sha, local = found[product].split("  ")
        name = Path(local).name
        yield sha, name, package_path(product, arch, name, pools)


def cache(arch, pools, directory):
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        for sha, name, remote in approved(arch, pools):
            file = directory / name
            require(not file.is_symlink(), "Do not redirect a cached package")
            if not file.is_file() or digest(file) != sha:
                copy = get("https://deb.debian.org/debian/" + remote, Path(tmp) / name)
                require(digest(copy) == sha, "Changed Debian package")
                copy.replace(file)
            print(f"Verified {name}")


def runtime(arch, dest):
    """Copy the exact Debian inputs to a new read-only-media staging directory."""
    dest.mkdir()
    with (dest / "SHA256SUMS").open("x") as inventory:
        for sha, name, _ in approved(arch, APP_LIBS):
            file = CACHE / ("app-runtime-" + arch) / name
            require(file.is_file() and not file.is_symlink(), "Run scripts/cache-app-runtime first")
            shutil.copyfile(file, dest / name)
            require(digest(dest / name) == sha, "Cached library changed")
            inventory.write(f"{sha}  {name}\n")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ARCHES:
        sys.exit("Usage: scripts/cache-app-runtime amd64|arm64")
    cache(sys.argv[1], APP_LIBS, CACHE / ("app-runtime-" + sys.argv[1]))
