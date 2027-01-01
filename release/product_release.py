"""Verify one versioned Blasto Linux download on the build host. No installation."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps"))
import product_feed
from stack import ARCHES, PRODUCTS, checksum, package_name, regular, require

SITE = "https://github.com/blastoinc"
# GitHub answers a release download with one redirect to its asset host.
# Follow only that, and never a second one.
ASSET = re.compile(rb"https://release-assets\.githubusercontent\.com/[A-Za-z0-9._~%!$&'()*+,;=:@/?-]{1,4096}")
SMALL = 64 * 1024
VERSION = r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"


def get(url, dest, limit, report):
    # Only a build account may use this path. The installer uses its own
    # isolated, digest-addressed downloader. Allow HTTPS proxies on the host.
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}
    for name in ("https_proxy", "HTTPS_PROXY", "no_proxy", "NO_PROXY"):
        if name in os.environ:
            env[name] = os.environ[name]
    cmd = ["/usr/bin/curl", "-q", "--proto", "=https", "--silent", "--fail",
           "--connect-timeout", "15", "--max-time", "600", "--max-filesize", str(limit),
           "--output", str(dest), "--write-out", report, "--url", url]
    result = subprocess.run(cmd, env=env, capture_output=True, timeout=620, stdin=subprocess.DEVNULL)
    return result.stdout if result.returncode == 0 else b""


def fetch(url, dest, limit):
    status, _, address = get(url, os.devnull, SMALL, "%{response_code} %{redirect_url}").partition(b" ")
    require(status == b"302" and ASSET.fullmatch(address),
            f"Could not find {dest.name} in the versioned release.")
    require(get(address.decode("ascii"), dest, limit, "%{response_code}") == b"200",
            f"Could not fetch {dest.name} from the versioned release.")
    require(0 < regular(dest).stat().st_size <= limit, "Unexpected download size.")


def verify(key, data, signature):
    result = subprocess.run(["sqv", "--keyring", key, "--signature-file", signature, data],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    require(result.returncode == 0, f"Untrusted signature on {data.name}.")


def select(body, arch, version):
    """Read the signed release list. Only a single matching pair may be requested."""
    files = {}
    for line in body.rstrip(b"\n").split(b"\n"):
        match = re.fullmatch(rb"([a-f0-9]{64}) [ *]([a-zA-Z0-9][a-zA-Z0-9.+_-]{0,159})", line)
        require(match is not None, "Unexpected entry in the signed release list.")
        name = match[2].decode("ascii")
        require(name not in files, "Repeated name in the signed release list.")
        files[name] = match[1].decode("ascii")
    found = [n for n in files if n.endswith(f"-{arch}.deb")]
    require(len(found) == 1 and f"-{version}-" in found[0],
            "Expected one Debian package for the selected version and CPU.")
    package = found[0]
    require(package + ".asc" in files, "Package signature absent from the signed list.")
    return package, files[package], files[package + ".asc"]


def check(arch, product, version, keyring):
    require(arch in ARCHES and product in PRODUCTS and re.fullmatch(VERSION, version),
            "Choose a supported product, CPU and numbered release such as 1.0.0.")
    directory = f"{SITE}/{package_name(product)}/releases/download/v{version}/"
    with TemporaryDirectory() as tmp:
        local = Path(tmp)
        # Supply trust independently. Never download or import a key from the release.
        key = local / "trusted.pgp"
        shutil.copyfile(regular(keyring), key)
        listing, signature = local / "SHA256SUMS", local / "SHA256SUMS.asc"
        for dest in (listing, signature):
            fetch(directory + dest.name, dest, SMALL)
        verify(key, listing, signature)
        name, digest, proof = select(listing.read_bytes(), arch, version)
        package, detached = local / name, local / (name + ".asc")
        fetch(directory + detached.name, detached, SMALL)
        require(checksum(detached) == proof, "Package signature differs from the signed list.")
        fetch(directory + name, package, product_feed.MAX_ARCHIVE)
        require(checksum(package) == digest, "Package differs from the signed list.")
        verify(key, package, detached)
        # Only authenticated bytes reach dpkg-deb. Reuse the installer checks on
        # CPU, package identity, readable payload and the Stack Installer command.
        checked = product_feed.inspect(package, product, arch, digest)
        require(checked.version == version, "Debian version differs from the requested release.")
        return checked
