"""Verify the seven optional Debian packages using the same suites as cache-profile."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

from pins import ARCHES, require
from refresh import digest, field, verify

NAMES = frozenset(("containerd", "docker-buildx", "docker-cli", "docker-compose",
                   "docker.io", "runc", "tini"))
SUITES = ("trixie", "trixie-updates", "trixie-security")


def read_index(signed, raw, arch, suite, now):
    """Read only the authenticated, uncompressed Packages bytes from APT."""
    lines = signed.splitlines()
    require(arch in ARCHES and suite in SUITES and field(lines, "Origin") == "Debian"
            and field(lines, "Codename") == suite, "Unexpected Debian archive")
    date = parsedate_to_datetime(field(lines, "Date"))
    require(date <= now + timedelta(minutes=5), "Future Debian release")
    if suite != "trixie" or any(line.startswith("Valid-Until:") for line in lines):
        require(now < parsedate_to_datetime(field(lines, "Valid-Until")), "Expired Debian release")
    require(lines.count("SHA256:") == 1, "Missing Debian release digests")
    checks = []
    for line in lines[lines.index("SHA256:") + 1:]:
        if not line.startswith(" "):
            break
        checksum, size, relative = line.split()
        if relative == f"main/binary-{arch}/Packages":
            checks.append((checksum, int(size)))
    require(checks == [(sha256(raw).hexdigest(), len(raw))], "Changed Debian index")
    entries = {}
    for block in raw.split(b"\n\n"):
        name = block.partition(b"\n")[0].removeprefix(b"Package: ").decode("ascii")
        if name not in NAMES:
            continue
        fields = block.decode("utf-8").splitlines()
        filename = Path(field(fields, "Filename")).name
        version, checksum = field(fields, "Version"), field(fields, "SHA256")
        require(field(fields, "Package") == name and field(fields, "Architecture") == arch
                and re.fullmatch(r"[0-9a-f]{64}", checksum) and re.fullmatch(r"[a-zA-Z0-9.+~-]+", version)
                and filename == f"{name}_{version}_{arch}.deb", "Unexpected package record")
        require(name not in entries, "Duplicate Docker package in a suite")
        entries[name] = (version, filename, checksum)
    return entries


def merge(packages, entries):
    for name, item in entries.items():
        if name in packages:
            previous = packages[name]
            if previous[0] == item[0]:
                require(previous == item, "Conflicting Debian package hashes")
                continue
            code = subprocess.run(["dpkg", "--compare-versions", previous[0], "gt", item[0]],
                                  timeout=10, stdin=subprocess.DEVNULL).returncode
            require(code in (0, 1), "Cannot compare Debian package versions")
            if not code:
                continue
        packages[name] = item


def approved(arch, lists, work):
    require(arch in ARCHES, "Unknown Debian architecture")
    packages = {}
    now = datetime.now(timezone.utc)
    for suite in SUITES:
        archive = "debian-security" if suite == "trixie-security" else "debian"
        prefix = f"deb.debian.org_{archive}_dists_{suite}_"
        signed = verify(lists / (prefix + "InRelease"), work / (suite + ".Release"))
        index = prefix + f"main_binary-{arch}_Packages"
        matches = [lists / (index + ext) for ext in ("", ".lz4", ".xz", ".gz", ".zst")
                   if (lists / (index + ext)).is_file()]
        require(len(matches) == 1 and not matches[0].is_symlink(), "Run scripts/cache-profile for docker")
        if matches[0].name == index:
            raw = matches[0].read_bytes()
        else:
            raw = subprocess.check_output(["/usr/lib/apt/apt-helper", "cat-file", matches[0]], timeout=90,
                                          stderr=subprocess.PIPE)
        merge(packages, read_index(signed, raw, arch, suite, now))
    require(packages.keys() == NAMES, "Incomplete signed Docker package set")
    return packages


def stage(arch, source, target):
    """Read the cached image without mounting it or trusting its local checksum file."""
    require(arch in ARCHES, "Unsupported Docker architecture")
    image = source / "apps.img"
    require(image.is_file() and not image.is_symlink(), "Prepare the matching Docker profile first")
    require(not target.exists() and not target.is_symlink(), "Move the previous package set aside")
    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        work = Path(temporary)
        packages = approved(arch, source / "lists", work)
        pending = work / "packages"
        pending.mkdir()
        rows = []
        for name in sorted(NAMES):
            _, filename, checksum = packages[name]
            subprocess.run(["debugfs", "-R", f"dump /{filename} {filename}", image.resolve()],
                           cwd=pending, timeout=90, check=True, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            file = pending / filename
            require(file.is_file() and not file.is_symlink() and digest(file) == checksum,
                    f"Missing or changed Debian package {name}")
            rows.append(f"{checksum}  {filename}\n")
        (pending / "SHA256SUMS").write_text("".join(rows), encoding="ascii")
        pending.rename(target)
