"""Prepare one standard local ISO for a private VM trial on a second computer."""
import argparse
import fcntl
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
sys.path.insert(0, str(ROOT / "live"))
import inventory
import portable
import network_defaults
from audit import audit, check_installer_paths, read
from inventory import capture
from source import verify, require

OUT = ROOT / "out"
FILES = {"/blasto/initrd", "/blasto/system.squashfs", "/blasto/vmlinuz"}
EFI = {"amd64": ("BOOTX64.EFI", b"\x64\x86"), "arm64": ("BOOTAA64.EFI", b"\x64\xaa")}
EMPTY = {"/etc/fstab", "/etc/machine-id"}
FRESH = {"/etc/cloud/cloud-init.disabled", "/etc/netplan/90-blasto.yaml", "/home/blasto/.profile"}
ABSENT = {"/var/lib/systemd/random-seed", "/var/log/blasto-setup.log", "/home/blasto/.cache",
          "/home/blasto/.Xauthority", "/root/.ssh", "/etc/apt/auth.conf", "/var/lib/cloud/instance",
          "/boot/grub/grub.cfg", "/etc/ssh/ssh_host_ed25519_key"}


def digest(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size > 0, "Expected a local file")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_iso(folder, dest, name):
    iso = folder / name
    proof = folder / (name + ".sha256")
    require(proof.is_file() and not proof.is_symlink(), "Missing local checksum")
    manifest = proof.read_bytes()
    require(iso.is_file() and not iso.is_symlink(), "Use an ordinary ISO in the build folder")
    target = dest / name
    with iso.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    checksum = digest(target)
    require(manifest == f"{checksum}  {name}\n".encode(), "Stale or incorrect ISO checksum")
    return target, checksum


def live_volume(hashes):
    """Match scripts/iso using the three complete payload digests in file name order."""
    names = ("initrd", "system.squashfs", "vmlinuz")
    require(set(hashes) == set(names) and
            all(re.fullmatch("[a-f0-9]{64}", hashes[n]) for n in names), "Invalid live file digests")
    records = "".join(f"{hashes[n]}  {n}\n" for n in names)
    return "BLASTO_LIVE_" + hashlib.sha256(records.encode("ascii")).hexdigest()[:20].upper()


def volume_id(metadata):
    labels = [line.partition(":")[2].strip(" ") for line in metadata.splitlines()
              if re.match(r"^Volume Id +:", line)]
    require(len(labels) == 1 and re.fullmatch(r"BLASTO_LIVE_[A-F0-9]{20}", labels[0]),
            "Expected one Blasto live volume ID")
    return labels[0]


def check_volume(folder, volume):
    hashes = {name: digest(folder / name) for name in ("initrd", "system.squashfs", "vmlinuz")}
    require(live_volume(hashes) == volume, "Boot files and live root do not match the ISO volume ID")


def layout(entries, regular, metadata, size):
    # xorriso quotes each path. Additional files, even an unused private bundle,
    # make the entire image ineligible for a standard test kit.
    for listing, names in ((entries, FILES | {"/", "/blasto", "/boot.catalog"}), (regular, FILES)):
        require(sorted(listing.splitlines()) == sorted(f"'{path}'" for path in names),
                "Use standard media with no optional bundles or extra files")
    volume_id(metadata)
    records = [line.partition(":")[2].split() for line in metadata.splitlines()
               if line.startswith("El Torito boot img")]
    require(len(records) == 1 and len(records[0]) == 8 and
            records[0][:4] == ["1", "UEFI", "y", "none"] and records[0][6] == "32768",
            "Expected a single 16 MiB UEFI boot image")
    offset = int(records[0][7]) * 2048
    require(0 < offset <= size - 16 * 1024 * 1024, "Invalid boot image offset")
    return offset


def check_loader(data, arch, *, expected=None):
    require(len(data) >= 64 and data[:2] == b"MZ", "Missing UEFI executable")
    start = int.from_bytes(data[60:64], "little")
    require(start >= 64 and data[start:start + 6] == b"PE\0\0" + EFI[arch][1],
            "Wrong CPU for the UEFI loader")
    if expected is not None:
        require(data == expected, "The UEFI application differs from the local GRUB rebuild")


