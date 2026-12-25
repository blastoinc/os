"""Parse the two reviewed Debian manifests for every build step."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import sys

ARCHES = ("amd64", "arm64")
POOLS = {"hello": "h/hello", "btrfs-progs": "b/btrfs-progs",
         "liblzo2-2": "l/lzo2", "libreiserfscore0t64": "r/reiserfsprogs"}
REVISION = r"[0-9]{8}-[0-9]+"
VERSION = r"[a-zA-Z0-9.+~-]+"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def manifest(text, width):
    for line in text.splitlines():
        digest, space, name = line.partition("  ")
        require(space and re.fullmatch(f"[0-9a-f]{{{width}}}", digest), "Invalid digest record")
        yield digest, name


def images(text):
    pins = {}
    for digest, name in manifest(text, 128):
        match = re.fullmatch(rf"debian-13-generic-(amd64|arm64)-({REVISION})\.qcow2", name)
        require(match, f"Invalid Debian generic image name {name!r}")
        cpu, revision = match.groups()
        require(cpu not in pins, f"Duplicate image for {cpu}")
        pins[cpu] = (digest, name, f"{revision}/{name}")
    require(pins.keys() == set(ARCHES), "Require both Debian images")
    require(len({remote.split('/')[0] for _, _, remote in pins.values()}) == 1,
            "Use one Debian cloud revision for both CPUs")
    return pins


def package_path(package, arch, name, pools=POOLS):
    require(arch in ARCHES and package in pools and
            re.fullmatch(rf"{re.escape(package)}_{VERSION}_{arch}\.deb", name),
            f"Unexpected package or CPU {name!r}")
    return f"pool/main/{pools[package]}/{name}"


def packages(text):
    seen = set()
    pins = []
    for digest, name in manifest(text, 64):
        if name == "InRelease":
            key = name
            remote = "dists/trixie/InRelease"
        else:
            arch, _, filename = name.partition("/")
            require(arch in ARCHES, f"Unexpected CPU for {name!r}")
            if filename == "Packages.xz":
                key = name
                remote = f"dists/trixie/main/binary-{arch}/Packages.xz"
            else:
                package = filename.partition("_")[0]
                key = f"{arch}/{package}"
                remote = package_path(package, arch, filename)
        require(key not in seen, f"Duplicate pin for {key}")
        seen.add(key)
        pins.append((digest, name, remote))
    expected = {"InRelease"} | {f"{a}/{p}" for a in ARCHES for p in (*POOLS, "Packages.xz")}
    require(seen == expected, f"Missing Debian pins: {sorted(expected - seen)}")
    return pins


def seed(pins, cache, arch, dest):
    for digest, name, remote in pins:
        if name != "InRelease" and not name.startswith(arch + "/"):
            continue
        path = dest / remote
        path.parent.mkdir(parents=True, exist_ok=True)
        with (cache / name).open("rb") as src, path.open("xb") as out:
            shutil.copyfileobj(src, out)
        with path.open("rb") as copied:
            require(hashlib.file_digest(copied, "sha256").hexdigest() == digest, f"Stale cache for {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(required=True, dest="action")
    modes.add_parser("images")
    modes.add_parser("packages")
    modes.add_parser("image").add_argument("arch", choices=ARCHES)
    copy = modes.add_parser("seed")
    copy.add_argument("arch", choices=ARCHES)
    copy.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.action in ("image", "images"):
        cloud = images(Path("vm/images.sha512").read_text())
        if args.action == "image":
            print(cloud[args.arch][1])
            return
        pins = cloud.values()
    else:
        pins = packages(Path("vm/sources.sha256").read_text())
        if args.action == "seed":
            seed(pins, Path("out/cache"), args.arch, args.destination)
            return
    for pin in pins:
        print(*pin)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(f"Cannot read reviewed Debian inputs. {error}")
