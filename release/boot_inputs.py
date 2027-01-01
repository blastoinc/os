"""Trace the live kernel, BusyBox and early modules to authenticated Debian packages."""
import argparse
from contextlib import contextmanager
from email.parser import Parser
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import inventory as inv
from inventory import require
import early_files
import boot_loader
import iso_review
import preview
import source_archive
import source_review as review

MIB = 1024 ** 2
HEADER = "image\tfile\tbytes\tsha256\tpackage\tversion\tdeb_sha256\tpackage_file"


def package_files(stream, kernel, files):
    """Read only the requested regular archive members. Never install a package or load a module."""
    found = {}
    directory = f"usr/lib/modules/{kernel}/kernel/"
    with tarfile.open(fileobj=stream, mode="r|") as data:
        for item in data:
            path = item.name.removeprefix("./")
            if kernel is None and path == "usr/bin/busybox":
                key = "bin/busybox"
            elif kernel is not None and path == "boot/vmlinuz-" + kernel:
                key = "vmlinuz"
            elif kernel is not None and path.startswith(directory) and path.endswith(".ko.xz"):
                name = Path(path).name.removesuffix(".ko.xz").replace("-", "_")
                key = "modules/" + name + ".ko"
                if key not in files:
                    continue
                require(re.fullmatch(r"[A-Za-z0-9_./+-]+", path) and
                        not {"", ".", ".."}.intersection(path.split("/")), "Unexpected module path")
            else:
                continue
            require(key in files and key not in found and item.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                    and 0 < item.size <= 96 * MIB, f"Expected one regular archive member for {key}")
            with data.extractfile(item) as handle:
                body = handle.read()
            if key.startswith("modules/"):
                decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128 * MIB)
                body = decoder.decompress(body, max_length=len(files[key]) + 1)
                require(decoder.eof and not decoder.unused_data, f"Incomplete or oversized module {key}")
            require(body == files[key], f"Live file differs from the Debian package for {key}")
            found[key] = path
    require(found.keys() == files.keys(), "Missing startup file in the Debian archive")
    return found


@contextmanager
def verified_archive(binaries, cache, identity, *, independent=False):
    require(identity in binaries.entries, "Missing boot package record")
    cpu, pkg, pin = binaries.entries[identity]
    indexed, sha, size = binaries.archives[pkg.name, pkg.version, pkg.arch]
    # Only the architecture-independent lsinitramfs script uses an all package.
    if independent:
        require(identity[1:] == ("disk", "initramfs-tools-core"), "Unexpected independent package")
    require(pkg == indexed and cpu == identity[0].split("-")[1] and pkg.name == identity[2] and
            pkg.arch == ("all" if independent else cpu) and
            (pin == sha or (not pin and identity[1] == "disk")) and
            review.SHA.fullmatch(sha) and 0 < int(size) <= 256 * MIB, "Unexpected boot package record")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "input.deb"
        shutil.copyfile(review.ordinary(cache / sha, int(size)), archive)
        with archive.open("rb") as src:
            require(archive.stat().st_size == int(size) and hashlib.file_digest(src, "sha256").hexdigest() == sha,
                    f"Changed package for {pkg.name}")
        control = Parser().parsestr(inv.capture("dpkg-deb", "--field", archive).decode())
        require(not control.defects and inv.control_package(control, cpu) == pkg,
                f"Unexpected control metadata for {pkg.name}")
        yield archive, pkg, sha


def compare_archive(binaries, cache, identity, kernel, files):
    with verified_archive(binaries, cache, identity) as (archive, pkg, sha):
        with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", archive], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE) as proc:
            with proc.stdout as stream:
                names = package_files(stream, kernel, files)
                while stream.read(65536):
                    pass
            require(proc.wait(timeout=180) == 0, f"Incomplete archive for {pkg.name}")
    return {key: (pkg.name, pkg.version, sha, name) for key, name in names.items()}