TARGET = "install/usr/lib/blasto-live/target-kind"
DUAL = {
    "install/usr/lib/blasto/windows-action", "install/usr/lib/blasto-live/windows_disk.py",
    "install/usr/lib/blasto-live/windows_install.py", "install/usr/lib/blasto-live/windows_uefi.py",
}


# The transfer guide describes the owner's last setup step. Check its files in
# the installed payload, not just the graphical installer in the live session.
OWNER_TOOLS = (
    "usr/bin/blasto-apps", "usr/lib/blasto/common-app", "usr/lib/blasto/common_apps.py",
    "usr/lib/blasto/install-common", "usr/lib/blasto/common.list",
)
OWNER_DESKTOP = (
    "usr/lib/blasto/common_gui.py", "usr/lib/blasto/common_desktop.py",
    "usr/local/share/applications/blasto-apps.desktop", "etc/xdg/autostart/blasto-welcome.desktop",
)
OWNER_CORE = ("etc/profile.d/blasto-apps.sh",)


def check_common_apps(names, profile):
    require(profile in ("desktop", "core"), "Unknown owner profile")
    expected = OWNER_TOOLS + (OWNER_DESKTOP if profile == "desktop" else OWNER_CORE)
    for path in OWNER_TOOLS + OWNER_DESKTOP + OWNER_CORE:
        count = names.count("install/usr/lib/blasto-live/installed/" + path)
        require(count == int(path in expected) and "install/" + path not in names,
                "Check the Common Apps files for this edition and rebuild the ISO. See " + path)


def verify_common_apps(initrd, arch, profile):
    """Compare each staged owner file without unpacking or executing media contents."""
    require(arch in EFI and profile in ("desktop", "core"), "Unknown owner build")
    listing = capture("cpio", "-itv", "--numeric-uid-gid", "--quiet", stdin=initrd).decode().splitlines()
    for path in OWNER_TOOLS + (OWNER_DESKTOP if profile == "desktop" else OWNER_CORE):
        leaf = Path(path).name
        original = OUT / ("common-app-" + arch) if leaf == "common-app" else ROOT / "installer" / leaf
        require(original.is_file() and not original.is_symlink() and 0 < original.stat().st_size <= 8 * 1024**2,
                "Keep the original build inputs for " + path)
        data = original.read_bytes()
        if leaf == "common-app":
            # A mixed build could copy the same wrong program into both places.
            machine = {"amd64": 62, "arm64": 183}[arch]
            require(len(data) >= 64 and data[:7] == b"\x7fELF\x02\x01\x01" and
                    int.from_bytes(data[18:20], "little") == machine,
                    "Rebuild the native Common Apps catalog for " + arch)
        mode = "-rwxr-xr-x" if leaf in ("blasto-apps", "install-common", "common-app") else "-rw-r--r--"
        item = "install/usr/lib/blasto-live/installed/" + path
        rows = [line.split() for line in listing if line.endswith(" " + item)]
        # Ignore cpio's calendar fields. Check the exact permissions, single
        # hard link, root ownership and byte count before reading the contents.
        require(len(rows) == 1 and rows[0][:5] == [mode, "1", "0", "0", str(len(data))],
                "Unexpected owner file metadata for " + path)
        actual = capture("cpio", "-i", "--quiet", "--to-stdout", item, stdin=initrd)
        require(actual == data, "The ISO and local Common Apps build differ for " + path)


