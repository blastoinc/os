"""Opt-in offline Docker Engine installation for a password-protected owner."""
from pathlib import Path
import re
import subprocess

from checkpoints import require
from stack import Package, checksum, control, regular
from target import LIVE

POLICY = ("/usr/lib/blasto/engine-choice",)
SERVICE = Path("/usr/lib/blasto-live")
MEDIA = LIVE / "media/blasto/docker-packages"
NAMES = frozenset(("containerd", "docker-buildx", "docker-cli", "docker-compose",
                   "docker.io", "runc", "tini"))
REPORT = {"blasto-docker": "usr/local/bin/blasto-docker", "engine": "usr/local/lib/blasto/engine"}


def records(arch):
    # Use the inventory from the running initramfs. Never accept an inventory,
    # file path, command or package name supplied by the unprivileged UI.
    require(arch in ("amd64", "arm64") and MEDIA.is_dir() and not MEDIA.is_symlink(),
            "Use media built with the optional Docker packages.")
    inventory = regular(SERVICE / "docker.SHA256SUMS")
    require(inventory.stat().st_size <= 4096, "Invalid Docker package inventory.")
    for item in REPORT:
        regular(SERVICE / item)
    result = {}
    for row in inventory.read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (([a-z0-9.+-]+)_([a-zA-Z0-9.+~-]+)_(amd64|arm64)\.deb)", row)
        require(match, "Invalid Docker record.")
        digest, filename, name, version, cpu = match.groups()
        require(name in NAMES and name not in result and cpu == arch, "Unexpected Docker package.")
        result[name] = (regular(MEDIA / filename), digest, version)
    require(set(result) == NAMES, "Incomplete Docker package set.")
    return result


def offer(arch):
    index = SERVICE / "docker.SHA256SUMS"
    if not index.exists() and not index.is_symlink():
        return None
    try:
        return records(arch)["docker.io"][2]
    except (OSError, ValueError, RuntimeError):
        return None


def packages(arch, mode, *, policy=POLICY):
    entries = records(arch)
    decision = subprocess.check_output([*policy, "install", mode, str(len(entries))],
                                       text=True, timeout=15, stdin=subprocess.DEVNULL).strip()
    require(mode in ("owner", "review") and decision == (
        "install-offline" if mode == "owner" else "review-offline"),
        "Docker requires a local administrator password and the complete package set.")
    result = {}
    for name, (file, digest, version) in entries.items():
        require(checksum(file) == digest and control(file, "Package") == name
                and control(file, "Architecture") == arch and control(file, "Version") == version,
                "Docker package verification failed. Skip Docker or replace the media.")
        kib = int(control(file, "Installed-Size"))
        require(0 < kib <= 4294967295, "Invalid Docker package size.")
        result[name] = Package(file, arch, digest, version, kib)
    return result


def finish(root):
    # Only edit the new disk. The daemon may start on its first boot.
    for name, destination in REPORT.items():
        subprocess.run(["install", "-D", "-m755", regular(SERVICE / name), root / destination],
                       check=True, timeout=30)
    groups = (root / "etc/group").read_text().splitlines()
    docker = [entry.split(":") for entry in groups if entry.startswith("docker:")]
    require(len(docker) == 1 and len(docker[0]) == 4 and "blasto" not in docker[0][3].split(","),
            "Docker must not grant the local account access to the daemon socket.")
    subprocess.run(["systemctl", f"--root={root}", "enable", "docker.service"],
                   check=True, timeout=60, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