def compare(label, path, checksum, binaries, cache, init, *, uefi, installer=False, windows=False):
    cpu = label.split("-")[1]
    disk = {k: v[1] for k, v in binaries.entries.items() if k[:2] == (label, "disk")}
    kernels = [k for k in disk if re.fullmatch(r"linux-image-[0-9][0-9a-zA-Z.+~-]+-" + cpu, k[2])]
    require(len(kernels) == 1, "Expected one installed kernel for " + cpu)
    key = kernels[0]
    kernel = key[2].removeprefix("linux-image-")
    grub = {}

    def rebuild(volume):
        # Use the label of the verified ISO copy. The preview reader checks
        # the same label against its kernel, initramfs and compressed root.
        identity = (label, "uefi", f"grub-efi-{cpu}-bin")
        with verified_archive(binaries, cache, identity) as (archive, package, sha):
            loader, report = boot_loader.rebuild(archive, cpu, label.split("-")[0], package, sha, volume)
        grub.update(report)
        return loader

    with iso_review.opened(path, checksum, label, disk.values(), expected_loader=rebuild if uefi else None,
                           windows=windows) as (image, folder):
        linux = review.ordinary(folder / "vmlinuz", 96 * MIB).read_bytes()
        require(linux == preview.read(image, "/boot/vmlinuz-" + kernel), "Kernel differs from the live root")
        items = early_files.entries(folder / "initrd")
        early, order = early_files.checked(items, init)
        if installer or windows:
            import installer_files
            stage = installer_files.verify(items, early, cpu, label.split("-")[0], windows=windows)
        del items
        initrd_hash = preview.digest(folder / "initrd")

    # Follow the actual insmod order, which can differ between architectures.
    busybox = {"bin/busybox": early.pop("bin/busybox")}
    parts = {"vmlinuz": linux, **early}
    matches = compare_archive(binaries, cache, key, kernel, parts)
    matches.update(compare_archive(binaries, cache, (label, "initramfs", "busybox-static"), None, busybox))
    rows = ["\t".join((label, name, str(len(body)), inv.sha(body), *matches[name]))
            for name, body in {**busybox, **parts}.items()]
    details = {"iso_sha256": checksum, "kernel": kernel, "initrd_sha256": initrd_hash,
               "load_sha256": inv.sha(order), "modules": len(early)}
    if uefi:
        require(grub, "Missing boot loader comparison")
        details["uefi"] = grub
    if windows:
        stage["target"] = "windows"
    if installer or windows:
        details["installer"] = stage
    return rows, details


def build(folders, indexes, cache, args, output, *, uefi=False, installer=False, windows=False):
    require(not (installer and windows), "Choose the blank-disk or Windows installer check")
    require(indexes and cache.is_dir() and cache.resolve() == cache, "Use signed indexes and a local cache")
    require(output.parent.resolve() == output.parent and output.name not in ("", ".", "..")
            and not os.path.lexists(output) and not output.is_relative_to(cache), "Choose a new report directory")
    binaries = review.BinaryReview()
    with tempfile.TemporaryDirectory() as tmp:
        inputs = review.collect(folders, indexes, Path(tmp) / "review", binaries)
        require(review.exit_code(inputs) == 0, "Resolve missing Debian packages before checking boot files")
    images = iso_review.media(inputs["images"], args)
    require(images and images.keys() == inputs["images"].keys(), "Use Core or Desktop inventories only")
    init = (ROOT / "live/init").read_bytes()
    rows, results = [HEADER], {}
    for label, (path, checksum) in sorted(images.items()):
        lines, details = compare(label, path, checksum, binaries, cache, init, uefi=uefi,
                                 installer=installer, windows=windows)
        rows.extend(lines)
        results[label] = {**inputs["images"][label], **details}
    table = ("\n".join(rows) + "\n").encode("ascii")
    summary = {"format": 1, "images": results, "indexes": inputs["indexes"], "init_sha256": inv.sha(init),
               "records": len(rows) - 1, "table_sha256": inv.sha(table), "qualification": "review required"}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp) / "report"
        candidate.mkdir()
        (candidate / "boot-inputs.tsv").write_bytes(table)
        (candidate / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        source_archive.publish(candidate, output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", nargs="+", type=Path, help="Trusted local Core or Desktop inventories")
    parser.add_argument("--indexes", type=Path, required=True, help="Saved signed Debian indexes")
    parser.add_argument("--cache", type=Path, default=ROOT / "out/deb-cache", help="Debian package cache")
    parser.add_argument("--iso", nargs=2, metavar=("PATH", "SHA256"), action="append", required=True,
                        help="One ISO and its known checksum per inventory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--installer", action="store_true",
                      help="Also stage and compare the standard installer for a blank disk")
    mode.add_argument("--windows-installer", action="store_true",
                      help="Require dedicated dual-boot ISOs and compare their live installer files")
    parser.add_argument("--uefi", action="store_true",
                        help="Also rebuild and compare the complete live UEFI application")
    parser.add_argument("--output", required=True, type=Path, help="New local report directory")
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Use an unprivileged build account")
    os.umask(0o077)
    summary = build([p.absolute() for p in args.inventory], args.indexes, args.cache.absolute(),
                    args.iso, args.output.absolute(), uefi=args.uefi, installer=args.installer,
                    windows=args.windows_installer)
    count = len(summary["images"])
    if args.installer or args.windows_installer:
        total = sum(len(img["installer"]["files"]) for img in summary["images"].values())
        print(f"Verified {total} staged installer files and the live archive layout.")
    if args.uefi:
        print(f"Reproduced {count} UEFI boot program{'s' if count != 1 else ''} byte for byte.")
    print(f"Matched {summary['records']} Debian startup files on {count} image{'s' if count != 1 else ''}. "
          "Distribution review is still required.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, EOFError, lzma.LZMAError,
            tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Boot file check stopped. {error}")