def check_initrd(names, profile, *, windows=False, kind=None):
    check_installer_paths(names)
    check_common_apps(names, profile)
    require(all(names.count(name) == int(windows) for name in DUAL), "Wrong installer for this kit")
    # Standard ISOs built before the Windows installer have no mode file.
    if windows or TARGET in names or kind is not None:
        require(names.count(TARGET) == 1 and kind == (b"windows\n" if windows else b"blank\n"),
                "Unexpected installation target")
    require(not any(n.lower().endswith((".efi", ".exe")) for n in names),
            "Never put setup executables or EFI test programs in the initramfs")
    require(not any(n.endswith("/product-test-ca.pem") for n in names),
            "Do not export media prepared for the isolated product download test.")
    require("install/usr/lib/blasto-live/products.json" not in names,
            "Build a standard ISO without optional product metadata before export")
    for path in ("init", "bin/busybox", "install/usr/bin/blasto-install", "install/usr/bin/blasto-guest",
                 "install/usr/lib/blasto-live/guest_report.py", "install/usr/lib/blasto/guest-check"):
        require(names.count(path) == 1, "Missing or duplicate live installer file")
    require(names.count("install/usr/bin/blasto-installer") == int(profile == "desktop"),
            "Unexpected desktop installer for this edition")
    require(names.count("install/usr/local/share/applications/blasto-guest.desktop") == int(profile == "desktop"),
            "Unexpected VM check menu entry for this edition")


def payload(iso, arch, profile, scratch, *, windows=False, expected_loader=None):
    """Check the optical layout, loader and installer before opening the root filesystem."""
    require(iso.is_file() and not iso.is_symlink(), "Inspect a staged ISO file")
    # A tempfile under /dev/shm is a regular file. Explicitly select file
    # input so xorriso does not treat the path as an optical drive address.
    command = ["xorriso", "-report_about", "SORRY", "-indev", "stdio:" + str(iso)]
    entries = capture(*command, "-find", "/", "-exec", "echo", "--").decode()
    regular = capture(*command, "-find", "/", "-type", "f", "-exec", "echo", "--").decode()
    metadata = capture(*command, "-pvd_info", "-report_el_torito", "plain").decode()
    offset = layout(entries, regular, metadata, iso.stat().st_size)
    drive = f"{iso}@@{offset}"
    fallback = "::/EFI/BOOT/" + EFI[arch][0]
    require(capture("mdir", "-b", "-i", drive, "::/EFI/BOOT").decode().splitlines() == [fallback],
            "Unexpected EFI boot directory")
    volume = volume_id(metadata)
    if callable(expected_loader):
        expected_loader = expected_loader(volume)
    check_loader(capture("mtype", "-i", drive, fallback), arch, expected=expected_loader)
    media = scratch / "media"
    capture(*command, "-osirrox", "on", "-extract", "/blasto", media)
    check_volume(media, volume)
    with gzip.open(media / "initrd", "rb") as stream:
        initrd = stream.read()
    names = capture("cpio", "-it", "--quiet", stdin=initrd).decode().splitlines()
    kind = capture("cpio", "-i", "--to-stdout", "--quiet", TARGET, stdin=initrd) if TARGET in names else None
    check_initrd(names, profile, windows=windows, kind=kind)
    verify_common_apps(initrd, arch, profile)
    return media


def extract(iso, arch, profile, scratch, *, windows=False, expected_loader=None):
    media = payload(iso, arch, profile, scratch, windows=windows, expected_loader=expected_loader)
    root = scratch / "base"
    squash = media / "system.squashfs"
    capture("unsquashfs", "-no-progress", "-processors", "2", "-d", root, squash)
    squash.unlink()
    image = root / "root.img"
    require(list(root.iterdir()) == [image] and image.is_file() and not image.is_symlink(),
            "Unexpected live filesystem contents")
    capture("e2fsck", "-nf", image)
    check_system(image, profile)
    return image


def check_fresh(records):
    require(set(records) == EMPTY | FRESH and all(v[0] == "regular" for v in records.values())
            and all(records[p][1] == 0 for p in EMPTY),
            "Unexpected initial guest state. Rebuild standard media from a dedicated clean guest")


def check_system(image, profile):
    check_fresh(inventory.stat_paths(image, EMPTY | FRESH | ABSENT))
    network_defaults.check(image, profile)


