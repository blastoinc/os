"""Check the network state of a local live ext4 image without mounting it."""
import os
import re
import stat
import subprocess

import inventory
from inventory import require

PLAN = "/etc/netplan/90-blasto.yaml"
CONTENT = {
    "core": b"network:\n  version: 2\n  ethernets:\n    ethernet:\n      match: {name: 'e*'}\n      dhcp4: true\n",
    "desktop": b"network:\n  version: 2\n  renderer: NetworkManager\n",
}
# Some of these directories are absent when the corresponding package is omitted.
EMPTY = (
    "/etc/NetworkManager/system-connections", "/var/lib/NetworkManager",
    "/var/lib/dhcp", "/var/lib/dhcpcd", "/var/lib/systemd/network",
    "/var/lib/iwd", "/var/lib/bluetooth",
)
ERROR = "Cannot verify the live network defaults. Rebuild from a clean project guest."


def entries(raw):
    # debugfs ls -p prints /inode/mode/uid/gid/name/size/ for each child.
    # Do not put filenames, host identifiers or profile contents into a report.
    found = {}
    for row in raw.rstrip(b"\n").split(b"\n"):
        match = re.fullmatch(rb"/[1-9][0-9]*/([0-7]{6})/([0-9]+)/([0-9]+)/([^/\x00\r\n]+)/([0-9]*)/", row)
        require(match is not None, ERROR)
        mode, uid, gid, name, size = match.groups()
        require(name not in found, ERROR)
        found[name] = (int(mode, 8), int(uid), int(gid), int(size) if size else None)
    for dot in (b".", b".."):
        require(dot in found and stat.S_ISDIR(found.pop(dot)[0]), ERROR)
    return found


def read(image, command):
    # debugfs can exit successfully with a diagnostic instead of the requested data.
    result = subprocess.run(["debugfs", "-R", command, image], check=True, capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=30, env=dict(os.environ, LC_ALL="C"))
    require(not result.stderr or re.fullmatch(rb"debugfs [0-9][^\r\n]*\n", result.stderr), ERROR)
    return result.stdout


def check(image, profile):
    require(profile in CONTENT, ERROR)
    listings = {}

    def directory(path):
        # All queries come from the constants above or the fixed paths below.
        # Never use a name read from the image as a command or follow an alias.
        if path not in listings:
            if path != "/":
                parent, _, name = path.rpartition("/")
                item = directory(parent or "/").get(name.encode("ascii"))
                if item is None:
                    return {}
                require(stat.S_ISDIR(item[0]), ERROR)
            listings[path] = entries(read(image, "ls -p " + path))
        return listings[path]

    def regular(path, mode, expected):
        parent, _, name = path.rpartition("/")
        require(directory(parent).get(name.encode("ascii")) ==
                (stat.S_IFREG | mode, 0, 0, len(expected)), ERROR)
        require(read(image, "cat " + path) == expected, ERROR)

    require(directory("/etc/netplan").keys() == {b"90-blasto.yaml"}, ERROR)
    regular(PLAN, 0o600, CONTENT[profile])
    regular("/etc/hostname", 0o644, b"blasto\n")
    regular("/etc/machine-id", 0o444, b"")
    link = "/var/lib/dbus/machine-id"
    target = "/etc/machine-id"
    item = directory("/var/lib/dbus").get(b"machine-id")
    require(item is not None and stat.S_ISLNK(item[0]), ERROR)
    require(inventory.stat_paths(image, {link}).get(link) == ("symlink", len(target), target), ERROR)
    require(b"70-persistent-net.rules" not in directory("/etc/udev/rules.d"), ERROR)
    for path in EMPTY:
        require(not directory(path), ERROR)
