"""Check selected Debian programs in a trusted live ISO without mounting or running it."""
import argparse
import json
import lzma
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import boot_inputs
import inventory as inv
from inventory import require
import iso_review
import preview
import source_archive
import source_review as review

# Only these paths may enter a debugfs command. The list covers selected
# tools in the base root, separate from the Blasto installer in the initrd.
PROGRAMS = {
    "bash": "bin/bash",
    "btrfs-progs": "bin/btrfs sbin/mkfs.btrfs",
    "coreutils": "bin/chown bin/cp bin/install bin/sync",
    "dash": "bin/dash",
    "dosfstools": "sbin/fsck.fat sbin/mkfs.fat",
    "dpkg": "bin/dpkg bin/dpkg-query",
    "fdisk": "sbin/sfdisk",
    "grub-common": "bin/grub-mkstandalone",
    "initramfs-tools-core": "bin/lsinitramfs",
    "kmod": "bin/kmod",
    "mount": "bin/mount bin/umount",
    "passwd": "sbin/chpasswd sbin/usermod",
    "python3.13-minimal": "bin/python3.13",
    "sudo": "bin/sudo",
    "systemd": "bin/systemctl bin/systemd-detect-virt",
    "tar": "bin/tar",
    "udev": "bin/udevadm",
    "util-linux": "sbin/blkid sbin/blockdev bin/findmnt bin/lsblk",
}
SETUID = {"bin/mount", "bin/umount", "bin/sudo"}
LIMIT = 16 * 1024 ** 2


def attributes(image, paths):
    directories = {"/usr", "/usr/bin", "/usr/sbin"}
    names = directories | {"/usr/" + path for path in paths}
    require(all(re.fullmatch(r"/usr(?:/s?bin(?:/[a-z][a-z0-9.-]*)?)?", p) for p in names),
            "Invalid program name")
    command = "".join("stat " + p + "\n" for p in sorted(names))
    reply = inv.capture("debugfs", "-f", "-", image, stdin=command.encode())
    sizes = {}
    seen = set()
    for block in re.split(r"(?m)^debugfs: +stat ", reply.decode("ascii"))[1:]:
        path, _, stat = block.partition("\n")
        require(path in names and path not in seen, "Ambiguous filesystem record")
        seen.add(path)
        inode = re.match(r"Inode: +[0-9]+ +Type: +(\w+) +Mode: +([0-7]+) +", stat)
        owner = re.search(r"(?m)^User: +0 +Group: +0 +(?:Project: +[0-9]+ +)?Size: +([0-9]+)$", stat)
        require(inode and owner, "Missing or unexpected owner for " + path)
        if path in directories:
            require(inode[1] == "directory" and int(inode[2], 8) == 0o755, "Unsafe tool directory")
            continue
        key = path.removeprefix("/usr/")
        mode = 0o4755 if key in SETUID else 0o755
        require(inode[1] == "regular" and int(inode[2], 8) == mode and 0 < int(owner[1]) <= LIMIT,
                "Unexpected program type, mode or size for " + path)
        sizes[key] = int(owner[1])
    require(seen == names and sizes.keys() == paths, "Incomplete filesystem records")
    return sizes


def match(stream, expected):
    """Verify the actual data members, including the package's ownership and mode."""
    found = set()
    with tarfile.open(fileobj=stream, mode="r|") as data:
        for member in data:
            path = member.name.removeprefix("./")
            if path not in expected:
                continue
            require(path not in found and member.type in (tarfile.REGTYPE, tarfile.AREGTYPE),
                    "Duplicate or indirect program in package")
            require(member.uid == member.gid == 0 and member.mode == expected[path]["mode"] and
                    member.size == expected[path]["bytes"], "Unexpected package entry for " + path)
            with data.extractfile(member) as source:
                body = source.read(LIMIT + 1)
            require(len(body) == member.size and inv.sha(body) == expected[path]["sha256"],
                    "Live program differs from Debian for " + path)
            found.add(path)
    require(found == expected.keys(), "Missing program in Debian package")


def compare(image, label, binaries, cache):
    paths = {name for group in PROGRAMS.values() for name in group.split()}
    sizes = attributes(image, paths)
    results = {}
    for name, programs in PROGRAMS.items():
        key = label, "disk", name
        with boot_inputs.verified_archive(binaries, cache, key,
                                          independent=name == "initramfs-tools-core") as checked:
            archive, package, digest = checked
            expected = {}
            for path in programs.split():
                file = "usr/" + path
                body = preview.read(image, "/" + file)
                require(len(body) == sizes[path], "Short read for " + file)
                expected[file] = {"bytes": len(body), "sha256": inv.sha(body),
                                  "mode": 0o4755 if path in SETUID else 0o755,
                                  "package": name, "version": package.version, "deb_sha256": digest}
            with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", archive], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE) as proc:
                with proc.stdout as stream:
                    match(stream, expected)
                    while stream.read(65536):
                        pass
                require(proc.wait(timeout=180) == 0, "Incomplete archive for " + name)
        results.update(expected)
    require(len(results) == len(paths), "Missing program checks")
    return results


def build(folders, indexes, cache, pairs, output):
    require(indexes and cache.is_dir() and cache.resolve() == cache, "Use signed indexes and a local cache")
    require(output.parent.resolve() == output.parent and output.name not in ("", ".", "..")
            and not os.path.lexists(output) and not output.is_relative_to(cache), "Choose a new report directory")
    binaries = review.BinaryReview()
    with tempfile.TemporaryDirectory() as tmp:
        inputs = review.collect(folders, indexes, Path(tmp) / "review", binaries)
        require(review.exit_code(inputs) == 0, "Resolve missing Debian packages before comparing programs")
    images = iso_review.media(inputs["images"], pairs)
    require(images and images.keys() == inputs["images"].keys(), "Use Core or Desktop inventories only")
    results = {}
    for label, (path, checksum) in sorted(images.items()):
        disk = [v[1] for k, v in binaries.entries.items() if k[:2] == (label, "disk")]
        with iso_review.opened(path, checksum, label, disk) as (image, _):
            programs = compare(image, label, binaries, cache)
        results[label] = {**inputs["images"][label], "iso_sha256": checksum, "programs": programs}
    summary = {"format": 1, "images": results, "indexes": inputs["indexes"],
               "records": sum(len(item["programs"]) for item in results.values()),
               "qualification": "selected Debian files only"}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp) / "report"
        candidate.mkdir()
        (candidate / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        source_archive.publish(candidate, output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", nargs="+", type=Path, help="Trusted local Core or Desktop inventories")
    parser.add_argument("--indexes", type=Path, required=True, help="Saved signed Debian indexes")
    parser.add_argument("--cache", type=Path, default=ROOT / "out/deb-cache", help="Debian package cache")
    parser.add_argument("--iso", nargs=2, metavar=("PATH", "SHA256"), action="append", required=True,
                        help="One blank-disk installer ISO and its independent checksum per inventory")
    parser.add_argument("--output", type=Path, required=True, help="New report directory")
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Use an unprivileged build account")
    os.umask(0o077)
    result = build([f.absolute() for f in args.inventory], args.indexes.absolute(), args.cache.absolute(),
                   args.iso, args.output.absolute())
    print(f"Matched {result['records']} selected Debian programs on {len(result['images'])} ISO(s).")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, EOFError, lzma.LZMAError,
            tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Program check stopped. {error}")
