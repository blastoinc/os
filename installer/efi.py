"""Recreate one absent UEFI fallback file. Never reformat or replace an existing file."""
import ctypes
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile

from binding import exclusive, mapped
from bootmenu import HEADER, recorded
from checkpoints import Store, boot_files, directory, regular, require, run
from install import EFI, build_loader, mounted
from rollback import filesystem
from target import detect

POLICY = "/usr/lib/blasto/efi-action"
FAT_ID = re.compile(r"[0-9A-F]{4}-[0-9A-F]{4}")
FLAGS = "nodev,nosuid,noexec,umask=0077"


def text(root, name, limit):
    path = root / name
    directory(path.parent)
    require(regular(path).stat().st_size <= limit, "Unrecognized system metadata.")
    return path.read_text()


def menu_arch(root, uuid, fat):
    require(text(root, "etc/blasto-root", 64) == uuid + "\n", "System identity mismatch.")
    require(FAT_ID.fullmatch(fat), "Invalid EFI filesystem identifier.")
    rows = [row.split() for row in text(root, "etc/fstab", 16384).splitlines()]
    mounts = [row for row in rows if len(row) > 1 and row[1] == "/boot/efi"]
    require(mounts == [[f"UUID={fat}", "/boot/efi", "vfat", "umask=0077", "0", "2"]],
            "The EFI partition does not match this installation.")
    menu = text(root, "boot/blasto.cfg", 1024 * 1024)
    header = menu.partition("\n")[0].removeprefix(HEADER + " ")
    first = next((line[9:] for line in menu.splitlines() if line.startswith("# kernel ")), "")
    require(header in EFI and first, "Use a current Blasto kernel menu.")
    recorded(menu, uuid, first)
    boot_files(root, first)
    return header


def state(esp, loader):
    # No foreign loaders, stale temporary files, extra paths or missing directories.
    here = esp
    for name in ("EFI", "BOOT"):
        directory(here)
        if [entry.name.upper() for entry in here.iterdir()] != [name]:
            return "other"
        here = here / name
    directory(here)
    files = list(here.iterdir())
    if not files:
        return "missing"
    if (len(files) == 1 and files[0].name.upper() == loader
            and files[0].is_file() and not files[0].is_symlink()):
        return "present"
    return "other"


def publish(source, target):
    """Flush the completed file before publishing it with RENAME_NOREPLACE."""
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    pending = tempfile.NamedTemporaryFile(dir=target.parent, prefix="blasto-", delete=False)
    try:
        with pending, source.open("rb") as incoming:
            shutil.copyfileobj(incoming, pending)
            pending.flush()
            os.fsync(pending.fileno())
        at_fdcwd, no_replace = -100, 1
        if rename(at_fdcwd, os.fsencode(pending.name), at_fdcwd, os.fsencode(target), no_replace):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        parent = os.open(target.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(pending.name).unlink(missing_ok=True)


def inspect(disk, confirmation=None):
    """Validate the entire pair again before allowing the one FAT mount with writes."""
    uuid = filesystem(disk)
    arch = run("dpkg", "--print-architecture")
    require(arch in EFI, "Unsupported EFI architecture.")
    loader = EFI[arch][1]
    write = confirmation is not None
    with exclusive(disk, write) as fd, mapped(disk, fd, write) as view, \
            tempfile.TemporaryDirectory(dir="/run") as temp:
        work = Path(temp)
        run("udevadm", "settle", "--timeout=30")
        view.check()
        esp, system = view.part(1), view.part(2)
        for part, kind in ((esp, "vfat"), (system, "btrfs")):
            require(run("blkid", "-p", "-s", "TYPE", "-o", "value", part) == kind,
                    "Unexpected partition type.")
        require(run("blockdev", "--getsize64", esp) == str(128 * 1024**2) and
                run("blkid", "-p", "-s", "LABEL", "-o", "value", esp) == "BLASTO_EFI",
                "Unexpected EFI partition.")
        fat = run("blkid", "-p", "-s", "UUID", "-o", "value", esp)
        require(run("blkid", "-p", "-s", "UUID", "-o", "value", system) == uuid, "System changed.")
        with mounted(system, work / "system", "ro,rescue=nologreplay,subvolid=5,nodev,nosuid,noexec") as top:
            store = Store(top)
            require(store.uuid == uuid, "Unexpected root filesystem.")
            store.offline()
            menu = menu_arch(store.root, uuid, fat)
        view.check()
        run("fsck.fat", "-n", esp)
        with mounted(esp, work / "esp", "ro," + FLAGS) as mount:
            status = state(mount, loader)
        phrase = f"REPAIR EFI {disk.name} {disk.identity} {uuid} {fat}"
        consent = "inspect" if not write else "matched" if confirmation == phrase else "mismatch"
        decision = run(POLICY, arch, menu, "paired-offline", status, consent)
        if not write:
            require(decision in ("confirm-efi", "keep-existing"), "Unexpected EFI contents or CPU.")
            return {"disk": disk.name, "loader": loader, "uuid": uuid,
                    "confirmation": phrase if decision == "confirm-efi" else ""}
        require(decision == "add-loader", "EFI repair refused. Check the disk and confirmation.")
        source = work / loader
        build_loader(source, uuid, arch)
        require(detect() == disk, "The virtual disk changed before repair.")
        view.check()
        with mounted(esp, work / "esp", "rw," + FLAGS) as mount:
            require(state(mount, loader) == "missing", "EFI contents changed.")
            target = mount / "EFI/BOOT" / loader
            view.check()
            publish(source, target)
            with source.open("rb") as a, regular(target).open("rb") as b:
                require(hashlib.file_digest(a, "sha256").digest() == hashlib.file_digest(b, "sha256").digest(),
                        "Cannot verify the EFI fallback loader.")
        view.check()
        run("fsck.fat", "-n", esp)
        return {"repaired": loader}
