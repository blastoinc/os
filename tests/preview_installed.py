"""Read a limited set of observations inside a standard installed Blasto VM."""
import os
from pathlib import Path
import re
import subprocess
import sys

CPUS = {"amd64": "x86_64", "arm64": "aarch64"}
APPS = {"core": "htop", "desktop": "galculator"}
FAMILIES = {"parallels", "vmware", "microsoft", "qemu", "kvm"}
PHASES = {"fresh", "app", "restored"}
DISK = re.compile(r"(?:[sv]d[a-z]+|nvme[0-9]+n[0-9]+)")
DRIVERS = {"pci": {"nvme", "ahci", "ata_piix", "vmw_pvscsi", "mptspi", "mpt3sas"},
           "virtio": {"virtio_blk", "virtio_scsi"}, "vmbus": {"hv_storvsc"}}
USAGE = ("Usage: python3 -IB preview_installed.py amd64|arm64 core|desktop "
         "parallels|vmware|microsoft|qemu|kvm fresh|app|restored")


class Stop(Exception):
    """Only fixed check names may reach the terminal."""


def require(condition, check):
    if not condition:
        raise Stop(check)


def command(program, *args):
    return subprocess.run(["/usr/bin/" + program, *args], timeout=10, text=True,
                          stdin=subprocess.DEVNULL, capture_output=True,
                          env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})


def read(program, *args, status=0):
    result = command(program, *args)
    require(result.returncode == status and not result.stderr, "system query")
    return result.stdout.removesuffix("\n")


def installed(package, arch):
    result = command("dpkg-query", "-W", r"-f=${Status} ${Architecture}\n", package)
    if (result.returncode == 1 and not result.stdout and
            result.stderr == f"dpkg-query: no packages found matching {package}\n"):
        return False
    require(result.returncode == 0 and not result.stderr and
            result.stdout in (f"install ok installed {arch}\n", f"hold ok installed {arch}\n"),
            "package database")
    return True


def mount(point):
    return read("findmnt", "-knro", "SOURCE,FSTYPE", "-M", point)


def driver(disk, sysfs):
    devices = sysfs / "devices"
    node = disk.resolve(strict=True)
    while node != devices and node.is_relative_to(devices):
        link = node / "driver"
        if link.is_symlink():
            bound = link.resolve(strict=True)
            bus = bound.parent.parent
            if (bus.parent == sysfs / "bus" and bound.parent.name == "drivers" and bound.is_dir()
                    and bound.name in DRIVERS.get(bus.name, set())
                    and (node / "subsystem").resolve(strict=True) == bus):
                return bound.name
        node = node.parent
    raise Stop("storage driver")


def storage(sysfs):
    # Some VM products expose a read-only data disc as a block device.
    # Only a writable device can be the installed target in this procedure.
    disks = []
    for node in (sysfs / "block").iterdir():
        if DISK.fullmatch(node.name):
            flag = (node / "ro").read_text().strip()
            require(flag in ("0", "1"), "read-only flag")
            if flag == "0":
                disks.append(node)
    require(len(disks) == 1, "writable disk count")
    disk, = disks
    prefix = disk.name + ("p" if disk.name.startswith("nvme") else "")
    partitions = {p.name for p in disk.iterdir() if (p / "partition").is_file()}
    require(partitions == {prefix + "1", prefix + "2"}, "partition layout")
    require(mount("/boot/efi") == f"/dev/{prefix}1 vfat", "EFI mount")
    for point, volume in (("/", "root"), ("/home", "home"), ("/var/log", "log")):
        require(mount(point) == f"/dev/{prefix}2[/@{volume}] btrfs", "Btrfs mounts")
    require((disk / "removable").read_text().strip() == "0", "removable disk")
    blocks = (disk / "size").read_text().strip()
    require(re.fullmatch("[1-9][0-9]{0,18}", blocks) and int(blocks) % 2048 == 0, "disk size")
    require((disk / "queue/logical_block_size").read_text().strip() == "512", "sector size")
    return driver(disk, sysfs), int(blocks) // 2048


def executable(path):
    return path.is_file() and os.access(path, os.X_OK)


def observe(arch, edition, family, stage, root):
    require(os.getuid() == os.geteuid() != 0, "regular account")
    require(read("systemd-detect-virt", "--container", status=1) == "none", "container")
    require(read("systemd-detect-virt", "--vm") == family, "VM family")
    require(read("dpkg", "--print-architecture") == arch and os.uname().machine == CPUS[arch], "CPU")
    require((root / "sys/firmware/efi").is_dir(), "UEFI")
    require("IMAGE_ID=blasto-os" in (root / "etc/os-release").read_text().splitlines() and
            not any(os.path.lexists(root / name) for name in (
                "usr/lib/blasto-live", "usr/bin/blasto-install", "etc/sudoers.d/blasto-live"))
            and installed("blasto-hw", arch),
            "installed Blasto OS")
    require(executable(root / "usr/sbin/blasto-checkpoint"), "checkpoint program")
    desktop = root / "usr/bin/startlxqt"
    require(executable(desktop) if edition == "desktop" else not os.path.lexists(desktop), "edition")
    bus, size = storage(root / "sys")
    package = APPS[edition]
    active = installed(package, arch)
    binary = root / "usr/bin" / package
    require(executable(binary) if active else not os.path.lexists(binary), "app files")
    require(active == (stage == "app"), "expected app state")
    return (f"Blasto OS | {arch} | {edition} | VM {family}\n"
            f"Disk | {bus} | {size} MiB | 512 byte sectors\n"
            "Boot | UEFI | EFI on partition 1 | Btrfs root, home and log on partition 2\n"
            f"Observation | {stage} | {package} {'installed' if active else 'absent'}")


def main(args, root=Path("/")):
    if (len(args) != 4 or args[0] not in CPUS or args[1] not in APPS or
            args[2] not in FAMILIES or args[3] not in PHASES):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        print(observe(*args, root))
        return 0
    except Stop as error:
        print(f"Stopped at {error}. Check the VM settings and test stage.", file=sys.stderr)
    except (OSError, RuntimeError, UnicodeError, subprocess.SubprocessError):
        print("Cannot read the installed VM state.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
