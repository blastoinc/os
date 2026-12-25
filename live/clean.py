"""Rebuild a new live filesystem inside a dedicated offline build guest."""
from pathlib import Path
import os
import shutil
import subprocess
import sys

# A source is a newly provisioned project build. This list is not a way to
# convert an arbitrary personal disk into something safe to publish.
EMPTY = (
    "dev", "run", "proc", "sys", "mnt", "media", "tmp", "boot/efi", "home", "root",
    "etc/apt/auth.conf.d", "etc/netplan", "etc/NetworkManager/system-connections",
    "etc/cloud/instances", "var/tmp", "var/log", "var/backups", "var/crash", "var/mail",
    "var/spool/mail", "var/cache/apt", "var/lib/apt/lists", "var/lib/cloud", "var/lib/dhcp",
    "var/lib/dhcpcd", "var/lib/NetworkManager", "var/lib/iwd", "var/lib/bluetooth",
    "var/lib/AccountsService/users", "var/lib/AccountsService/icons", "var/lib/sudo",
    "var/lib/systemd/network", "var/lib/systemd/coredump", "var/lib/systemd/pstore",
    "var/lib/systemd/timers", "var/lib/systemd/timesync", "var/lib/wtmpdb",
    "var/lib/docker", "var/lib/containerd",
)
OMIT = (
    "etc/machine-id", "var/lib/dbus/machine-id", "var/lib/systemd/random-seed",
    "etc/ssh/ssh_host_*", "etc/apt/auth.conf", "etc/hostname", "etc/fstab",
    "etc/shadow-", "etc/gshadow-", "etc/passwd-", "etc/group-", "etc/subuid-", "etc/subgid-",
    "boot/grub/grub.cfg", "boot/grub/grubenv", "etc/adjtime", "etc/.pwd.lock",
    "etc/udev/rules.d/70-persistent-net.rules",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_accounts(source):
    # Avoid ever writing a reusable password or extra human account to the clean disk.
    entries = (source / "etc/shadow").read_text().splitlines()
    passwords = {}
    for entry in entries:
        name, value, *_ = entry.split(":")
        require(name and name not in passwords and value and not value.strip("!*"),
                "Expected unique locked build accounts")
        passwords[name] = value
    require({"root", "blasto"} <= passwords.keys(), "Missing build accounts")
    groups = [row.split(":") for row in (source / "etc/group").read_text().splitlines()
              if row.startswith("sudo:")]
    require(len(groups) == 1 and len(groups[0]) == 4 and not groups[0][3],
            "Expected an empty sudo group")
    users = set()
    for entry in (source / "etc/passwd").read_text().splitlines():
        name, marker, uid, gid, _, home, _ = entry.split(":")
        require(marker == "x" and name in passwords and name not in users, "Unexpected account database")
        require((int(uid) != 0 or name == "root") and
                (int(uid) < 1000 or (name, uid) == ("nobody", "65534") or name == "blasto"),
                "Unexpected interactive account")
        if name == "blasto":
            require(1000 <= int(uid) < 65534 and home == "/home/blasto"
                    and int(gid) not in (0, int(groups[0][2])), "Unexpected build user")
        users.add(name)
    require(users == passwords.keys(), "Mismatched build accounts")


def copy_files(source, output):
    require(output.is_dir() and not output.is_symlink() and not any(output.iterdir()),
            "Use a fresh empty output filesystem")
    verify_accounts(source)
    excluded = [f"--exclude=./{item}/*" for item in EMPTY] + [f"--exclude=./{item}" for item in OMIT]
    with subprocess.Popen(["tar", "-C", source, "--one-file-system", "--acls", "--xattrs",
                           "--xattrs-include=*", "--numeric-owner", "--anchored", *excluded,
                           "-cpf", "-", "."], stdout=subprocess.PIPE) as process:
        try:
            subprocess.run(["tar", "-C", output, "--acls", "--xattrs", "--xattrs-include=*",
                            "--numeric-owner", "-xpf", "-"], stdin=process.stdout, check=True)
        finally:
            process.stdout.close()
        require(process.wait() == 0, "Incomplete system copy")
    for directory in EMPTY:
        target = output / directory
        require(not (target.is_dir() and not target.is_symlink() and any(target.iterdir())),
                "Unexpected state in a directory that must be empty")
    for pattern in OMIT:
        require(not any(output.glob(pattern)), "Unexpected state in the new filesystem")


def write(root, path, content, mode):
    file = root / path
    file.parent.mkdir(exist_ok=True, parents=True)
    with file.open("x") as dest:
        dest.write(content)
    file.chmod(mode)


def defaults(output, profile):
    require(profile in ("core", "desktop"), "Unexpected build profile")
    write(output, "etc/fstab", "", 0o644)
    write(output, "etc/hostname", "blasto\n", 0o644)
    write(output, "etc/machine-id", "", 0o444)
    bus = output / "var/lib/dbus/machine-id"
    bus.parent.mkdir(parents=True, exist_ok=True)
    bus.symlink_to("/etc/machine-id")
    write(output, "etc/netplan/90-blasto.yaml", "network:\n  version: 2\n" + (
        "  renderer: NetworkManager\n" if profile == "desktop" else
        "  ethernets:\n    ethernet:\n      match: {name: 'e*'}\n      dhcp4: true\n"), 0o600)
    for path in ("var/lib/apt/lists/partial", "var/cache/apt/archives/partial"):
        (output / path).mkdir(mode=0o700, parents=True)
    home = output / "home/blasto"
    shutil.copytree(output / "etc/skel", home, symlinks=True)
    home.chmod(0o750)


def main():
    # No command-line disk selection. The initramfs has mounted the two
    # dedicated virtio devices after checking their serials and direction.
    output = Path("/run/new")
    profile, = sys.argv[1:]
    require(os.geteuid() == 0 and output.is_mount() and os.statvfs("/").f_flag & os.ST_RDONLY,
            "Use the offline media build guest")
    require((profile == "desktop") == Path("/usr/bin/startlxqt").is_file(), "Mismatched desktop")
    require(Path("/etc/cloud/cloud-init.disabled").is_file(), "Expected a completed build")
    (output / "lost+found").rmdir()
    copy_files(Path("/"), output)
    defaults(output, profile)
    home = output / "home/blasto"
    if profile == "desktop":
        subprocess.run(["bash", "/run/defaults", home], check=True)
    subprocess.run(["chown", "-R", "blasto:blasto", home], check=True)
    for path in ("var/lib/apt/lists/partial", "var/cache/apt/archives/partial"):
        subprocess.run(["chown", "_apt:root", output / path], check=True)
    for path in ("var/lib/dpkg/status", "etc/shadow", "usr/lib/os-release"):
        subprocess.run(["cmp", "/" + path, output / path], check=True)


if __name__ == "__main__":
    main()
