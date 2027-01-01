"""Match exact inventoried source versions to authenticated Debian source files."""
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
from io import BytesIO
import json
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
import inventory
from inventory import require
from binary_review import BinaryReview

sys.path.insert(0, str(ROOT / "vm"))
from refresh import field, verify

MIRROR = "https://deb.debian.org/"
ARCHIVES = {"trixie": "debian", "trixie-updates": "debian", "trixie-security": "debian-security"}
INDEX = "main/source/Sources.xz"
SHA = re.compile("[0-9a-f]{64}")
BINARY_HEADER = "scope\tpackage\tversion\tarchitecture\tsource\tsource_version\tcopyright_sha256\tarchive_sha256"


def ordinary(path, limit):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit,
            f"Missing or invalid file {path.name}")
    return path


def rows(folder, filename, header):
    lines = ordinary(folder / filename, 16 * 1024 ** 2).read_text(encoding="utf-8").splitlines()
    require(lines and lines[0] == header, f"Unexpected {filename} header")
    for row in lines[1:]:
        require(row.count("\t") == header.count("\t"), "Unexpected inventory field count")
        yield tuple(row.split("\t"))


def requirements(folder, binaries=None):
    """Cross-check the direct and linked sets before consulting the archive."""
    summary = json.loads(ordinary(folder / "summary.json", 65536).read_bytes())
    require(isinstance(summary, dict) and summary.get("format") == 1, "Invalid inventory")
    cpu, edition = summary["cpu"], summary["profile"]
    require(cpu in ("amd64", "arm64") and edition in ("core", "desktop", "cli"), "Unexpected inventory type")
    cli = edition == "cli"
    fields = ("docker_sha256", "oci_sha256") if cli else ("disk_sha256",)
    identity = {key: summary[key] for key in fields}
    require(all(SHA.fullmatch(value) for value in identity.values()), "Missing inventory identity")
    if cli:
        require(re.fullmatch(r"sha256:[0-9a-f]{64}", summary["manifest"]), "Invalid image manifest")
        identity["manifest"] = summary["manifest"]
    primary = "container" if cli else "disk"
    scopes = {primary, "copied"} if cli else {primary, "initramfs", "uefi"}
    direct, packages = set(), set()
    records = list(rows(folder, "binary-packages.tsv", BINARY_HEADER))
    for scope, name, version, arch, src, srcver, _, _ in records:
        inventory.Package(name, version, arch, src, srcver).check(cpu)
        require(scope in scopes and (scope, name, arch) not in packages, "Unexpected binary record")
        packages.add((scope, name, arch))
        direct.add((src, srcver))
    count = sum(scope == primary for scope, _, _ in packages)
    require(count > 0 and count == summary["installed"], "Incomplete binary inventory")
    other = [(scope, name) for scope, name, _ in packages if scope != primary]
    if cli:
        require(other == [("copied", "blasto-hw")], "Missing local CLI tools")
    else:
        require(summary["boot_inputs"] == 2 and sorted(scope for scope, _ in other) == ["initramfs", "uefi"],
                "Missing UEFI or initramfs inputs")
    references = {(scope, name) for scope, name, _ in packages}
    extra = list(rows(folder, "linked-sources.tsv", "scope\tpackage\tfield\tsource\tversion"))
    require(len(extra) == summary["additional_source_references"], "Incomplete linked source inventory")
    for scope, name, kind, src, version in extra:
        require((scope, name) in references and kind in inventory.LINK_FIELDS and
                re.fullmatch(inventory.NAME, src) and re.fullmatch(inventory.VERSION, version),
                "Invalid linked source record")
        direct.add((src, version))
    listed = list(rows(folder, "source-packages.tsv", "source\tversion"))
    require(listed == sorted(direct) and len(direct) == summary["sources"], "Incomplete source inventory")
    image = f"{edition}-{cpu}"
    if binaries is not None:
        binaries.add(image, cpu, records, extra, folder)
    return image, identity, direct


