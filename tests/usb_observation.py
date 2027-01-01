"""Record an offline live USB observation. Never open a device or change the system."""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


def require(condition):
    if not condition:
        raise ValueError("Incomplete observation")


def query(*args):
    result = subprocess.run(["/usr/bin/" + args[0], *args[1:]], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10,
                            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    value = result.stdout.decode("ascii").removesuffix("\n")
    require(value and "\n" not in value)
    if args == ("systemd-detect-virt",):
        require((result.returncode == 1 and value == "none") or
                (result.returncode == 0 and value != "none" and re.fullmatch("[a-z0-9_-]+", value)))
    else:
        require(result.returncode == 0)
    return value


def text(node):
    return node.read_text(encoding="ascii").removesuffix("\n")


def payload_id(media):
    # Use scripts/iso's exact three inputs and ordering. Never hash a device.
    volume = hashlib.sha256()
    filesystem = media.stat().st_dev
    for name in ("initrd", "system.squashfs", "vmlinuz"):
        path = media / "blasto" / name
        require(path.resolve(strict=True) == path)
        info = path.stat()
        require(stat.S_ISREG(info.st_mode) and info.st_dev == filesystem and 0 < info.st_size < 2**32)
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        volume.update(f"{checksum}  {name}\n".encode("ascii"))
    return "BLASTO_LIVE_" + volume.hexdigest()[:20].upper()


def driver(sysfs, node, buses, names):
    bus = (node / "subsystem").resolve(strict=True)
    link = (node / "driver").resolve(strict=True)
    require(bus.parent == sysfs / "bus" and bus.name in buses)
    require(link.parent == bus / "drivers" and link.is_dir() and link.name in names)
    return link.name


def device(sysfs, source, pair):
    match = re.fullmatch("/dev/(sd[a-z])", source)
    require(match and re.fullmatch("[0-9]+:[0-9]+", pair))
    disk = (sysfs / "block" / match[1]).resolve(strict=True)
    require(disk.name == match[1] and disk.is_relative_to(sysfs / "devices") and
            (sysfs / "dev/block" / pair).resolve(strict=True) == disk and text(disk / "dev") == pair)
    require(text(disk / "removable") == "1")
    mode = {"0": "writable", "1": "read-only"}.get(text(disk / "ro"))
    sequence = text(disk / "diskseq")
    require(mode and re.fullmatch("[1-9][0-9]*", sequence))
    counters = text(disk / "stat").split()
    require(len(counters) >= 15 and all(re.fullmatch("[0-9]+", c) for c in counters))
    require(int(counters[2]) > 0 and all(int(counters[i]) == 0 for i in (4, 5, 6, 11, 12, 13)))
    interface, = (p for p in disk.parents if p.is_relative_to(sysfs / "devices")
                  and (p / "bInterfaceClass").is_file())
    require(text(interface / "bInterfaceClass") == "08")
    storage = driver(sysfs, interface, {"usb"}, {"usb-storage", "uas"})
    usb = interface.parent
    speed = text(usb / "speed")
    require(speed in {"1.5", "12", "480", "5000", "10000", "20000", "40000", "80000"})
    root = usb.parent
    hubs = 0
    while not re.fullmatch("usb[1-9][0-9]*", root.name):
        require(hubs < 5 and text(root / "bDeviceClass") == "09")
        hubs += 1
        root = root.parent
    require(root.is_relative_to(sysfs / "devices") and text(root / "bDeviceClass") == "09")
    host = driver(sysfs, root.parent, {"pci", "platform"},
                  {"xhci_hcd", "xhci-hcd", "ehci-pci", "ehci-platform", "ohci-pci", "uhci_hcd"})
    return (disk, sequence), (mode, host, storage, str(hubs), speed)


def live_mounts(root):
    # live/init moves /run into the new root. Read the whole mount table so a
    # second disc at the same path cannot hide the original backing mount.
    points = {"/", "/run", "/run/live/media", "/run/live/files", "/run/live/base"}
    mounts = {}
    ids = {}
    parents = {}
    for line in (root / "proc/self/mountinfo").read_bytes().splitlines():
        left, sep, right = line.partition(b" - ")
        parts = left.split()
        require(sep and len(parts) >= 6)
        point = os.fsdecode(parts[4])
        if point not in points:
            require(point != "/run/live" and not point.startswith("/run/live/"))
            continue
        require(point not in mounts and parts[3] == b"/")
        ids[point], parents[point] = parts[:2]
        require(ids[point].isdigit() and parents[point].isdigit())
        kind, source, options = right.decode("ascii").split()
        mounts[point] = (kind, source, parts[2].decode("ascii"), options.split(","))
        if point.startswith("/run/live/"):
            flags = parts[5].split(b",")
            require(flags[0] == b"ro" and b"rw" not in flags)

    require(mounts.keys() == points and len(set(ids.values())) == len(points))
    require(parents["/run"] == ids["/"] and mounts["/run"][0] == "tmpfs")
    require(all(parents[p] == ids["/run"] for p in points if p.startswith("/run/live/")))
    kind, source, _, options = mounts["/"]
    require((kind, source) == ("overlay", "overlay"))
    for name, directory in (("lowerdir", "base"), ("upperdir", "upper"), ("workdir", "work")):
        require([s for s in options if s.partition("=")[0] == name] == [name + "=/run/live/" + directory])

    for point, kind, loop, backing in (("files", "squashfs", "loop0", "media/blasto/system.squashfs"),
                                       ("base", "ext4", "loop1", "files/root.img")):
        disk = root / "sys/block" / loop
        fs, source, pair, _ = mounts["/run/live/" + point]
        require((fs, source, pair) == (kind, "/dev/" + loop, text(disk / "dev")))
        require(text(disk / "ro") == "1")
        require(text(disk / "loop/backing_file") == "/run/live/" + backing)
        require(text(disk / "loop/offset") == text(disk / "loop/sizelimit") == "0")
        file = root / "run/live" / backing
        require(file.resolve(strict=True) == file and file.is_file())
    kind, source, pair, _ = mounts["/run/live/media"]
    require(kind == "iso9660")
    return ids, source, pair


def snapshot(root, ask):
    live = root / "run/live"
    sysfs = root / "sys"
    require((sysfs / "firmware/efi").is_dir())
    require((root / "usr/lib/blasto-live/target-kind").read_bytes() == b"blank\n")
    mounts, source, pair = live_mounts(root)
    identity, path = device(sysfs, source, pair)
    net = sysfs / "class/net"
    require((net / "lo").is_dir())
    for node in net.iterdir():
        if node.name != "lo":
            value = text(node / "flags")
            require(re.fullmatch("0x[0-9a-f]+", value) and (int(value, 16) & 1) == 0)
    volume = (live / "volume").read_bytes()
    require(re.fullmatch(b"BLASTO_LIVE_[0-9A-F]{20}", volume))
    tokens = (root / "proc/cmdline").read_bytes().split()
    require([s for s in tokens if s.startswith(b"blasto.volume=")] == [b"blasto.volume=" + volume])
    cpu = ask("dpkg", "--print-architecture")
    require(cpu in {"amd64", "arm64"})
    # Determine the edition from the mounted base, before overlay changes.
    binaries = live / "base/usr/bin"
    require((binaries / "dpkg").is_file())
    desktop = "startlxqt" in os.listdir(binaries)
    detected = "no-vm-detected" if ask("systemd-detect-virt") == "none" else "virtual"
    return (identity, mounts), ("desktop" if desktop else "core", cpu, detected, *path, volume.decode("ascii"))


def observe(root=Path("/"), ask=query):
    before, fields = snapshot(root, ask)
    volume = payload_id(root / "run/live/media")
    require(volume == fields[-1] and (before, fields) == snapshot(root, ask))
    return " | ".join(("USB", *fields))


def main():
    if len(sys.argv) != 1 or os.getuid() != os.geteuid() or os.getuid() == 0:
        sys.exit("Run as the regular live user with no arguments.")
    try:
        print(observe())
    except PermissionError:
        sys.exit("Observation incomplete. The live user cannot read the required files. Stop here.")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        sys.exit("Observation incomplete. Check UEFI, the USB image and offline interfaces.")


if __name__ == "__main__":
    main()
