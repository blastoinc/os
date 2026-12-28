"""Select and stage a reviewed Debian sudo update for offline guest provisioning."""
import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import lzma
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
sys.path.insert(0, str(ROOT / "vm"))
from pins import ARCHES, manifest, require

CACHE = ROOT / "out/cache/security"
PINS = ROOT / "vm/security.sha256"
LIMIT = 8 * 1024**2
VERSION = r"[0-9][a-zA-Z0-9.+~-]*"


@dataclass(frozen=True)
class Package:
    version: str
    cpu: str
    sha256: str

    @property
    def name(self):
        return f"sudo_{self.version}_{self.cpu}.deb"


def reviewed(text):
    result = {}
    for digest, filename in manifest(text, 64):
        match = re.fullmatch(rf"sudo_({VERSION})_(amd64|arm64)\.deb", filename)
        require(match, "Invalid sudo filename")
        version, cpu = match.groups()
        require(cpu not in result, "Duplicate sudo package")
        result[cpu] = Package(version, cpu, digest)
    require(set(result) == set(ARCHES) and len({p.version for p in result.values()}) == 1,
            "Review one sudo version for both CPUs")
    return result


def newer(left, right):
    code = subprocess.run(["dpkg", "--compare-versions", left, "gt", right], timeout=15).returncode
    require(code in (0, 1), "Invalid Debian version comparison")
    return code == 0


def candidates(blocks, suite, cpu):
    from refresh import field

    pool = "pool/updates/main" if suite == "trixie-security" else "pool/main"
    versions = set()
    for block in blocks:
        if b"Package: sudo\n" not in block:
            continue
        lines = b"".join(block).decode().splitlines()
        version, digest = field(lines, "Version"), field(lines, "SHA256")
        require(field(lines, "Package") == "sudo" and field(lines, "Architecture") == cpu
                and re.fullmatch(VERSION, version) and version not in versions
                and re.fullmatch("[a-f0-9]{64}", digest), "Invalid sudo record")
        versions.add(version)
        item = Package(version, cpu, digest)
        size, path = int(field(lines, "Size")), field(lines, "Filename")
        require(0 < size <= LIMIT and path == f"{pool}/s/sudo/{item.name}", "Invalid sudo download")
        yield item, size, path


def select(offers, pins):
    selected, seen = {}, {}
    for item, size, url in offers:
        pair = item.cpu, item.version
        require(seen.setdefault(pair, (item.sha256, size)) == (item.sha256, size),
                "Conflicting sudo archives for the same version")
        if item.cpu not in selected or newer(item.version, selected[item.cpu][0].version):
            selected[item.cpu] = item, size, url
    require(set(selected) == set(ARCHES) and len({x[0].version for x in selected.values()}) == 1,
            "No common current sudo version")
    for cpu, (item, _, _) in selected.items():
        require(item == pins[cpu] or newer(item.version, pins[cpu].version),
                "The proposed sudo package is older or changed without a version increase")
    return selected


def proposed(pins):
    # Use exactly the same signatures, suite checks and compressed and plain
    # index digests as the source review. Read each index through to the end.
    import source_review as review

    offers = []
    with tempfile.TemporaryDirectory() as tmp:
        for suite, archive in review.ARCHIVES.items():
            base = f"{review.MIRROR}{archive}/dists/{suite}/"
            signed = Path(tmp) / (suite + ".signed")
            review.download(base + "InRelease", signed, 4 * 1024**2)
            release = review.verify(signed, Path(tmp) / suite)
            now = datetime.now(timezone.utc)
            date = parsedate_to_datetime(review.field(release.splitlines(), "Date"))
            require(now - date < timedelta(days=180), "Check unusually old Debian metadata")
            for cpu in ARCHES:
                index = f"main/binary-{cpu}/Packages.xz"
                sizes = review.reference(release, suite, now, index)
                file = Path(tmp) / f"{suite}-{cpu}.xz"
                review.download(base + index, file, sizes[0][1])
                blocks = review.index_blocks(file.read_bytes(), sizes)
                for item, size, path in candidates(blocks, suite, cpu):
                    offers.append((item, size, f"{review.MIRROR}{archive}/{path}"))
    return select(offers, pins)


def checked(path, item):
    require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= LIMIT,
            "Missing sudo archive. Run scripts/fetch")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == item.sha256, "Changed sudo archive")
    for key, wanted in (("Package", "sudo"), ("Architecture", item.cpu), ("Version", item.version)):
        value = subprocess.check_output(["dpkg-deb", "-f", path, key], timeout=30)
        require(value == (wanted + "\n").encode("ascii"), "Wrong sudo package metadata")


def cache(pins, directory):
    directory.mkdir(parents=True, exist_ok=True)
    require(not directory.is_symlink(), "Use a local security cache")
    missing = []
    for cpu, item in pins.items():
        path = directory / item.name
        require(not path.is_symlink(), "Do not redirect a sudo download")
        if path.exists():
            checked(path, item)
        else:
            missing.append(cpu)
    if not missing:
        return
    offers = proposed(pins)
    require(all(offers[cpu][0] == pins[cpu] for cpu in ARCHES),
            "A new sudo version needs review. Run python3 -I vm/sudo_update.py check")
    import source_review as review
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        for cpu in missing:
            item, size, url = offers[cpu]
            staged = Path(tmp) / item.name
            review.download(url, staged, size)
            require(staged.stat().st_size == size, "Incomplete sudo archive")
            checked(staged, item)
        for cpu in missing:
            name = pins[cpu].name
            os.link(Path(tmp) / name, directory / name)


def stage(item, directory, dest):
    """Stage only the reviewed CPU. Recheck the copy that goes into the seed."""
    require(not directory.is_symlink(), "Use a local security cache")
    source = directory / item.name
    checked(source, item)
    dest.mkdir()
    with source.open("rb") as src, (dest / "sudo.deb").open("xb") as target:
        shutil.copyfileobj(src, target)
    checked(dest / "sudo.deb", item)
    (dest / "version").write_text(item.version + "\n")
    (dest / "SHA256SUMS").write_text(item.sha256 + "  sudo.deb\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    modes.add_parser("cache")
    modes.add_parser("check")
    seed = modes.add_parser("stage")
    seed.add_argument("cpu", choices=ARCHES)
    seed.add_argument("dest", type=Path)
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Use an unprivileged build account")
    pins = reviewed(PINS.read_text())
    if args.action == "check":
        choices = proposed(pins)
        for cpu in ARCHES:
            item = choices[cpu][0]
            print(f"{item.sha256}  {item.name}")
        return 3 if any(choices[c][0] != pins[c] for c in ARCHES) else 0
    if args.action == "cache":
        cache(pins, CACHE)
    else:
        stage(pins[args.cpu], CACHE, args.dest)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, OverflowError, lzma.LZMAError, subprocess.SubprocessError) as error:
        sys.exit(f"Cannot prepare the reviewed sudo update. {error}")