def reference(release, suite, now, index=INDEX):
    lines = release.splitlines()
    require(suite in ARCHIVES and field(lines, "Origin") == "Debian" and field(lines, "Codename") == suite,
            "Unexpected Debian suite")
    date = parsedate_to_datetime(field(lines, "Date"))
    require(date <= now + timedelta(minutes=5), "Future Debian index")
    if suite != "trixie" or any(line.startswith("Valid-Until:") for line in lines):
        require(now < parsedate_to_datetime(field(lines, "Valid-Until")), "Expired Debian index")
    require(lines.count("SHA256:") == 1, "Missing Debian index digests")
    entries = {}
    plain = index.removesuffix(".xz")
    limits = {index: 64 * 1024 ** 2, plain: 256 * 1024 ** 2}
    for line in lines[lines.index("SHA256:") + 1:]:
        if not line.startswith(" "):
            break
        checksum, size, name = line.split()
        if name in limits:
            require(name not in entries and SHA.fullmatch(checksum) and 0 < int(size) <= limits[name],
                    "Invalid Debian index descriptor")
            entries[name] = checksum, int(size)
    require(entries.keys() == limits.keys(), "Missing Debian index descriptor")
    return entries[index], entries[plain]


def files(lines, name, version, suite):
    path = field(lines, "Directory")
    prefix = name[:4] if name.startswith("lib") else name[:1]
    base = "pool/updates/main" if suite == "trixie-security" else "pool/main"
    require(path == f"{base}/{prefix}/{name}", "Unexpected Debian pool directory")
    marker = "Checksums-Sha256:"
    require(lines.count(marker) == 1, "Missing source file hashes")
    found = {}
    for row in lines[lines.index(marker) + 1:]:
        if not row.startswith((" ", "\t")):
            break
        digest, size, filename = row.split()
        require(SHA.fullmatch(digest) and 0 < int(size) <= 16 * 1024 ** 3 and
                filename not in found and filename.startswith(name + "_") and
                re.fullmatch(r"[A-Za-z0-9_+.~-]{1,255}", filename), "Invalid source file record")
        found[filename] = (digest, int(size))
    expected = f"{name}_{version.split(':', 1)[-1]}.dsc"
    require([file for file in found if file.endswith(".dsc")] == [expected] and
            any(re.search(r"\.tar\.(?:gz|bz2|xz|lzma|zst)$", file) for file in found),
            "Missing exact Debian source description or source archive")
    return {file: (sha, size, f"{ARCHIVES[suite]}/{path}/{file}") for file, (sha, size) in found.items()}


def index_blocks(compressed, reference_data):
    """Stream whole records within both signed size limits. Always consume to the end."""
    packed, plain = reference_data
    require((hashlib.sha256(compressed).hexdigest(), len(compressed)) == packed,
            "Index does not match the signed metadata")
    digest, size = hashlib.sha256(), 0
    with lzma.LZMAFile(BytesIO(compressed)) as data:
        block = []
        for line in data:
            size += len(line)
            require(size <= plain[1], "Expanded index exceeds the signed size")
            digest.update(line)
            if line != b"\n":
                block.append(line)
                continue
            yield block
            block = []
        require(not block and (digest.hexdigest(), size) == plain, "Invalid expanded index")


def records(compressed, reference_data, suite, wanted):
    found = {}
    for block in index_blocks(compressed, reference_data):
        lines = b"".join(block).decode("utf-8").splitlines()
        name = field(lines, "Package")
        version = field(lines, "Version")
        key = name, version
        if key in wanted:
            require(key not in found, "Duplicate source package version")
            found[key] = files(lines, name, version, suite)
    return found


def download(base, target, maximum):
    subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https", "--retry", "2",
                    "--max-time", "180", "--max-filesize", str(maximum), "-fsSL",
                    base, "-o", target], stdin=subprocess.DEVNULL, check=True)


def indexes(dest, previous, wanted, binaries=None):
    """Verify signatures and file digests on every run, including offline replays."""
    result = {}
    for suite, archive in ARCHIVES.items():
        folder = dest / suite
        folder.mkdir()
        base = f"{MIRROR}{archive}/dists/{suite}/"

        def obtain(relative, limit, filename=None):
            target = folder / (filename or Path(relative).name)
            if previous:
                source = previous / suite / target.name
                shutil.copyfile(ordinary(source, limit), target)
            else:
                download(base + relative, target, limit)
            return ordinary(target, limit)

        signed = obtain("InRelease", 4 * 1024 ** 2)
        with tempfile.TemporaryDirectory() as tmp:
            release = verify(signed, Path(tmp) / "Release")
        now = datetime.now(timezone.utc)
        info = reference(release, suite, now)
        data = obtain(INDEX, info[0][1]).read_bytes()
        result[suite] = records(data, info, suite, wanted)
        if binaries is not None:
            for cpu in sorted(binaries.wanted):
                path = f"main/binary-{cpu}/Packages.xz"
                sizes = reference(release, suite, now, path)
                body = obtain(path, sizes[0][1], f"Packages-{cpu}.xz").read_bytes()
                binaries.check(cpu, suite, index_blocks(body, sizes))
        print(suite, "verified", len(result[suite]), "matching source versions", flush=True)
    return result


