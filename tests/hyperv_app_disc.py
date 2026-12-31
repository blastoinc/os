"""Build separate temporary test media from a pinned Debian point release."""
from hashlib import sha256
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory

# Standard trixie main, 13.8. Refresh these three together. Never rewrite a
# Release, sign a private repository or substitute a locally built package.
MIRROR = "https://deb.debian.org/debian/"
RELEASE = "dists/trixie/InRelease"
INDEX = "dists/trixie/main/binary-{}/Packages.xz"
APP = "pool/main/h/htop/htop_3.4.1-5_{}.deb"
PINS = {
    RELEASE: (140420, "bfacad4ca61899ce20d4a0d439f29339f66541561b67506364efb88e27dee870"),
    INDEX.format("amd64"): (9679304, "be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412"),
    INDEX.format("arm64"): (9614816, "5b9a010e6730e4019e90fcb81c92ad59f061955890d691b7d111637d3f8d3dab"),
    APP.format("amd64"): (171412, "42725cc15e215e9286bf169fe734fbf47826dae209f319f6d0370cb950112fbf"),
    APP.format("arm64"): (163752, "2108c99bda1b236d8768e35f4b2b932fff30befb106832ae1a41fdbae69216d3"),
}


def entries(cpu):
    if cpu not in ("amd64", "arm64"):
        raise ValueError("Expected a supported CPU.")
    return RELEASE, INDEX.format(cpu), APP.format(cpu)


def verify(path, data):
    if path not in PINS or (len(data), sha256(data).hexdigest()) != PINS[path]:
        raise ValueError("Unexpected Debian file.")


def download(path):
    size, _ = PINS[path]
    return subprocess.check_output([
        "curl", "-q", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
        "--max-filesize", str(size), "--max-time", "120", MIRROR + path,
    ], timeout=135, stdin=subprocess.DEVNULL)


def build(output, cpu, read=download):
    paths = entries(cpu)
    if os.geteuid() == 0 or output.name != "apps.iso":
        raise ValueError("Use the unprivileged builder and a fresh output file.")
    with TemporaryDirectory(dir=output.parent) as tmp:
        for path in paths:
            data = read(path)
            verify(path, data)
            target = Path(tmp, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        # APT can read a Packages index by its signed digest.
        idx = Path(tmp, paths[1])
        link = idx.parent / "by-hash/SHA256" / PINS[paths[1]][1]
        link.parent.mkdir(parents=True)
        os.link(idx, link)
        with output.open("xb") as stream:
            subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-r", "-V", "BLASTOAPPS", tmp],
                           stdin=subprocess.DEVNULL, stdout=stream, timeout=60, check=True)
    data = output.read_bytes()
    if not 9 * 1024**2 <= len(data) <= 21 * 1024**2:
        raise ValueError("Unexpected size for test media.")
    return len(data), sha256(data).hexdigest()
