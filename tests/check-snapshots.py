"""Exercise real Linux Btrfs operations inside a disposable guest only."""
from pathlib import Path
import os
import shutil
import sys
from unittest.mock import patch

from checkpoints import Store, Refused, SUBVOLUMES, available, run


def rejected(call, message):
    try:
        call()
    except Refused as exc:
        assert message in str(exc), str(exc)
    else:
        raise AssertionError(f"Did not reject {message}")


def main(top):
    assert run("systemd-detect-virt", "--vm") in ("qemu", "kvm")
    assert run("findmnt", "-nro", "SOURCE", "-M", top).startswith("/dev/loop")
    uuid = run("findmnt", "-nro", "UUID", "-M", top)
    for name in SUBVOLUMES:
        run("btrfs", "subvolume", "create", top / name)
    (top / "@snapshots").chmod(0o700)
    (top / ".blasto-layout").write_text(f"btrfs-root-v1 {uuid}\n")
    store = Store(top)
    root = store.root
    kernel = os.uname().release
    (root / "etc").mkdir()
    (root / "boot").mkdir()
    (root / "etc/fstab").write_text(f"UUID={uuid} / btrfs subvol=@root 0 0\n")
    (root / "boot/blasto.cfg").write_text(f"# Test kernel {kernel}\n")
    for name in (f"boot/vmlinuz-{kernel}", f"boot/initrd.img-{kernel}",
                 f"usr/lib/modules/{kernel}/modules.dep"):
        (root / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copy2(Path("/") / name, root / name)
    shutil.copytree("/var/lib/dpkg", root / "var/lib/dpkg", symlinks=True)
    print("BLASTO_BTRFS_SPACE", *available(top, uuid), flush=True)
    counters = Path("/sys/fs/btrfs") / uuid / "allocation/metadata"
    for counter in ("total_bytes", "bytes_used", "bytes_reserved", "bytes_pinned",
                    "bytes_may_use", "bytes_readonly"):
        print("BLASTO_BTRFS_COUNTER", counter, (counters / counter).read_text().strip(), flush=True)
    rejected(lambda: store.create(kernel, 0), "estimate")
    rejected(lambda: store.create(kernel, 8192), "low-data")
    with patch("checkpoints.available", return_value=(2048, 63)):
        rejected(lambda: store.create(kernel, 128), "low-metadata")
    assert not list(store.snapshots.iterdir())
    assert not list(top.glob("@failed-*"))
    key = store.create(kernel, 128)
    source, manifest = store.verify(key)
    assert manifest["kernel"] == kernel
    assert run("btrfs", "property", "get", "-ts", source, "ro") == "ro=true"
    print("BLASTO_BTRFS_READ_ONLY", flush=True)
    (root / "etc/fstab").write_text("# simulated bad update\n")
    (root / "var/lib/dpkg/status").write_text("interrupted package database\n")
    (root / f"boot/initrd.img-{kernel}").unlink()
    for name in ("@home", "@log", "@docker", "@containerd"):
        (top / name / "new-data").write_text(name)
    confirm = f"RESTORE {uuid} {key}"
    rejected(lambda: store.restore(key, "cancel"), "Cancelled")
    rejected(lambda: store.restore("../@root", confirm), "Invalid checkpoint")
    assert not list(top.glob("@failed-*"))
    extra = top.parent / "extra"
    extra.mkdir()
    run("mount", "--bind", root, extra)
    try:
        rejected(lambda: store.restore(key, confirm), "offline")
    finally:
        run("umount", extra)
    # Interrupt the recovery process after the clone is durable and before
    # the name switch. Release the lock by process exit, then retry.
    child = os.fork()
    if child == 0:
        with patch("checkpoints.exchange", side_effect=lambda left, right: os._exit(74)):
            store.restore(key, confirm)
        os._exit(1)
    assert os.waitpid(child, 0) == (child, 74 << 8)
    assert len(list(top.glob("@failed-*"))) == 1
    assert (root / "etc/fstab").read_text() == "# simulated bad update\n"
    store.verify(key)
    print("BLASTO_BTRFS_INTERRUPTION_BEFORE_SWITCH", flush=True)
    failed = store.restore(key, confirm)
    assert (top / failed / "etc/fstab").read_text() == "# simulated bad update\n"
    assert (root / "etc/fstab").read_bytes() == (source / "etc/fstab").read_bytes()
    assert (root / "var/lib/dpkg/status").read_bytes() == Path("/var/lib/dpkg/status").read_bytes()
    assert (root / f"boot/initrd.img-{kernel}").is_file()
    for name in ("@home", "@log", "@docker", "@containerd"):
        assert (top / name / "new-data").read_text() == name
    (root / "etc/after-restore").write_text("writable")
    assert not (source / "etc/after-restore").exists()
    store.verify(key)
    print("BLASTO_BTRFS_WRITABLE_CLONE_AND_PERSISTENT_DATA", flush=True)
    run("btrfs", "property", "set", "-ts", source, "ro", "false")
    rejected(lambda: store.restore(key, confirm), "writable")
    assert (root / "etc/after-restore").read_text() == "writable"
    print("BLASTO_BTRFS_REJECTED_WRITABLE_SOURCE", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
