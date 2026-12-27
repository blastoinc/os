"""Upgrade the guest tools on a disposable previous Core image, then recover it offline."""
import base64
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

import install_usb
import upgrade_guest as guest
from upgrade_guest import require, sha

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
PHASES = ("install", "installed", "unchanged", "recover", "restored")


def expected(package):
    # Inspect only data from the reviewed local build. Compare file content,
    # modes and relative links, independent of the guest's dpkg database.
    payload = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", package], timeout=60)
    records = {}
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
        for item in archive:
            if item.isdir():
                continue
            path = Path("/") / item.name
            require(path.is_relative_to("/usr") and ".." not in path.parts and str(path) not in records
                    and item.uid == item.gid == 0, "Unexpected tool file or owner")
            if item.issym():
                records[str(path)] = ["link", item.linkname]
            else:
                require(item.isreg(), "Unexpected package entry")
                with archive.extractfile(item) as data:
                    digest = hashlib.file_digest(data, "sha256").hexdigest()
                records[str(path)] = ["file", item.mode, digest]
    return guest.fingerprint(records)


def stage(folder, arch):
    package = ROOT / "out" / f"blasto-hw-{arch}.deb"
    require(package.is_file() and package.resolve() == package, "Build the guest tools first")
    version = guest.run("dpkg-deb", "--field", package, "Version")
    require(re.fullmatch(guest.VERSION, version), "Invalid local package version")
    original = sha(package)
    image = folder / "update.iso"
    with TemporaryDirectory(prefix="apt-test.", dir=ROOT / "out") as work:
        payload = Path(work) / "payload"
        payload.mkdir()
        channel = payload / "test-channel"
        subprocess.run([sys.executable, "-IB", TESTS / "check-channel.py", "--guest-input", channel],
                       check=True, timeout=360)
        repo = channel / "repository"
        signed = repo / f"pool/main/b/blasto-hw/blasto-hw_{version}_{arch}.deb"
        require(sha(signed) == original == sha(package), "The tools changed while staging the test")
        manifest = expected(signed)
        public, release = sha(channel / "test.gpg"), sha(repo / "dists/trixie/InRelease")
        subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-r", "-J", "-V", "BLASTO_APT",
                        "-o", image, payload], check=True, timeout=120)
    image.chmod(0o400)
    return arch, version, sha(image), original, public, release, manifest


def validate(tools, arch, phase, profile, network, password, fresh, other):
    cpu, version, *digests = tools
    require(cpu == arch and arch in ("amd64", "arm64") and phase in PHASES and profile == "core"
            and password and fresh and network == "offline" and not other, "Use the isolated tool upgrade test")
    require(re.fullmatch(guest.VERSION, version) and len(digests) == 5
            and all(re.fullmatch(r"[0-9a-f]{64}", item) for item in digests), "Invalid test archive details")


def drive(folder, digest):
    image = folder / "update.iso"
    require(image.resolve() == image and image.is_file() and "," not in str(image) and sha(image) == digest,
            "Use the original read-only test archive")
    return ["-drive", f"if=none,id=testrepo,format=raw,readonly=on,file={image}",
            "-device", "virtio-blk-pci,drive=testrepo,addr=0x9,serial=BLASTO-UPDATE"]


def check(console, phase, failure, folder, tools):
    code = Path(guest.__file__).read_bytes()
    payload = base64.encodebytes(gzip.compress(code, mtime=0))
    arguments = " ".join((phase, *tools)).encode()
    console.send(b"set -o pipefail; base64 -d <<'BLASTOTOOLS' | gzip -d | python3 -I - " +
                 arguments + failure + b"\n" + payload + b"BLASTOTOOLS")
    if phase != "installed":
        console.wait(b"BLASTO_TOOLS_OK " + phase.encode() + rb"\r?\n")
        return
    console.wait(rb"BLASTO_TOOLS_REFUSED\r?\n")
    match = console.wait(f"BLASTO_TOOLS_UPGRADED ({guest.VERSION}) ({guest.KEY})\\r?\\n".encode())
    old, key = match.groups()
    guest.newer(tools[0], old.decode(), tools[1])
    require(key != (folder / "checkpoint").read_bytes(), "Expected a new APT checkpoint")
    with (folder / "update-checkpoint").open("xb") as target:
        target.write(key)
    print("Test publisher rejected until explicitly trusted. Upgraded blasto-hw", old.decode(), "to", tools[1],
          flush=True)


def exercise(arch):
    require(arch in ("amd64", "arm64") and os.getuid() == os.geteuid() != 0 and __debug__,
            "Use an unprivileged test account with Python checks enabled")
    previous = install_usb.media(ROOT, arch, "core")
    run = runpy.run_path(str(TESTS / "install-vm.py"))["run"]
    with TemporaryDirectory(prefix="blasto-upgrade-") as tmp:
        folder = Path(tmp).resolve()
        require("," not in str(folder) and "," not in str(ROOT), "Use paths without commas")
        tools = stage(folder, arch)
        disk = folder / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "6G"], check=True)
        password = secrets.token_hex(16).encode()
        for phase in PHASES:
            require(install_usb.media(ROOT, arch, "core") == previous, "The previous ISO changed")
            run(arch, "core", folder, phase, 2400, password=password, tools=tools)
            subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk], check=True)
        require(install_usb.media(ROOT, arch, "core") == previous and sha(folder / "update.iso") == tools[2]
                and sha(ROOT / "out" / f"blasto-hw-{arch}.deb") == tools[3], "The test inputs changed")
    print(arch, "passed signed test upgrade, offline reboot and recovery", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("amd64", "arm64"):
        sys.exit("Choose amd64 or arm64 with a trusted older Core ISO in out/.")
    try:
        exercise(sys.argv[1])
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Tool upgrade test stopped. {error}")