def reconcile(needs, groups):
    """An exact source record can occur in more than one authenticated suite."""
    matches, local, missing = {}, set(), set()
    for key in sorted(needs):
        if key[0] == "blasto-hw":
            local.add(key)
            continue
        for suite in ARCHIVES:
            if key not in groups[suite]:
                continue
            entries = groups[suite][key]
            if key in matches:
                _, previous = matches[key]
                require({name: data[:2] for name, data in entries.items()} ==
                        {name: data[:2] for name, data in previous.items()},
                        "Conflicting files for the same Debian source version")
            else:
                matches[key] = (suite, entries)
        if key not in matches:
            missing.add(key)
    return matches, local, missing


def report(dest, coverage, identities, groups, binaries=None):
    matches, local, missing = reconcile(coverage, groups)
    sources = ["source\tversion\tstatus\timages"]
    urls = ["source\tversion\tsuite\tsha256\tbytes\turl"]
    payloads = {}
    for key, images in sorted(coverage.items()):
        name, version = key
        if key in local:
            state = "local"
        elif key in missing:
            state = "unresolved"
        else:
            state = "indexed"
            suite, fileset = matches[key]
            for _, (sha, size, relative) in sorted(fileset.items()):
                require(payloads.setdefault(relative, (sha, size)) == (sha, size),
                        "Conflicting hashes for one archive path")
                urls.append(f"{name}\t{version}\t{suite}\t{sha}\t{size}\t{MIRROR}{relative}")
        sources.append(f"{name}\t{version}\t{state}\t{','.join(sorted(images))}")
    result = {"format": 1, "qualification": "review required", "images": identities,
              "versions": len(coverage), "indexed": len(matches), "local": len(local),
              "unresolved": len(missing), "distinct_paths": len(payloads),
              "archive_bytes": sum(size for _, size in payloads.values()),
              "indexes": {suite: hashlib.sha256((dest / "indexes" / suite / "InRelease").read_bytes()).hexdigest()
                          for suite in ARCHIVES}}
    for filename, lines in (("requirements.tsv", sources), ("source-files.tsv", urls)):
        (dest / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if binaries is not None:
        result["binary_records"] = binaries.report(dest)
    (dest / "summary.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def build(folders, previous, dest, *, with_binaries=False, check_versions=False):
    binaries = BinaryReview(check_versions=check_versions) if with_binaries or check_versions else None
    return collect(folders, previous, dest, binaries)


def collect(folders, previous, dest, binaries):
    """Keep the verified binary records available to downstream checks within this run."""
    require(not dest.exists() and not dest.is_symlink(), "Use a new output directory")
    coverage, identities = {}, {}
    for folder in folders:
        image, identity, needs = requirements(folder, binaries)
        require(image not in identities, "Duplicate edition and CPU")
        identities[image] = identity
        for key in needs:
            coverage.setdefault(key, set()).add(image)
    require(coverage, "No inventory entries")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        candidate = Path(tmp) / "report"
        inputs = candidate / "indexes"
        inputs.mkdir(parents=True)
        groups = indexes(inputs, previous, coverage, binaries)
        result = report(candidate, coverage, identities, groups, binaries)
        candidate.rename(dest)
        return result


def exit_code(result):
    """Keep the report for missing versions in either optional or required checks."""
    binaries = result.get("binary_records", {})
    if result["unresolved"] or binaries.get("unresolved"):
        return 3
    return 4 if binaries.get("version_check", {}).get("higher") else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", nargs="+", type=Path, help="Directories from the image or CLI inventory tools")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--online", action="store_true", help="Retrieve Debian metadata only")
    mode.add_argument("--indexes", type=Path, help="Recheck a saved indexes directory offline")
    parser.add_argument("--with-binaries", action="store_true",
                        help="Also match binary versions and their source fields using the same signed releases")
    parser.add_argument("--check-versions", action="store_true",
                        help="Include binary matching and flag higher versions in the signed indexes")
    parser.add_argument("--output", default=ROOT / "out/source-review", type=Path, help="New report directory")
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Use a regular build account")
    os.umask(0o077)
    (ROOT / "out").mkdir(exist_ok=True)
    result = build(args.inventory, args.indexes, args.output, with_binaries=args.with_binaries,
                   check_versions=args.check_versions)
    print(json.dumps(result, sort_keys=True))
    return exit_code(result)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, OverflowError, lzma.LZMAError,
            subprocess.SubprocessError) as error:
        sys.exit(f"Source review stopped. {error}")
