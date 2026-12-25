"""Use the local Debian package set from the Docker profile for installed guest checks."""
import base64
import gzip
from pathlib import Path
import re

STACK = {"containerd", "docker-buildx", "docker-cli", "docker-compose", "docker.io", "runc", "tini"}
# The base guest has already installed the full Btrfs userspace.
BASE = {"btrfs-progs", "liblzo2-2", "libreiserfscore0t64"}


def index(directory, arch):
    image, pinned = directory / "apps.img", directory / "packages.sha256"
    if (arch not in ("amd64", "arm64") or image.is_symlink() or not image.is_file() or not image.stat().st_size
            or pinned.is_symlink() or not pinned.is_file() or pinned.stat().st_size > 8192):
        raise ValueError("Prepare the signed Docker profile packages first")
    names = set()
    selected = []
    for line in pinned.read_text().splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  \./([a-z0-9.+-]+)_[a-zA-Z0-9.%+~-]+_(amd64|arm64)\.deb", line)
        if not match or match[3] != arch or match[2] in names or match[2] not in STACK | BASE:
            raise ValueError("Unexpected or duplicate Docker profile package")
        names.add(match[2])
        if match[2] in STACK:
            selected.append(line)
    if not STACK <= names:
        raise ValueError("Incomplete container package set")
    return ("\n".join(sorted(selected)) + "\n").encode()


def command(root, arch):
    folder = root / "out/cache" / f"docker-{arch}"
    index(folder, arch)
    file = str(folder / "apps.img").replace(",", ",,")
    return ["-drive", f"if=none,id=dockerpkgs,format=raw,readonly=on,file={file}",
            "-device", "virtio-blk-pci,drive=dockerpkgs,serial=BLASTO-DOCKER"]


def check(console, root, arch, folder, phase, failure):
    if phase not in ("installed", "restored"):
        raise ValueError("Unexpected container check phase")
    body = (root / "tests/installed-docker").read_bytes()
    manifest = index(root / "out/cache" / f"docker-{arch}", arch)
    payload = base64.encodebytes(gzip.compress(body.replace(b"# VERIFIED_INDEX\n", manifest), mtime=0))
    console.send(b"set -o pipefail; base64 -d <<'BLASTODOCKER' | gzip -d | bash -s -- " +
                 phase.encode() + failure + b"\n" + payload + b"BLASTODOCKER")
    if phase == "installed":
        key = console.wait(rb"BLASTO_DOCKER_SAVED ([0-9]{8}T[0-9]{6}Z-[a-f0-9]{12})").group(1)
        if key == (folder / "checkpoint").read_bytes():
            raise RuntimeError("Expected a checkpoint after Docker installation")
        (folder / "update-checkpoint").write_bytes(key)
    console.wait(b"BLASTO_DOCKER_PASSED " + phase.encode())
