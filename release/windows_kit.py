"""Pair a local Windows wizard with an inspected dual-boot ISO for a private VM."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compile_setup
import preview
from preview import portable, require


def binding(arch, profile, checksum):
    require(arch in preview.EFI and profile in ("desktop", "core") and
            re.fullmatch("[a-f0-9]{64}", checksum), "Invalid dual-boot media identity")
    return f"blasto-dual-v1 {arch} {profile} {checksum}\n".encode("ascii")


def readback(program, executable, expected):
    result = subprocess.run(["mono", program, executable], check=True, timeout=300,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    require(result.stdout == expected, "Windows setup and local media differ")


def pair(dest, scratch, arch, profile, checksum):
    record = scratch / "media.txt"
    identity = binding(arch, profile, checksum)
    record.write_bytes(identity)
    wizard = compile_setup.wizard(dest, record)
    # Load metadata only. Exercise the actual Media.Open check against the
    # adjacent ISO without launching the wizard or accessing Windows storage.
    readback(compile_setup.verifier(scratch), wizard, identity)
    return preview.digest(wizard)


def build(arch, profile):
    require(os.geteuid() != 0, "Use an unprivileged Linux build account")
    require(arch in preview.EFI and profile in ("desktop", "core"), "Unknown guest CPU or edition")
    source = preview.OUT / (arch if profile == "core" else "desktop-" + arch)
    images = preview.OUT / f"dual-{profile}-{arch}"
    kits = preview.OUT / "windows-kits"
    name = f"blasto-{profile}-{arch}.iso"
    output = kits / f"blasto-{profile}-{arch}-windows.zip"
    for folder in (source, images):
        require(folder.resolve() == folder and folder.is_dir(), "Build dedicated dual-boot media first")
    kits.mkdir(exist_ok=True)
    require(kits.is_dir() and kits.resolve() == kits, "Use a local kit directory")
    lock = source / "vm.lock"
    require(lock.is_file() and not lock.is_symlink(), "Expected an idle local guest disk")
    with lock.open("r") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not output.exists() and not output.is_symlink(), "Move the previous Windows ZIP aside")
        kernel = preview.verify(source, profile, arch)
        with TemporaryDirectory() as temp:
            scratch = Path(temp).resolve()
            dest = scratch / "kit"
            dest.mkdir()
            iso, checksum = preview.copy_iso(images, dest, name)
            preview.inspect(source, dest, iso, arch, profile, kernel, scratch, windows=True)
            exe = pair(dest, scratch, arch, profile, checksum)
            hashes = preview.finish(dest, iso, checksum, arch, profile, windows=True)
            require(hashes["BlastoSetup.exe"] == exe, "Setup changed during packaging")
            portable.write(dest, name, hashes, output, windows=True)
    return output, checksum, exe


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arch", choices=tuple(preview.EFI))
    parser.add_argument("profile", choices=("desktop", "core"))
    args = parser.parse_args()
    try:
        path, image, wizard = build(args.arch, args.profile)
        print(f"UNSIGNED DEVELOPMENT BUILD. Disposable test VMs only.\n{path}")
        print(f"ZIP SHA-256 {preview.digest(path)}\nISO SHA-256 {image}\nEXE SHA-256 {wizard}")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f"Windows kit stopped. {error}")
