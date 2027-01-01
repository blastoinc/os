"""Build standard Core or Desktop under WSL on the same temporary Windows runner."""
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re
import subprocess
import tarfile


REQUIRED = {"scripts/build-iso", "scripts/check", "tests/hyperv_exchange.py",
            "release/preview.py", "vm/images.sha512"}
DEPS = b"""set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get -qy --no-install-recommends install ca-certificates openssl gcc gcc-aarch64-linux-gnu libc6-dev libc6-dev-arm64-cross binutils dpkg-dev python3-yaml curl xz-utils zstd debian-archive-keyring gnupg sqv cpio e2fsprogs mono-mcs libmono-system-windows-forms4.0-cil libmono-system-management4.0-cil qemu-system-arm qemu-efi-aarch64 dosfstools mtools grub-common xorriso squashfs-tools gzip rustup "$@"
test ! -e /home/builder
useradd --user-group --create-home --shell /bin/bash builder
"""
# stdin contains the archive, not a shell command. Check the bytes again before
# extracting into a new directory belonging to the unprivileged build user.
EXTRACT = """from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys, tarfile
data = sys.stdin.buffer.read(32 * 1024**2 + 1)
if len(data) > 32 * 1024**2 or sha256(data).hexdigest() != sys.argv[1]:
    sys.exit(1)
target = Path.home() / "source"
target.mkdir(mode=0o700)
with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
    archive.extractall(target, filter="data")
"""
ARTWORK = rb"""from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
with TemporaryDirectory() as stage:
    tool = Path.home() / "source/scripts/brand-assets"
    subprocess.run([tool, stage], stdin=subprocess.DEVNULL, check=True, timeout=120)
    for name in ("screen.png", "horizon.png", "lockup.png", "blasto-os.png"):
        with (Path(stage) / name).open("rb") as image:
            if image.read(8) != b"\x89PNG\r\n\x1a\n":
                raise ValueError("Invalid Desktop artwork")
"""
COMPILERS = b"""set -eu
cd "$HOME"
mkdir bin
curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 -o compiler.tar.gz \
https://github.com/blastoinc/blasto/releases/download/v0.8.0/blasto-0.8.0-linux-x64.tar.gz
echo "9d486d8cab8952cda69fd4617a9a60959adf794c836b388c3fc2ce67ff940a3a  compiler.tar.gz" | sha256sum -c -
tar -xzf compiler.tar.gz -C bin blasto
rustup toolchain install 1.90.0 --profile minimal --target aarch64-unknown-linux-gnu
rustc --version | grep -F 'rustc 1.90.0 '
test "$(blasto --version)" = "blasto 0.8.0"
"""
BUILD = b"""set -eu
cd "$HOME/source"
test ! -e out
scripts/build-iso amd64 core
"""
BUILD_DESKTOP = b"""set -eu
cd "$HOME/source"
test ! -e out
scripts/build-iso amd64 desktop
"""
CHECK = b"""from pathlib import Path
import sys
root = Path.home() / "source"
sys.path.insert(0, str(root / "tests"))
import hyperv_exchange as verify
image = verify.build_input(root, sys.argv[1])
print(image.stat().st_size, verify.digest(image))
"""
BOOTS = b"Passed both live boots. Local development image: out/amd64/blasto-core-amd64.iso"
BOOT_DESKTOP = b"Passed both live boots. Local development image: out/desktop-amd64/blasto-desktop-amd64.iso"


