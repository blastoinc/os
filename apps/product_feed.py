"""Pinned product downloads. The user interface can select IDs but never a URL or key."""
from dataclasses import asdict, dataclass
from pathlib import Path
import json
import os
import re
import subprocess
import tempfile
import textwrap
from urllib.parse import urlsplit

from stack import ARCHES, PRODUCTS, Package, checksum, control, package_name, regular, require

LIBRARIES = frozenset(("libnotify4", "libnss3"))
MIB = 1024 * 1024
MAX_ARCHIVE = 512 * MIB
SCHEMA = 1
DEVELOPMENT_SCHEMA = 2
UNSIGNED = "UNSIGNED DEVELOPMENT BUILD"
WARNING = ("These Blasto packages have no publisher signature and can change your system as administrator. "
           "Checksums confirm the files match the builder's list. They cannot prove who published them. "
           "Use only in a disposable VM without personal data or real credentials.")


def development_banner():
    border = "!" * 72
    return f"{border}\n{UNSIGNED.center(72)}\n{border}\n{textwrap.fill(WARNING, 72)}\n{border}"


def base_url(value):
    require(type(value) is str and len(value) <= 512 and re.fullmatch(
        r"https://[a-z0-9.-]+(?::[1-9][0-9]{0,4})?(?:/[a-zA-Z0-9_-][a-zA-Z0-9._~-]*)*", value),
        "Use an HTTPS download directory without credentials, parameters or a trailing slash.")
    url = urlsplit(value)
    require(url.hostname and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                                 for part in url.hostname.split("."))
            and (url.port is None or 1 <= url.port <= 65535), "Invalid product delivery address.")
    return value


def package_id(name):
    return name if name in LIBRARIES else package_name(name)


@dataclass(frozen=True)
class Pin:
    arch: str
    version: str
    kib: int
    size: int
    digest: str
    libraries: tuple

    def check(self, name, arch):
        require(name in PRODUCTS or name in LIBRARIES, "Unknown download")
        require(self.arch == arch and arch in ARCHES, "Wrong CPU in product catalog.")
        require(type(self.version) is str and re.fullmatch(r"[0-9][0-9A-Za-z.:~+-]{0,127}", self.version)
                and type(self.digest) is str and re.fullmatch(r"[0-9a-f]{64}", self.digest)
                and type(self.kib) is int and 0 < self.kib <= 4 * 1024**2
                and type(self.size) is int and 0 < self.size <= MAX_ARCHIVE,
                "Invalid product version, digest or size.")
        require(type(self.libraries) is tuple and all(type(lib) is str and lib in LIBRARIES
                for lib in self.libraries) and tuple(sorted(set(self.libraries))) == self.libraries
                and (not self.libraries or name in PRODUCTS), "Invalid product dependencies.")
        return self


def inspect(file, name, arch, expected):
    # Match the image builder’s digest before asking dpkg to parse any data.
    require(regular(file).stat().st_size <= MAX_ARCHIVE and checksum(file) == expected,
            "Product checksum mismatch. Retry or skip the products.")
    require(control(file, "Package") == package_id(name) and control(file, "Architecture") == arch,
            "Unexpected package or CPU in the download.")
    libs = set()
    if name in PRODUCTS:
        for field in ("Pre-Depends", "Depends"):
            for dep in control(file, field).split(","):
                dep = re.split(r"[\s:(]", dep.strip(), maxsplit=1)[0]
                if dep in LIBRARIES:
                    libs.add(dep)
    value = Pin(arch, control(file, "Version"), int(control(file, "Installed-Size")),
                file.stat().st_size, expected, tuple(sorted(libs))).check(name, arch)
    with tempfile.TemporaryFile() as listing:
        probe = subprocess.run(["dpkg-deb", "--contents", file], stdin=subprocess.DEVNULL,
                               stdout=listing if name == "core" else subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=300)
        require(probe.returncode == 0, "Unreadable package data.")
        if name == "core":
            listing.seek(0)
            commands = []
            for line in listing:
                fields = line.split(None, 5)
                if len(fields) == 6 and fields[-1].split(b" -> ", 1)[0].strip() in (
                        b"./usr/bin/blasto-stack", b"usr/bin/blasto-stack"):
                    commands.append(fields[:2])
            # Debian packages can record uid/gid 0 without textual owner names.
            require(commands in ([[b"-rwxr-xr-x", b"root/root"]], [[b"-rwxr-xr-x", b"0/0"]]),
                    "Expected one root-owned executable at /usr/bin/blasto-stack.")
    return value


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate catalog field.")
    return result