def inspect(folder, dest, iso, arch, profile, kernel, scratch, *, windows=False):
    disk = folder / f"{profile}.qcow2"
    listing = folder / "packages.tsv"
    state = scratch / "original"
    original = scratch / "build.img"
    capture("qemu-img", "convert", "--image-opts", "-O", "raw",
            "driver=raw,offset=134217728,file.driver=qcow2,file.file.driver=file,file.file.filename=" +
            str(disk).replace(",", ",,"), original)
    audit("before", original, state, profile, arch, listing)
    original.unlink()
    image = extract(iso, arch, profile, scratch, windows=windows)
    audit("after", image, state)
    require((scratch / "media/vmlinuz").read_bytes() == read(image, "/boot/vmlinuz-" + kernel),
            "Live kernel differs from guest")
    (scratch / "status").write_bytes(read(image, "/var/lib/dpkg/status"))
    packages = inventory.installed(scratch, listing.read_text(), arch)
    docs = inventory.notices(image, packages, scratch)
    tools = inventory.boot_inputs(arch, ROOT / "live/boot.sha256", OUT / "cache" / f"boot-{arch}")
    output = dest / "inventory"
    output.mkdir()
    info = inventory.report(output, arch, profile, digest(disk), packages, docs, tools)
    require(not info["missing_notices"], "Incomplete package notices")
    (dest / "packages.tsv").write_bytes(listing.read_bytes())


def finish(dest, iso, checksum, arch, profile, *, windows=False):
    template = "WINDOWS.txt" if windows else "PREVIEW.txt"
    guide = (ROOT / "release" / template).read_text().format(
        arch=arch, profile=profile, iso=iso.name, checksum=checksum,
        platform=("Intel or AMD x86-64" if arch == "amd64" else "64-bit ARM, including Apple silicon VMs"))
    (dest / "README.txt").write_text(guide)
    for name in ("LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md"):
        shutil.copyfile(ROOT / name, dest / name)
    paths = sorted((p for p in dest.rglob("*") if not p.is_dir()), key=lambda p: p.relative_to(dest).as_posix())
    hashes = {p: digest(p) for p in paths}
    require(hashes[iso] == checksum, "ISO changed during inspection")
    (dest / "SHA256SUMS").write_text("".join(f"{h}  {p.relative_to(dest)}\n" for p, h in hashes.items()))
    hashes[dest / "SHA256SUMS"] = digest(dest / "SHA256SUMS")
    return {p.relative_to(dest).as_posix(): h for p, h in hashes.items()}


def build(arch, profile, *, as_zip=False):
    require(os.geteuid() != 0, "Use an unprivileged Linux build account")
    require(arch in EFI and profile in ("desktop", "core"), "Unknown guest CPU or edition")
    folder = OUT / (arch if profile == "core" else f"desktop-{arch}")
    previews = OUT / "previews"
    output = previews / (f"blasto-{profile}-{arch}-preview.zip" if as_zip else f"{profile}-{arch}")
    name = f"blasto-{profile}-{arch}.iso"
    require(folder.is_dir() and folder.resolve() == folder, "Use the local ISO build directory")
    previews.mkdir(exist_ok=True)
    require(previews.is_dir() and previews.resolve() == previews, "Expected a local output directory")
    lock = folder / "vm.lock"
    require(lock.is_file() and not lock.is_symlink(), "Expected an idle local build")
    with lock.open("r") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not output.exists() and not output.is_symlink(), "Move the previous preview aside")
        kernel = verify(folder, profile, arch)
        with TemporaryDirectory(dir=previews) as stage, TemporaryDirectory() as temp:
            dest = Path(stage) / "kit"
            dest.mkdir()
            iso, checksum = copy_iso(folder, dest, name)
            inspect(folder, dest, iso, arch, profile, kernel, Path(temp).resolve())
            hashes = finish(dest, iso, checksum, arch, profile)
            require(not output.exists() and not output.is_symlink(), "Preview destination changed")
            if as_zip:
                portable.write(dest, name, hashes, output)
            else:
                dest.rename(output)
    return output, checksum


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=tuple(EFI))
    parser.add_argument("profile", choices=("desktop", "core"))
    parser.add_argument("--zip", action="store_true", help="Write one verified ZIP for a private VM test")
    args = parser.parse_args()
    try:
        path, checksum = build(args.arch, args.profile, as_zip=args.zip)
        if args.zip:
            print(f"ZIP SHA-256 {digest(path)}")
        print(f"Private unsigned preview in {path}\nISO SHA-256 {checksum}")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f"Preview stopped. {error}")