def validate(data, commit):
    if not re.fullmatch("[0-9a-f]{40}", commit) or not 0 < len(data) <= 32 * 1024**2:
        raise ValueError("Unexpected source archive")
    seen = set()
    with tarfile.open(fileobj=BytesIO(data), mode="r:") as archive:
        if archive.pax_headers.get("comment") != commit:
            raise ValueError("Source commit changed")
        for member in archive:
            name = member.name
            item = PurePosixPath(name)
            if (not item.parts or item.is_absolute() or str(item) != name or ".." in item.parts
                    or "\\" in name or ":" in name or item.parts[0] in ("out", ".git")
                    or item.parts[:2] == ("docs", "screenshots")
                    or item.suffix.lower() in (".iso", ".deb", ".exe", ".zip")
                    or not (member.isfile() or member.isdir()) or name in seen or member.mode & 0o7000):
                raise ValueError("Unexpected source entry")
            if name in REQUIRED and (not member.isfile() or
                                     (name.startswith("scripts/") and not member.mode & 0o100)):
                raise ValueError("Invalid build input")
            seen.add(name)
    if not REQUIRED.issubset(seen):
        raise ValueError("Incomplete source archive")


def collect(commit):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Expected a full commit ID")
    # Keep the public screenshot downloads out of WSL. The validator still rejects every ZIP.
    data = subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
                                    "archive", "--format=tar", commit, "--", ".",
                                    ":(exclude)docs/screenshots/**",
                                    ":(exclude,literal)evidence/Blasto-OS-066-Windows-Screens.zip",
                                    ":(exclude,literal)evidence/amd64/Blasto-OS-Product-Setup.zip"], timeout=90)
    validate(data, commit)
    return data


def receipt(output, report, profile="core"):
    if profile not in ("core", "desktop"):
        raise ValueError("Expected standard Linux media")
    message = BOOT_DESKTOP if profile == "desktop" else BOOTS
    if not output.splitlines() or output.splitlines()[-1] != message:
        raise ValueError("Missing confirmation of both live boots")
    reply = re.fullmatch(rb"([1-9][0-9]{8,9}) ([0-9a-f]{64})\r?\n", report)
    start, end = (640 * 1024**2 + 1, 1024 * 1024**2) if profile == "desktop" else (256 * 1024**2, 640 * 1024**2)
    if not reply or not start <= int(reply[1]) <= end:
        raise ValueError("Unexpected standard ISO report")
    return int(reply[1]), reply[2].decode("ascii")


def build(wsl, name, commit, profile="core"):
    if profile not in ("core", "desktop"):
        raise ValueError("Select a standard build")
    edition = profile.title()
    recipe = BUILD_DESKTOP if profile == "desktop" else BUILD
    data = collect(commit)
    args = ["--distribution", name, "--user"]
    root = [*args, "root", "--exec", "/usr/bin/env", "-i",
            "PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", "/bin/sh", "-s"]
    if profile == "desktop":
        root.extend(["--", "inkscape"])
    user = [*args, "builder", "--exec", "/usr/bin/env", "-i", "HOME=/home/builder",
            "PATH=/home/builder/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C.UTF-8",
            "USER=builder", "RUSTUP_TOOLCHAIN=1.90.0"]
    print("Preparing the build account and dependencies.", flush=True)
    wsl(root, DEPS, timeout=900)
    print("Verifying the source in the build account.", flush=True)
    wsl([*user, "/usr/bin/python3", "-IB", "-c", EXTRACT, sha256(data).hexdigest()], data)
    if profile == "desktop":
        print("Checking the Desktop artwork as the build user.", flush=True)
        wsl([*user, "/usr/bin/python3", "-IB", "-"], ARTWORK)
    print("Preparing Blasto 0.8.0 and Rust 1.90.0.", flush=True)
    wsl([*user, "/bin/sh", "-s"], COMPILERS, timeout=900)
    print(f"Checking both targets, building {edition} and testing two offline boots.", flush=True)
    log = wsl([*user, "/bin/sh", "-s"], recipe, timeout=9600)
    print(f"Inspecting the {edition} volume and installer.", flush=True)
    report = wsl([*user, "/usr/bin/python3", "-IB", "-", profile], CHECK, timeout=300)
    size, digest = receipt(log, report, profile)
    print(f"Built and booted {edition} twice in WSL. {size} bytes, SHA-256 {digest}", flush=True)
    return size, digest
