"""Use the installed checkpoint library on a second, offline QEMU test disk only."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from unittest.mock import patch


def guard(inspection, digest):
    def query(*cmd):
        return subprocess.check_output(cmd, text=True, timeout=30).strip()

    if not (os.geteuid() == 0 and query("systemd-detect-virt", "--vm") == "qemu" and
            {item.name for item in Path("/sys/class/net").iterdir()} == {"lo"} and
            query("findmnt", "-nro", "SOURCE", "-M", "/") == "/dev/vda2[/@root]" and
            query("lsblk", "-ndo", "SERIAL", "/dev/vda") == "BLASTO-TARGET" and
            query("lsblk", "-ndo", "SERIAL", "/dev/vdb") == "BLASTO-OFFLINE" and
            query("lsblk", "-nbdo", "SIZE", "/dev/vdb") == str(4 * 1024 ** 3) and
            query("lsblk", "-ndo", "RO", "/dev/vdb") == str(int(inspection)) and
            query("lsblk", "-ndo", "PARTLABEL", "/dev/vdb2") == "BLASTO-SYSTEM" and
            not query("lsblk", "-nro", "MOUNTPOINTS", "/dev/vdb") and
            query("blkid", "-p", "-s", "TYPE", "-o", "value", "/dev/vdb2") == "btrfs" and
            query("blkid", "-p", "-s", "UUID", "-o", "value", "/dev/vdb2") !=
            query("findmnt", "-nro", "UUID", "-M", "/")):
        raise ValueError("Use the isolated recovery VM and a fresh secondary overlay")
    library = Path("/usr/lib/blasto/checkpoints.py")
    if library.is_symlink() or hashlib.sha256(library.read_bytes()).hexdigest() != digest:
        raise ValueError("Installed recovery library differs from this checkout")


@contextmanager
def offline(inspection):
    options = "ro,rescue=nologreplay" if inspection else "rw"
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["mount", "-t", "btrfs", "-o", options + ",subvolid=5,nodev,nosuid,noexec",
                        "/dev/vdb2", folder], check=True)
        try:
            yield Path(folder)
        finally:
            subprocess.run(["umount", folder], check=True)


def roots(lib, store, key):
    store.offline()
    snapshot, manifest = store.verify(key)
    previous, = list(store.top.glob("@failed-*"))
    lib.require(lib.KEY.fullmatch(previous.name.removeprefix("@failed-")), "Invalid clone name")
    for path in (store.root, previous):
        lib.require(lib.directory(path).st_ino == 256 and
                    lib.run("btrfs", "property", "get", "-ts", path, "ro") == "ro=false",
                    "Expected two writable subvolumes")
        lib.require(lib.boot_files(path, manifest["kernel"]) == manifest["files"], "Incomplete boot tree")
    lib.require((store.top / "@home/blasto/after-snapshot").read_text() == "survived", "Home changed")
    marker = "var/tmp/blasto-after-snapshot"
    lib.require(not (snapshot / marker).exists(), "Unexpected marker in the read-only snapshot")
    active, other = store.root / marker, previous / marker
    lib.require(active.exists() != other.exists(), "The original system must be retained exactly once")
    lib.require((active if active.exists() else other).read_text() == "changed", "Original data changed")
    return "original" if active.exists() else "restored"


def run(mode, stage, key, digest):
    if mode not in ("restore", "inspect") or stage not in ("before", "exchange", "synced"):
        raise ValueError("Unknown interruption stage")
    inspection = mode == "inspect"
    subprocess.run(["udevadm", "settle", "--timeout=30"], check=True)
    guard(inspection, digest)
    sys.path.insert(0, "/usr/lib/blasto")
    import checkpoints as lib
    with offline(inspection) as top:
        store = lib.Store(top)
        if inspection:
            state = roots(lib, store, key)
            print("\nBLASTO_RESTORE_CHECKED", stage, key, state, flush=True)
            return
        lib.require(not list(top.glob("@failed-*")), "Start with a fresh target")
        exchange = lib.exchange

        def pause(state):
            print("\nBLASTO_RESTORE_PAUSED", stage, key, state, flush=True)
            while True:
                signal.pause()

        def observe(left, right):
            if stage == "before":
                pause("original")
            exchange(left, right)
            if stage == "exchange":
                pause("restored")

        # Keep the real clone, checks, name exchange and sync operations.
        # The reporting hook exists only in this disposable test process.
        with patch.object(lib, "exchange", side_effect=observe):
            store.restore(key, f"RESTORE {store.uuid} {key}")
        lib.require(stage == "synced", "Did not encounter the requested boundary")
        pause("restored")


if __name__ == "__main__":
    run(*sys.argv[1:])
