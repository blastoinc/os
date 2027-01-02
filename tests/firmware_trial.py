"""Stage a separate, read-only Debian main kit for a disposable Core VM."""
import base64
import gzip
import hashlib
import os
from pathlib import Path
import re
import runpy
import time
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

import install_usb
import firmware_trial_guest as guest
from firmware_trial_guest import DEB, NAME, PACKAGE, VERSION, require, sha

SIGNED = "bfacad4ca61899ce20d4a0d439f29339f66541561b67506364efb88e27dee870"
INDEX = {
    "amd64": "be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412",
    "arm64": "5b9a010e6730e4019e90fcb81c92ad59f061955890d691b7d111637d3f8d3dab",
}
PHASES = ("install", "installed", "unchanged", "recover", "restored")


def kit(directory, arch):
    require(arch in INDEX and directory.is_absolute() and directory.resolve() == directory and directory.is_dir(),
            "Use an absolute local test directory")
    expected = {"InRelease": SIGNED, "Packages.xz": INDEX[arch], DEB: PACKAGE}
    require(set(path.name for path in directory.iterdir()) == set(expected), "Unexpected kit entries")
    for name, digest in expected.items():
        path = directory / name
        require(path.resolve() == path and path.is_file() and
                0 < path.stat().st_size <= 12 * 1024**2 and sha(path) == digest, "Changed firmware test kit")
    return expected


def stage(directory, arch, folder):
    files = kit(directory, arch)
    image = folder / "update.iso"
    require(image.parent.resolve() == folder and folder.is_dir() and not image.exists()
            and not image.is_symlink(), "Use a fresh trial folder")
    with TemporaryDirectory(dir=folder, prefix="radio.") as temp:
        root = Path(temp)
        for filename in files:
            path = root / filename
            with (directory / filename).open("rb") as src, path.open("xb") as out:
                out.write(src.read(12 * 1024**2 + 1))
        require(kit(root, arch) == files, "Kit changed during staging")
        subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-r", "-J", "-V", "BLASTO_RADIO",
                        "-o", image, root], stdin=subprocess.DEVNULL, check=True, timeout=120)
    image.chmod(0o400)
    require(kit(directory, arch) == files, "Source changed")
    return arch, VERSION, sha(image), PACKAGE, SIGNED, INDEX[arch], sha(Path(guest.__file__))


def validate(tools, arch, phase, profile, network, password, fresh, other):
    require(arch in INDEX and phase in PHASES and profile == "core" and network == "offline"
            and password and fresh and not other, "Use only an isolated Core firmware trial")
    require(len(tools) == 7 and re.fullmatch("[0-9a-f]{64}", tools[2])
            and tools == (arch, VERSION, tools[2], PACKAGE, SIGNED, INDEX[arch], sha(Path(guest.__file__))),
            "Unexpected firmware test data")


def check(console, phase, failure, folder, tools):
    arch, version, image, package, signed, index, digest = tools
    code = Path(guest.__file__).read_bytes()
    require(hashlib.sha256(code).hexdigest() == digest, "Guest verifier changed")
    payload = base64.encodebytes(gzip.compress(code, mtime=0))
    arguments = " ".join((phase, arch, image, signed, index)).encode("ascii")
    console.send(b"set -o pipefail; base64 -d <<'RADIOCHECK' | gzip -d | python3 -I - " +
                 arguments + failure + b"\n" + payload + b"RADIOCHECK")
    if phase != "installed":
        console.wait(b"BLASTO_RADIO_OK " + phase.encode("ascii") + rb"\r?\n")
        return
    for step in (b"REFUSED", b"VERIFIED", b"PLANNED"):
        console.wait(b"BLASTO_RADIO_" + step + rb"\r?\n")
    key, = console.wait(f"BLASTO_RADIO_ADDED ({guest.KEY})\\r?\\n".encode("ascii")).groups()
    require(key != (folder / "checkpoint").read_bytes(), "No new checkpoint")
    with (folder / "update-checkpoint").open("xb") as stream:
        stream.write(key)
    print("Checked both offline requests, rejected the damaged package and installed one Debian package.", flush=True)


def exercise(arch, directory):
    require(arch in INDEX and os.getuid() == os.geteuid() != 0 and __debug__,
            "Run the test as an ordinary user with Python checks enabled")
    tests = Path(__file__).resolve().parent
    root = tests.parent
    require("," not in str(root), "Use a path without commas")
    kit(directory, arch)
    original = install_usb.media(root, arch, "core")
    vm = runpy.run_path(str(tests / "install-vm.py"))
    with TemporaryDirectory(prefix="blasto-radio-") as temp:
        folder = Path(temp).resolve()
        require("," not in str(folder), "Use a temporary directory without commas")
        tools = stage(directory, arch, folder)
        disk = folder / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "6G"], check=True, timeout=60)
        password = secrets.token_hex(16).encode()
        for phase in PHASES:
            require(install_usb.media(root, arch, "core") == original and sha(folder / "update.iso") == tools[2],
                    "The installation or test medium changed")
            start = time.monotonic()
            vm["run"](arch, "core", folder, phase, 3820, password=password, radio_kit=tools)
            subprocess.run(["qemu-img", "check", "-q", "-f", "qcow2", disk], check=True, timeout=145)
            print(phase, "passed in", round(time.monotonic() - start, 1), "seconds", flush=True)
        require(install_usb.media(root, arch, "core") == original and sha(folder / "update.iso") == tools[2],
                "The source changed")
        kit(directory, arch)
    print(arch, "passed the offline firmware and recovery test. No radio was exercised.", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in INDEX:
        sys.exit("Usage: firmware_trial.py amd64|arm64 FOLDER")
    exercise(sys.argv[1], Path(sys.argv[2]).absolute())
