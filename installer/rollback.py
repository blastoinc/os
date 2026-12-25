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
    parts = {p.name for p in (Path("/sys/block") / disk.name).iterdir()
             if p.is_dir() and (p / "partition").exists()}
    require(parts == {disk.part(1).name, disk.part(2).name}, "Unexpected virtual disk layout.")
    for part, label, kind in ((disk.part(1), "BLASTO-EFI", "vfat"),
                              (disk.part(2), "BLASTO-SYSTEM", "btrfs")):
        require(run("lsblk", "-ndo", "PKNAME", part) == disk.name and
                run("lsblk", "-ndo", "PARTLABEL", part) == label and
                run("blkid", "-p", "-s", "TYPE", "-o", "value", part) == kind and
                not run("lsblk", "-ndo", "MOUNTPOINTS", part) and
                not any((Path("/sys/class/block") / part.name / "holders").iterdir()),
                "Only an offline Blasto VM installation can be recovered.")
    uuid = run("blkid", "-p", "-s", "UUID", "-o", "value", disk.part(2))
    require(UUID.fullmatch(uuid), "Unknown filesystem ID.")
    return uuid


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
            store.offline()
            yield store


def inventory(disk):
    uuid = filesystem(disk)
    records = []
    with access(disk, uuid) as store:
        for record in sorted(store.snapshots.iterdir(), reverse=True):
            if not KEY.fullmatch(record.name):
                continue
            try:
                _, manifest = store.verify(record.name)
                records.append({"id": record.name, "kernel": manifest["kernel"]})
            except (OSError, ValueError, KeyError, TypeError, Refused, subprocess.CalledProcessError):
                records.append({"id": record.name, "error": "Checkpoint failed validation"})
    return {"disk": disk.name, "uuid": uuid, "records": records}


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
