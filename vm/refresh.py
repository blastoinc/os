"""Generate candidate manifests in out/ without editing tracked inputs."""
import argparse
from datetime import datetime, timedelta, timezone
import difflib
from email.utils import parsedate_to_datetime
import hashlib
import lzma
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from pins import ARCHES, POOLS, REVISION, images, packages, package_path, require

MIRROR = "https://deb.debian.org/debian/dists/trixie"
CLOUD = "https://cloud.debian.org/images/cloud/trixie"
KEYRING = "/usr/share/keyrings/debian-archive-keyring.pgp"


def get(url, dest):
    subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                    "--max-time", "180", "--retry", "3", url, "-o", dest], check=True)
    return dest


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path, dest):
    subprocess.run(["sqv", "--keyring", KEYRING, "--cleartext", "--output", dest, path],
                   stdout=sys.stderr, check=True)
    return dest.read_text()


def field(lines, key):
    values = [s.removeprefix(key + ": ") for s in lines if s.startswith(key + ": ")]
    require(len(values) == 1, f"Missing or duplicate {key}")
    return values[0]


def release(text, now):
    lines = text.splitlines()
    require(field(lines, "Origin") == "Debian" and field(lines, "Codename") == "trixie" and
            field(lines, "Version").split(".")[0] == "13", "Expected Debian 13 (trixie)")
    date = parsedate_to_datetime(field(lines, "Date"))
    require(date <= now + timedelta(minutes=5), "Future Debian metadata")
    if any(x.startswith("Valid-Until:") for x in lines):
        require(now < parsedate_to_datetime(field(lines, "Valid-Until")), "Expired Debian metadata")
    require(lines.count("SHA256:") == 1, "Missing SHA256 index")
    found = {}
    for line in lines[lines.index("SHA256:") + 1:]:
        if not line.startswith(" "):
            break
        sha, size, path = line.split()
        if path in {f"main/binary-{a}/Packages.xz" for a in ARCHES}:
            require(re.fullmatch("[a-f0-9]{64}", sha) and path not in found and int(size) > 0,
                    f"Invalid digest record for {path}")
            found[path] = sha, int(size)
    require(len(found) == len(ARCHES), "Missing architecture index")
    return date, found


def records(path, arch, expected, pools=POOLS):
    require((digest(path), path.stat().st_size) == expected, f"Index mismatch for {arch}")
    wanted = set(pools)
    found = {}
    with lzma.open(path, "rt") as index:
        lines = []
        for line in index:
            if line.strip():
                lines.append(line.rstrip())
                continue
            name = field(lines, "Package")
            if name in wanted:
                filename = field(lines, "Filename")
                sha = field(lines, "SHA256")
                base = Path(filename).name
                require(field(lines, "Architecture") == arch and name not in found and
                        re.fullmatch("[a-f0-9]{64}", sha) and filename == package_path(name, arch, base, pools),
                        f"Invalid or duplicate package {name}")
                found[name] = f"{sha}  {arch}/{base}"
            lines = []
    require(set(found) == wanted, f"Missing packages for {arch}: {sorted(wanted - set(found))}")
    return found


def sources(tmp, online):
    cache = Path("out/cache")
    signed = get(f"{MIRROR}/InRelease", tmp / "InRelease") if online else cache / "InRelease"
    now = datetime.now(timezone.utc)
    date, indexes = release(verify(signed, tmp / "Release"), now)
    if online:
        require(now - date < timedelta(days=180), "Check unusually old upstream metadata manually")
        # Refuse to move backward from the reviewed mirror when a local baseline is present.
        old = cache / "InRelease"
        if old.is_file():
            pins = packages(Path("vm/sources.sha256").read_text())
            if (digest(old), "InRelease", "dists/trixie/InRelease") in pins:
                before = verify(old, tmp / "baseline")
                require(date >= parsedate_to_datetime(field(before.splitlines(), "Date")),
                        "Proposed upstream release is older than the cached baseline")
    lines = [f"{digest(signed)}  InRelease"]
    selected = {}
    for arch in ARCHES:
        path = f"main/binary-{arch}/Packages.xz"
        entry = indexes[path]
        index = get(f"{MIRROR}/{path}", tmp / f"{arch}.xz") if online else cache / arch / "Packages.xz"
        selected[arch] = records(index, arch, entry)
        lines.append(f"{entry[0]}  {arch}/Packages.xz")
    lines.extend(selected[a]["hello"] for a in ARCHES)
    lines.extend(selected[a][p] for a in ARCHES for p in POOLS if p != "hello")
    text = "\n".join(lines) + "\n"
    packages(text)
    return text


def cloud(tmp, revision):
    require(re.fullmatch(REVISION, revision), "Use a dated Debian cloud image revision")
    sums = get(f"{CLOUD}/{revision}/SHA512SUMS", tmp / "SHA512SUMS")
    expected = {f"debian-13-generic-{a}-{revision}.qcow2" for a in ARCHES}
    lines = []
    for line in sums.read_text().splitlines():
        digest, name = line.split()
        if name.lstrip("*") in expected:
            lines.append(f"{digest}  {name.lstrip('*')}")
    text = "\n".join(lines) + "\n"
    images(text)
    print("Debian cloud SHA512SUMS fetched over HTTPS. Independently review both image digests.")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true", help="reconstruct from scripts/fetch cache")
    mode.add_argument("--online", action="store_true", help="check Debian 13 main for both CPUs")
    parser.add_argument("--cloud", metavar="YYYYMMDD-N", help="also propose an explicit cloud revision")
    parser.add_argument("--check", action="store_true", help="return 3 if reviewed inputs differ")
    args = parser.parse_args()
    if args.cloud and (args.offline or not re.fullmatch(REVISION, args.cloud)):
        parser.error("--cloud requires --online and a dated revision")
    Path("out").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as stage:
        tmp = Path(stage)
        generated = {"vm/sources.sha256": sources(tmp, args.online)}
        if args.cloud:
            generated["vm/images.sha512"] = cloud(tmp, args.cloud)
    output = Path(tempfile.mkdtemp(prefix="refresh-", dir="out"))
    changed = False
    for name, text in generated.items():
        dest = output / name
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(text)
        before = Path(name).read_text()
        changed |= before != text
        sys.stdout.writelines(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                                                   fromfile=name, tofile=str(dest)))
    print("Changes proposed." if changed else "Inputs match.", "Candidate directory", output)
    if changed and args.check:
        sys.exit(3)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, lzma.LZMAError) as error:
        sys.exit(f"Refresh refused. {error}")
