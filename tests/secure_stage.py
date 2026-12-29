"""Prepare the three-entry test supplement. Leave the live initramfs byte-for-byte intact."""
import gzip
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("release", "installer", "recovery")]
import boot_loader
import debian_efi
import early_files
import installer_files
from inventory import capture, require

PREFIX = "install/usr/lib/blasto-live/test-efi"
EXTRA = "boot/debian-efi.cpio.gz"


def configuration(arch, profile, volume):
    raw = boot_loader.config_bytes(arch, profile, volume)
    kernel = b"linux /blasto/vmlinuz "
    initrd = b"initrd /blasto/initrd\n"
    require(0 < raw.count(kernel) == raw.count(initrd), "Expected the standard live boot commands")
    return raw.replace(kernel, kernel + b"blasto.efi_test=1 ").replace(
        initrd, b"initrd /blasto/initrd /" + EXTRA.encode("ascii") + b"\n")


def validate(entries, arch):
    require(arch in debian_efi.PROGRAMS, "Unknown EFI test architecture")
    paths = [PREFIX + "/" + name for name, _ in debian_efi.PROGRAMS[arch]]
    require(set(entries) == {PREFIX, *paths}, "Unexpected EFI supplement contents")
    mode, links, data = entries[PREFIX]
    require(mode == 0o40700 and links > 0 and not data, "Invalid EFI test directory")
    for name in paths:
        require(entries[name][:2] == (0o100400, 1), "Unexpected EFI permissions")
    pair = debian_efi.Pair(arch, *(entries[name][2] for name in paths))
    pair.validate(arch)


def encode(inputs, arch, folder):
    require(arch in debian_efi.PROGRAMS, "Choose an installer CPU")
    names = [name for name, _ in debian_efi.PROGRAMS[arch]]
    require(set(inputs) == set(names), "Expected two signed disk files")
    target = folder / PREFIX
    target.mkdir(mode=0o700, parents=True)
    paths = [PREFIX]
    for name in names:
        source = inputs[name]
        require(source.resolve() == source and source.is_file() and 0 < source.stat().st_size <= 8 * 1024**2,
                "Unexpected disk EFI file")
        dest = target / name
        with dest.open("xb") as stream:
            stream.write(source.read_bytes())
        dest.chmod(0o400)
        paths.append(PREFIX + "/" + name)
    listing = ("\0".join(paths) + "\0").encode("ascii")
    raw = capture("cpio", "-o", "--null", "--format=newc", "--owner=0:0", "--quiet", cwd=folder, stdin=listing)
    return gzip.compress(raw, mtime=0)


def supplement(arch, profile, initrd, inputs, output):
    # Only a freshly staged standard installer may receive extra entries.
    # This also rejects older previews without the matching test support.
    items = early_files.entries(initrd)
    startup, _ = early_files.checked(items, (ROOT / "live/init").read_bytes())
    installer_files.verify(items, startup, arch, profile)
    require(not any(k == PREFIX or k.startswith(PREFIX + "/") for k in items),
            "Live image already contains a test supplement")
    with TemporaryDirectory(dir=output.parent) as tmp, output.open("xb") as stream:
        stream.write(encode(inputs, arch, Path(tmp)))
    validate(early_files.entries(output), arch)


def readback(iso, tree, check, arch):
    capture("xorriso", "-osirrox", "on", "-indev", "stdio:" + str(iso), "-extract", "/" + EXTRA, check)
    require(check.read_bytes() == (tree / EXTRA).read_bytes(), "Incomplete EFI supplement")
    validate(early_files.entries(check), arch)
