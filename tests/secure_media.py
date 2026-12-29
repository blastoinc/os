"""Build temporary QEMU media with Debian's signed EFI programs."""
import hashlib
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import boot_loader
import preview
from inventory import capture, require

TOKEN = {"amd64": "x64", "arm64": "aa64"}
FILES = ("initrd", "system.squashfs", "vmlinuz")
USB_INFO = b"Blasto OS USB test\n"


def packages(arch, pins):
    require(arch in TOKEN, "Unsupported EFI architecture")
    expected = {f"grub-efi-{arch}-signed", "shim-signed"}
    selected = {}
    for line in pins.splitlines():
        digest, source = line.split()
        name = Path(source).name
        if not name.endswith(f"_{arch}.deb"):
            continue
        pkg, version, _ = name.split("_")
        require(pkg in expected and pkg not in selected and re.fullmatch("[0-9a-f]{64}", digest)
                and re.fullmatch(r"[0-9][a-zA-Z0-9+.~-]*", version)
                and source == f"pool/main/{pkg[0]}/{pkg}/{name}", "Invalid or duplicate EFI package")
        selected[pkg] = name, digest
    require(set(selected) == expected, "Missing pinned EFI package")
    return selected


def loaders(cache, work, arch, *, disk=False):
    """Read each verified .deb once. Never run guest code or maintainer scripts on the host."""
    pins = packages(arch, (ROOT / "tests/secure-boot.sha256").read_text())
    tag = TOKEN[arch]
    platform = "x86_64" if arch == "amd64" else "arm64"
    image = "grub" if disk else "gcd"
    records = {
        "shim-signed": (f"shim/shim{tag}.efi.signed", preview.EFI[arch][0]),
        f"grub-efi-{arch}-signed": (f"grub/{platform}-efi-signed/{image}{tag}.efi.signed", f"grub{tag}.efi"),
    }
    result = {}
    for package, (path, dest) in records.items():
        name, digest = pins[package]
        deb = cache / name
        require(deb.resolve() == deb and deb.is_file() and 0 < deb.stat().st_size < 8 * 1024**2,
                "Run scripts/cache-boot --secure-test")
        data = deb.read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest, "Changed Debian boot package")
        directory = work / package
        capture("dpkg-deb", "-x", "-", directory, stdin=data)
        source = directory / "usr/lib" / path
        require(source.resolve() == source and source.is_file(), "Missing signed EFI file")
        preview.check_loader(source.read_bytes(), arch)
        result[dest] = source
    return result


def partition(path, inputs):
    capture("mkfs.vfat", "-C", path, "16384")
    capture("mmd", "-i", path, "::EFI", "::EFI/BOOT")
    for name, source in inputs.items():
        target = "::EFI/BOOT/" + name
        capture("mcopy", "-i", path, source, target)
        require(capture("mtype", "-i", path, target) == source.read_bytes(), "Incomplete EFI copy")


def hashes(directory):
    require(directory.resolve() == directory and sorted(p.name for p in directory.iterdir()) == list(FILES),
            "Expected a standard live payload")
    return {name: preview.digest(directory / name) for name in FILES}


def build(arch, profile, folder, expected, output, *, install=False, usb=False):
    """Read standard media only. The caller owns the private working directory and final cleanup."""
    require(type(usb) is bool and type(install) is bool and not (install and usb),
            "Choose either the installer DVD or a live USB test")
    require(arch in TOKEN and profile in ("core", "desktop"), "Choose Core or Desktop")
    require(re.fullmatch("[0-9a-f]{64}", expected), "Supply the original ISO SHA-256")
    require(not output.exists() and not output.is_symlink(), "Refusing to overwrite media")
    with TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        iso, digest = preview.copy_iso(folder, work, f"blasto-{profile}-{arch}.iso")
        require(digest == expected, "ISO differs from the independent build record")
        tree = work / "tree"
        cfg = tree / "boot/grub/grub.cfg"
        cfg.parent.mkdir(parents=True)
        # The same layout and initramfs checks as the standard preview kit reject Windows media.
        media = preview.payload(iso, arch, profile, work)
        inputs = hashes(media)
        volume = preview.live_volume(inputs)
        cache = ROOT / "out/cache/secure-test"
        if install:
            import secure_stage
            disk = work / "disk"
            disk.mkdir()
            secure_stage.supplement(arch, profile, media / "initrd",
                                    loaders(cache, disk, arch, disk=True), tree / secure_stage.EXTRA)
            cfg.write_bytes(secure_stage.configuration(arch, profile, volume))
        else:
            cfg.write_bytes(boot_loader.config_bytes(arch, profile, volume))
        if usb:
            # Debian's signed optical GRUB searches for this file when the
            # firmware opens the FAT partition instead of the ISO filesystem.
            (tree / ".disk").mkdir()
            (tree / ".disk/info").write_bytes(USB_INFO)
        media.rename(tree / "blasto")
        boot = work / "efi.img"
        partition(boot, loaders(cache, work, arch))
        candidate = work / "candidate.iso"
        capture("xorriso", "-as", "mkisofs", "-quiet", "-V", volume, "-R", "-J", "-iso-level", "3",
                "-append_partition", "2", "0xef", boot, "-appended_part_as_gpt",
                "-e", "--interval:appended_partition_2:all::", "-no-emul-boot", "-o", candidate.name, tree, cwd=work)
        extra = ("-extract", "/.disk/info", work / "info") if usb else ()
        capture("xorriso", "-osirrox", "on", "-indev", "stdio:" + str(candidate),
                "-extract", "/blasto", work / "check", "-extract", "/boot/grub/grub.cfg", work / "grub.cfg", *extra)
        if usb:
            require((work / "info").read_bytes() == USB_INFO, "Incorrect GRUB media marker")
        require(hashes(work / "check") == inputs and (work / "grub.cfg").read_bytes() == cfg.read_bytes(),
                "The temporary boot files differ from the intended inputs")
        if install:
            secure_stage.readback(candidate, tree, work / "extra.gz", arch)
        candidate.chmod(0o400)
        os.link(candidate, output)
        return preview.digest(output)
