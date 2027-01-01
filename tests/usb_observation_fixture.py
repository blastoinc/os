"""Exercise the USB observer on a fabricated mount table and temporary device tree."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import usb_observation as check


# Each variant must independently reach the same decision for the scenario.
VARIANTS = {
    14: ("reuse", "new-mount", "new-backing", "new-lower"),
    16: ("installed", "other-lower", "extra-lower", "two-lowers", "no-lower",
         "other-upper", "other-work", "other-root", "wrong-parent"),
    23: ("two-media", "hidden-optical", "stacked-files", "stacked-base",
         "payload-bind", "root-bind", "live-bind", "subtree", "duplicate-id"),
    58: ("writable-loop", "writable-media-loop", "writable-base", "writable-files",
         "offset", "limit", "missing-image", "symlink-image"),
    59: ("other-loop", "wrong-device", "other-base", "other-compressed", "both-wrong",
         "deleted", "unreadable", "suffix", "not-squashfs", "not-ext4"),
}


def trial(root, arch, n, fault=None):
    if fault is None:
        fault = VARIANTS.get(n, ("",))[0]

    def mkdir(directory):
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def put(path, value):
        mkdir(path.parent)
        path.write_bytes(value.encode("ascii") if isinstance(value, str) else value)

    live = root / "run/live"
    sysfs = root / "sys"
    desktop = n in (1, 3)
    if n != 15:
        mkdir(sysfs / "firmware/efi")
    put(root / "usr/lib/blasto-live/target-kind", "windows\n" if n == 17 else "blank\n")
    if n != 57:
        put(live / "base/usr/bin/dpkg", "file")
    if desktop:
        put(live / "base/usr/bin/startlxqt", "file")
    else:
        put(root / "usr/bin/startlxqt", "overlay")
    if fault == "symlink-image":
        put(root / "elsewhere", "root")
        (mkdir(live / "files") / "root.img").symlink_to(root / "elsewhere")
    elif fault != "missing-image":
        put(live / "files/root.img", "root")
    for i, path in enumerate(("media/blasto/system.squashfs", "files/root.img")):
        block = sysfs / "block" / f"loop{i}"
        put(block / "dev", f"7:{i}\n")
        writable = "writable-loop" if i else "writable-media-loop"
        put(block / "ro", "0" if fault == writable else "1")
        loop = block / "loop"
        put(loop / "offset", "4096" if fault == "offset" else "0")
        put(loop / "sizelimit", "1024" if fault == "limit" else "0")
        if fault in ("both-wrong", "other-base" if i else "other-compressed"):
            path = "private"
        backing = "/run/live/" + path
        if fault in ("deleted", "suffix"):
            backing += " (deleted)" if fault == "deleted" else ".old"
        if fault != "unreadable" or i:
            put(loop / "backing_file", backing + "\n")
    media = live / "media/blasto"
    files = {"initrd": b"early", "system.squashfs": b"root", "vmlinuz": b"" if n == 55 else b"kernel"}
    entry = "\n".join(hashlib.sha256(data).hexdigest() + "  " + key for key, data in files.items()) + "\n"
    volume = "BLASTO_LIVE_" + hashlib.sha256(entry.encode()).hexdigest().upper()[:20]
    for i, (name, value) in enumerate(files.items()):
        if n == 63 and i == 2:
            continue
        if n == 54 and i == 0:
            put(root / "elsewhere", value)
            mkdir(media)
            (media / name).symlink_to(root / "elsewhere")
        else:
            put(media / name, value + (b"x" if n == 53 - i else b""))
    put(live / "volume", volume.lower() if n == 48 else volume)
    arg = "blasto.volume=" + (volume + "x" if n == 49 else volume)
    put(root / "proc/cmdline", (arg + (" " + arg if n == 50 else "")).encode() +
        (b" owner=private\xff\n" if n == 11 else b"\n"))

    def bind(node, bus, name):
        drivers = mkdir(sysfs / "bus" / bus / "drivers")
        (mkdir(node) / "subsystem").symlink_to(drivers.parent)
        target = root / "wrong" if n == 32 and bus == "usb" else drivers
        (node / "driver").symlink_to(mkdir(target / name))

    controller = sysfs / "devices/host"
    host = {6: "xhci-hcd", 7: "ehci-pci", 36: "private"}.get(n, "xhci_hcd")
    bind(controller, "platform" if n == 6 else "pci", host)
    parent = controller / "usb2"
    put(parent / "bDeviceClass", "09\n")
    hubs = {8: 1, 9: 5, 34: 1, 35: 6}.get(n, 0)
    for _ in range(hubs):
        parent /= "bridge"
        put(parent / "bDeviceClass", "00" if n == 34 else "09")
    usb = parent / "private"
    speed = {7: "480", 33: "private"}.get(n, "5000")
    put(usb / "speed", speed + "\n")
    interface = usb / "interface"
    put(interface / "bInterfaceClass", "03" if n == 29 else "08")
    storage = {5: "uas", 30: "private"}.get(n, "usb-storage")
    bind(interface, "pci" if n == 31 else "usb", storage)
    name = "sdz" if n == 12 else "sda"
    disk = interface / "scsi" / name
    if n == 28:
        put(disk.parent / "bInterfaceClass", "08")
    if n == 12:
        mkdir(sysfs / "block/sda")
    (sysfs / "block" / name).symlink_to(mkdir(disk))
    (mkdir(sysfs / "dev/block") / "8:0").symlink_to(usb if n == 25 else disk)
    put(disk / "dev", "8:1" if n == 24 else "8:0")
    put(disk / "removable", "0" if n == 26 else "1")
    put(disk / "ro", {4: "1", 27: "?"}.get(n, "0"))
    put(disk / "diskseq", "" if n == 37 else "113")
    counts = ["0"] * {13: 15, 38: 14}.get(n, 17)
    counts[2] = {39: "?", 40: "0"}.get(n, "330")
    if n in (41, 42):
        counts[4 if n == 41 else 13] = "1"
    put(disk / "stat", " ".join(counts))
    net = sysfs / "class/net"
    if n != 47:
        mkdir(net / "lo")
    if n in (10, 44, 45, 46, 47):
        put(net / "private/flags", {44: "0x1003", 46: "?"}.get(n, "0x1002"))
    source = {18: "/dev/sr0", 19: "/dev/sda1"}.get(n, "/dev/" + name)
    iso = "ext4" if n == 20 else "iso9660"
    flags = {21: "rw", 22: "ro,rw"}.get(n, "ro,relatime")
    lower = "lowerdir=/run/live/base"
    options = f"rw,{lower},upperdir=/run/live/upper,workdir=/run/live/work"
    table = [
        f"10 9 0:23 / / rw,relatime shared:1 - overlay overlay {options}",
        "11 10 0:24 / /run rw,relatime - tmpfs tmpfs rw",
        f"12 11 8:0 / /run/live/media {flags} - {iso} {source} ro",
        "13 11 7:0 / /run/live/files ro,nodev - squashfs /dev/loop0 ro",
        "14 11 7:1 / /run/live/base ro - ext4 /dev/loop1 ro,noload",
        "15 10 0:25 / /proc rw - proc proc rw",
    ]
    changes = {
        "installed": ("overlay overlay", "ext4 /dev/sda2"),
        "other-lower": (lower, "lowerdir=/private"),
        "extra-lower": (lower, lower + ":/other"),
        "two-lowers": (lower, lower + "," + lower),
        "no-lower": (lower, "index=off"),
        "other-upper": ("upperdir=/run/live", "upperdir=/elsewhere"),
        "other-work": ("workdir=/run/live", "workdir=/elsewhere"),
        "other-root": ("11 10", "11 9"),
        "wrong-parent": ("12 11", "12 10"),
        "subtree": ("8:0 / ", "8:0 /subdir "),
        "duplicate-id": ("14 11", "13 11"),
        "writable-files": ("/files ro", "/files rw"),
        "writable-base": ("/base ro", "/base rw"),
        "other-loop": ("/dev/loop0", "/dev/loop2"),
        "wrong-device": ("7:1", "7:2"),
        "not-squashfs": ("squashfs", "ext4"),
        "not-ext4": ("ext4", "squashfs"),
    }
    if fault == "hidden-optical":
        table.insert(2, "16 11 11:0 / /run/live/media ro - iso9660 /dev/sr0 ro")
    for label, index in (("two-media", 2), ("stacked-files", 3), ("stacked-base", 4)):
        if fault == label:
            table.append("16 " + table[index].split(" ", 1)[1])
    for label, path in (("payload-bind", "/media/blasto"), ("root-bind", "/files/root.img"), ("live-bind", "")):
        if fault == label:
            table.append(f"16 11 11:0 / /run/live{path} ro - iso9660 /dev/sr0 ro")
    mounts = root / "proc/self/mountinfo"
    data = "\n".join(table) + "\n"
    if fault in changes:
        old, new = changes[fault]
        assert data.count(old) == 1
        data = data.replace(old, new)
    put(mounts, data)
    visits = 0

    def run(command, **kwargs):
        nonlocal visits
        assert kwargs["stdin"] == kwargs["stderr"] == subprocess.DEVNULL
        assert kwargs["stdout"] == subprocess.PIPE and 0 < kwargs["timeout"] <= 10
        if command == ["/usr/bin/dpkg", "--print-architecture"]:
            visits += 1
            # Change the next sample only after the first disk and network reads.
            if visits == 1:
                if fault == "reuse":
                    put(disk / "diskseq", "114")
                if fault == "new-mount":
                    put(mounts, data.replace("12 11", "16 11"))
                if fault == "new-backing":
                    put(sysfs / "block/loop0/loop/backing_file", "/private\n")
                if fault == "new-lower":
                    put(mounts, data.replace(lower, "lowerdir=/other"))
                if n == 43:
                    counts[6] = "1"
                    put(disk / "stat", " ".join(counts))
                if n == 45:
                    put(net / "private/flags", "0x1003")
            status = 0
            answer = "private" if n == 56 else arch
        else:
            assert command == ["/usr/bin/systemd-detect-virt"]
            answer = {2: "qemu", 3: "private", 61: ""}.get(n, "none")
            if n == 62 and visits > 1:
                answer = "kvm"
            status = 7 if n == 60 else int(answer == "none")
        return subprocess.CompletedProcess(command, status, (answer + "\n").encode(), b"")

    with patch.object(check.subprocess, "run", run):
        record = check.observe(root)
    virtual = n in (2, 3)
    assert visits == 2
    assert record == " | ".join(("USB", "desktop" if desktop else "core", arch,
                                 "virtual" if virtual else "no-vm-detected",
                                 "read-only" if n == 4 else "writable", host, storage,
                                 str(hubs), speed, volume))
    assert "private" not in record and str(root) not in record
    return 2 if virtual else 1


def measure(arch, scenario):
    results = set()
    for fault in VARIANTS.get(scenario, ("",)):
        with TemporaryDirectory() as directory:
            try:
                value = trial(Path(directory).resolve(), arch, scenario, fault)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                value = 0
            results.add(value)
    assert len(results) == 1, (scenario, results)
    return results.pop()
