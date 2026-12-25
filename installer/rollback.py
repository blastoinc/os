"""Offline recovery for a virtual disk created by the Blasto installer."""
from contextlib import contextmanager
from pathlib import Path
import subprocess
import tempfile

from binding import exclusive, mapped
from checkpoints import KEY, UUID, Refused, Store, require, run
from install import mounted
from target import detect


def filesystem(disk):
    require(disk.state == "occupied", "No installed disk found.")
    # The live console can become ready before udev publishes the second
    # partition's GPT label. Settle first, without relaxing any disk checks.
    run("udevadm", "settle", "--timeout=30")
    parts = {p.name for p in (Path("/sys/block") / disk.name).iterdir()
             if p.is_dir() and (p / "partition").exists()}
    expected = [(disk.part(1), "BLASTO-EFI", "vfat"), (disk.part(2), "BLASTO-SYSTEM", "btrfs")]
    if disk.part(3).name in parts:
        expected.append((disk.part(3), "BLASTO-HOME", "crypto_LUKS"))
    require(parts == {dev.name for dev, _, _ in expected}, "Unexpected virtual disk layout.")
    for part, label, kind in expected:
        require(run("lsblk", "-ndo", "PKNAME", part) == disk.name,
                f"Unexpected parent disk for {part}.")
        require(run("lsblk", "-ndo", "PARTLABEL", part) == label,
                f"Could not verify the {label} partition label on {part}.")
        require(run("blkid", "-p", "-s", "TYPE", "-o", "value", part) == kind,
                f"Unexpected filesystem on {part}.")
        require(not run("lsblk", "-ndo", "MOUNTPOINTS", part) and
                not any((Path("/sys/class/block") / part.name / "holders").iterdir()),
                f"Partition {part} is in use. Boot the live ISO for offline recovery.")
    uuid = run("blkid", "-p", "-s", "UUID", "-o", "value", disk.part(2))
    require(UUID.fullmatch(uuid), "Unknown filesystem ID.")
    return uuid


def check_home(view, store):
    # Recovery never asks for an unlock passphrase or opens the home mapping.
    part = view.part(3)
    if not store.home:
        require(not part.exists() and not part.is_symlink(), "Unexpected home partition.")
        return
    view.check()
    require(part.is_block_device() and run("lsblk", "-ndo", "PKNAME", part) == view.path.name and
            run("blkid", "-p", "-s", "TYPE", "-o", "value", part) == "crypto_LUKS" and
            run("blkid", "-p", "-s", "UUID", "-o", "value", part) == store.home[0],
            "Encrypted home partition does not match this system.")


@contextmanager
def access(disk, uuid, write=False):
    options = ("rw" if write else "ro,rescue=nologreplay") + ",subvolid=5,nodev,nosuid,noexec"
    with exclusive(disk, write) as fd, mapped(disk, fd, write) as view:
        run("udevadm", "settle", "--timeout=30")
        view.check()
        part = view.part(2)
        require(run("blkid", "-p", "-s", "UUID", "-o", "value", part) == uuid,
                "Unexpected recovery volume.")
        view.check()
        with tempfile.TemporaryDirectory(dir="/run") as work, mounted(
                part, Path(work) / "top", options) as top:
            store = Store(top)
            require(store.uuid == uuid, "Unexpected filesystem.")
            check_home(view, store)
            store.offline()
            yield store


def inventory(disk):
    uuid = filesystem(disk)
    with access(disk, uuid) as store:
        return records(disk, store)


def records(disk, store):
    rows = []
    for record in sorted(store.snapshots.iterdir(), reverse=True):
        if not KEY.fullmatch(record.name):
            continue
        try:
            _, manifest = store.verify(record.name)
            rows.append({"id": record.name, "kernel": manifest["kernel"]})
        except (OSError, ValueError, KeyError, TypeError, Refused, subprocess.CalledProcessError):
            rows.append({"id": record.name, "error": "Checkpoint failed validation"})
    return {"disk": disk.name, "uuid": store.uuid, "records": rows}


def restore(disk, confirmation):
    uuid = filesystem(disk)
    prefix = f"RESTORE {uuid} "
    key = confirmation.removeprefix(prefix)
    require(confirmation.startswith(prefix) and KEY.fullmatch(key), "Confirmation did not match.")
    # Validate on a read-only mount first. A cancelled or invalid request cannot replay a log.
    with access(disk, uuid) as store:
        store.verify(key)
    require(detect() == disk and filesystem(disk) == uuid, "The disk changed before recovery.")
    with access(disk, uuid, write=True) as store:
        return store.restore(key, confirmation)
