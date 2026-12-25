"""Verify desktop products in a separate staging directory."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

PRODUCTS = {"vibe": "Vibe", "pulse": "Pulse", "bots": "Bots", "node": "Node",
            "command-center": "Command Center", "core": "Core"}
TRIAL_PAGES = ("vibe", "pulse", "bots")
ARCHES = ("amd64", "arm64")
POLICY = "/usr/lib/blasto/app-choice"


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Package:
    file: Path
    arch: str
    digest: str
    version: str
    kib: int


def regular(file):
    require(file.is_file() and not file.is_symlink(), f"Missing regular file {file.name}")
    return file


def checksum(file):
    with regular(file).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def control(file, field):
    return subprocess.check_output(["dpkg-deb", "-f", file, field], text=True, timeout=30).strip()


def package_name(product):
    require(product in PRODUCTS, "Unknown product")
    return "stack-installer" if product == "core" else product + "-desktop"


def product_id(filename, arch):
    require(arch in ARCHES, "Unknown CPU")
    matches = [p for p in PRODUCTS if filename == f"{package_name(p)}_{arch}.deb"]
    require(len(matches) == 1, "Unexpected package name or architecture")
    return matches[0]


def read_index(source, arch, keyring):
    require(arch in ARCHES and source.is_dir() and not source.is_symlink(), "Invalid app bundle")
    if not (source / "InRelease").exists() and not (source / "InRelease").is_symlink():
        # The desktop build jobs can sign each .deb separately. Keep both
        # files together and verify before reading the package control data.
        records = {}
        for file in sorted(source.glob("*.deb")):
            name = product_id(file.name, arch)
            require(name not in records, "Duplicate product")
            sig = regular(source / (file.name + ".asc"))
            require(sig.stat().st_size <= 65536, "Oversized app signature")
            # Authenticate and hash exactly the same bytes, even if another
            # process replaces an incoming file while sqv is running.
            with tempfile.TemporaryDirectory() as tmp:
                private = Path(tmp) / "package.deb"
                shutil.copyfile(regular(file), private)
                subprocess.run(["sqv", "--keyring", regular(keyring), "--signature-file", sig, private],
                               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
                records[name] = checksum(private), file
        require(records, "Empty app bundle")
        return records
    release = regular(source / "InRelease")
    require(release.stat().st_size <= 65536, "Oversized app manifest")
    with tempfile.TemporaryDirectory() as work:
        checked = Path(work) / "index"
        subprocess.run(["sqv", "--keyring", regular(keyring), "--cleartext",
                        "--output", checked, release], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
        lines = checked.read_text().splitlines()
    require(0 < len(lines) <= len(PRODUCTS), "Invalid app count")
    records = {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-z-]+_(?:amd64|arm64)\.deb)", line)
        require(match, "Invalid app record")
        sha, filename = match.groups()
        name = product_id(filename, arch)
        require(name not in records, "Duplicate product")
        records[name] = sha, regular(source / filename)
    return records


def packages(source, arch):
    # The trusted packager supplies the certificate independently during staging.
    # Never accept a key or package path from a live UI request.
    if not source.exists() and not source.is_symlink():
        return {}
    inventory = {}
    for name, (expected, file) in read_index(source, arch, source / "signer.pgp").items():
        require(checksum(file) == expected, f"Changed {name} package")
        require(control(file, "Package") == package_name(name) and control(file, "Architecture") == arch,
                "Package control data does not match its signed name")
        version = control(file, "Version")
        kib = control(file, "Installed-Size")
        require(re.fullmatch(r"[0-9A-Za-z.:~+-]{1,128}", version) and
                re.fullmatch(r"[1-9][0-9]{0,8}", kib), "Invalid package metadata")
        inventory[name] = Package(file, arch, expected, version, int(kib))
    return inventory


def stage(source, arch, keyring, dest):
    """Verify before copying, then verify the exact copies again."""
    require(not dest.exists() and not dest.is_symlink(), "Existing app bundle")
    require(not keyring.resolve().is_relative_to(source.resolve()),
            "Supply a trusted keyring separately from the app download")
    entries = read_index(source, arch, keyring)
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        payload = Path(work) / "apps"
        payload.mkdir()
        combined = (source / "InRelease").is_file()
        if combined:
            shutil.copyfile(source / "InRelease", payload / "InRelease")
        shutil.copyfile(keyring, payload / "signer.pgp")
        for expected, file in entries.values():
            require(checksum(file) == expected, "App digest mismatch")
            shutil.copyfile(file, payload / file.name)
            if not combined:
                signature = file.name + ".asc"
                shutil.copyfile(regular(source / signature), payload / signature)
        verified = packages(payload, arch)
        require({n: p.digest for n, p in verified.items()} ==
                {n: sha for n, (sha, _) in entries.items()}, "Bundle changed while copying")
        # An authentic package may still have been truncated before signing.
        # Check the complete private copies before making them available for delivery.
        for name, package in verified.items():
            probe = subprocess.run(["dpkg-deb", "--contents", package.file], timeout=300,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
            require(probe.returncode == 0, f"Unreadable {PRODUCTS[name]} package payload")
        payload.rename(dest)
    return sorted(verified)


def decide(selection, profile, arch, available, policy=(POLICY,)):
    """Compute exactly what to install. No networking or service calls."""
    require(type(selection) is dict and selection.keys() <= PRODUCTS.keys() and
            all(type(action) is str and action in ("link", "install", "install-link") for action in selection.values()),
            "Unknown app or action")
    chosen, links = {}, {}
    for name, action in selection.items():
        package = available.get(name)
        cpu = package.arch if package else "absent"
        result = subprocess.check_output([*policy, name, action, profile, arch, cpu],
                                         text=True, timeout=15).strip()
        if action in ("install", "install-link"):
            expected = package_name(name)
            if action == "install-link":
                require(name in TRIAL_PAGES, f"No individual trial page for {PRODUCTS[name]}")
                url = f"https://blasto.dev/trial/?plan={name}"
                expected += " " + url
            require(result == expected and package and package.arch == arch,
                    f"No verified {PRODUCTS[name]} package for this edition and CPU")
            chosen[name] = package
            if action == "install-link":
                links[name] = url
        else:
            require(re.fullmatch(r"https://blasto\.dev/[a-zA-Z0-9/?=#-]+", result),
                    "An app link requires the Desktop edition")
            links[name] = result
    return chosen, links


def write_links(root, links):
    """Create only the chosen menu entries. Opening a browser remains a separate action."""
    for name, url in links.items():
        directory = root / "usr/local/share/applications"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"blasto-{name}-setup.desktop"
        if name == "trial":
            title = "Blasto trial signup"
        else:
            label = "trial signup" if name in TRIAL_PAGES else "information"
            title = f"Blasto {PRODUCTS[name]} {label}"
        with path.open("x") as dest:
            dest.write("[Desktop Entry]\nType=Application\n"
                       f"Name={title}\n"
                       "Comment=Open blasto.dev in your browser\n"
                       f'Exec=/usr/bin/xdg-open "{url}"\n'
                       "Icon=blasto-os\nCategories=Network;\nTerminal=false\n")
        path.chmod(0o644)