@dataclass(frozen=True)
class Catalog:
    arch: str
    url: str
    entries: dict
    development: bool = False

    def validate(self, arch):
        base_url(self.url)
        require(type(self.development) is bool, "Invalid development setting.")
        require(self.arch == arch and arch in ARCHES and "core" in self.entries,
                "A verified Stack Installer for this CPU is required for Blasto Core.")
        needed = set()
        for name, pin in self.entries.items():
            needed.update(pin.check(name, arch).libraries)
        require(self.entries.keys() & LIBRARIES == needed, "Unexpected or missing product library.")
        return self

    def subset(self, names):
        chosen = set(names)
        require("core" in chosen and chosen <= PRODUCTS.keys() and chosen <= self.entries.keys(),
                "Product choice needs a supported Core installer.")
        needed = chosen | {lib for name in chosen for lib in self.entries[name].libraries}
        entries = {name: self.entries[name] for name in sorted(needed)}
        return Catalog(self.arch, self.url, entries, self.development).validate(self.arch)

    def save(self, file):
        self.validate(self.arch)
        with file.open("x", encoding="ascii") as target:
            data = asdict(self)
            if self.development:
                data["schema"] = DEVELOPMENT_SCHEMA
            else:
                # Keep signed catalogs readable by existing installers.
                del data["development"]
                data["schema"] = SCHEMA
            json.dump(data, target, sort_keys=True, separators=(",", ":"))
            target.write("\n")

    @classmethod
    def load(cls, file, arch):
        require(regular(file).stat().st_size <= 16384, "Oversized product catalog.")
        try:
            data = json.loads(file.read_text(encoding="ascii"), object_pairs_hook=unique)
            require(type(data) is dict and type(data.get("schema")) is int, "Invalid product catalog.")
            schema = data.pop("schema")
            require(schema in (SCHEMA, DEVELOPMENT_SCHEMA), "Unknown product catalog schema.")
            development = schema == DEVELOPMENT_SCHEMA
            if development:
                require(data.pop("development", None) is True, "Missing unsigned development marker.")
            require(set(data) == {"arch", "url", "entries"} and type(data["entries"]) is dict,
                    "Invalid product catalog.")
            entries = {}
            for name, row in data["entries"].items():
                require(type(row) is dict and type(row["libraries"]) is list, "Invalid package description.")
                row["libraries"] = tuple(row["libraries"])
                entries[name] = Pin(**row)
            return cls(data["arch"], data["url"], entries, development).validate(arch)
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError("Malformed product catalog.") from exc


def transfer(url, size, output, ca=None):
    # No curlrc, redirects, authentication helpers, proxy variables or forwarded
    # request headers. Also bound responses without a Content-Length header.
    command = ["/usr/bin/curl", "-q", "--proto", "=https", "--silent", "--fail",
               "--noproxy", "*", "--connect-timeout", "15", "--max-time", "900",
               "--speed-time", "30", "--speed-limit", "1024", "--max-filesize", str(size),
               "--output", str(output), "--write-out", "%{response_code}"]
    if ca is not None:
        command += ["--cacert", str(regular(ca))]
    command += ["--url", url]
    try:
        result = subprocess.run(command, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=930)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Download unavailable. Check the network, retry or skip products.") from exc
    require(result.returncode == 0 and result.stdout == b"200",
            "Download failed. Check the network, retry or skip products.")


def download(catalog, names, directory, progress, *, ca=None, memory=False):
    catalog.validate(catalog.arch)
    names = tuple(names)
    require(names and len(set(names)) == len(names) and set(names) <= catalog.entries.keys(),
            "Unexpected download selection.")
    total = sum(catalog.entries[n].size for n in names)
    stats = os.statvfs(directory)
    require(total + 64 * MIB <= stats.f_bavail * stats.f_frsize, "Not enough temporary download space.")
    if memory:
        info = Path("/proc/meminfo").read_text()
        match = re.search(r"^MemAvailable:\s+(\d+) kB$", info, re.M)
        require(match and total + 512 * MIB <= int(match[1]) * 1024,
                "Increase VM memory or skip products for now.")
    result = {}
    for name in names:
        pin = catalog.entries[name]
        label = "Blasto Stack Installer" if name == "core" else PRODUCTS.get(name, name)
        progress(f"Downloading {label} ({(pin.size + MIB - 1) // MIB} MiB)")
        file = directory / (pin.digest + ".deb")
        with file.open("xb"):
            pass
        transfer(catalog.url + "/" + file.name, pin.size, file, ca)
        require(regular(file).stat().st_size == pin.size, "Unexpected product download length.")
        require(inspect(file, name, catalog.arch, pin.digest) == pin, "Product metadata changed.")
        result[package_id(name)] = Package(file, pin.arch, pin.digest, pin.version, pin.kib)
    return result


def checked_steps(output, wanted, arch, check=require):
    """Keep APT's early configuration steps, including Pre-Depends barriers."""
    unpacked, configured, steps = set(), set(), []
    for line in output.splitlines():
        row = line.split()
        if not row or row[0] not in ("Inst", "Conf", "Remv", "Purg"):
            continue
        check(row[0] in ("Inst", "Conf") and len(row) >= 2,
                "Unexpected package operation.")
        name, sep, cpu = row[1].partition(":")
        check(name in wanted and (not sep or cpu == arch), "Unexpected package in the offline plan.")
        if row[0] == "Inst":
            check(name not in unpacked, "Duplicate package unpack.")
            unpacked.add(name)
        else:
            check(name in unpacked and name not in configured, "Unexpected package configuration.")
            configured.add(name)
        steps.append((row[0], name))
    check(wanted and unpacked == configured == wanted, "Incomplete offline package plan.")
    return tuple(steps)
