"""Validate a local development disk and resolve its only kernel."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def package_installed(status):
    """dpkg stores the desired selection separately from the current state."""
    fields = status.split()
    require(len(fields) == 3, "Invalid package status")
    selection, error, state = fields
    require(selection in ("unknown", "install", "hold", "deinstall", "purge"),
            "Invalid package selection")
    require(error == "ok", "Package needs repair")
    require(state in ("installed", "not-installed", "config-files"),
            "Incomplete guest package transaction")
    return state == "installed"


def standalone(disk):
    image = json.loads(subprocess.check_output(
        ["qemu-img", "info", "--output=json", "-f", "qcow2", disk]))
    require(not image.get("backing-filename") and
            not image["format-specific"]["data"].get("data-file") and
            not image.get("dirty-flag"), "Require a standalone, cleanly shut down qcow2 image")


def verify(root, profile, arch):
    require(profile in ("desktop", "core") and arch in ("amd64", "arm64"), "Unknown profile")
    manifest = root / "SHA256SUMS"
    require(manifest.is_file() and not manifest.is_symlink(), "Missing local inventory")
    disk = root / f"{profile}.qcow2"
    expected = {disk.name, "seed.img", "packages.tsv"}
    for row in manifest.read_text().splitlines():
        checksum, _, name = row.partition("  ")
        require(name in expected, "Unexpected or duplicate file in local inventory")
        path = root / name
        require(path.is_file() and not path.is_symlink() and path.stat().st_size, "Missing local file")
        with path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == checksum,
                    f"Changed file {name}. Rebuild the inventory after a clean shutdown.")
        expected.remove(name)
    require(not expected, "Incomplete inventory")
    standalone(disk)
    versions = []
    for row in (root / "packages.tsv").read_text().splitlines():
        name, _, cpu = row.split("\t")
        if re.fullmatch(r"linux-image-[0-9][0-9a-zA-Z.+~-]+-" + arch, name) and cpu == arch:
            versions.append(name.removeprefix("linux-image-"))
    require(len(versions) == 1, "Require exactly one installed kernel for the target CPU")
    return versions[0]


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--check-disk":
            standalone(Path(sys.argv[2]))
        elif len(sys.argv) == 4:
            print(verify(Path(sys.argv[1]), sys.argv[2], sys.argv[3]))
        else:
            raise ValueError("Expected an image check or a build directory, profile and architecture")
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"Cannot build media. {error}")
