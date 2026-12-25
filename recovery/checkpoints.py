"""Btrfs checkpoint operations for Blasto's single-disk VM layout.

The caller owns the top-level mount. Never run files from a mounted target.
"""
from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess

MIB = 1024 * 1024
SUBVOLUMES = ("@root", "@home", "@log", "@docker", "@containerd", "@snapshots")
KEY = re.compile(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}")
KERNEL = re.compile(r"[0-9][A-Za-z0-9.+_~-]{1,127}")
UUID = re.compile(r"[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}")
POLICY = "/usr/lib/blasto/snapshot"


class Refused(RuntimeError):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def run(*command):
    result = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True,
                            env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})
    return result.stdout.strip()


def token():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + secrets.token_hex(6)


def directory(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
            f"Expected a root-owned directory protected from other writers at {path}")
    return info


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_size > 0
            and not info.st_mode & 0o022, f"Unsafe or empty system file at {path}")
    return path


def digest(root, name):
    path = root
    for part in name.split("/")[:-1]:
        path = path / part
        directory(path)
    with regular(root / name).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


# On fast disks systemd can request the key while the virtual display is
# still inactive. Bound the wait for the initial device events. Absence of
# a graphics adapter must never prevent unlocking via the serial console.
HOME_UNIT = r"etc/systemd/system/systemd-cryptsetup@blasto\x2dhome.service.d/20-input.conf"
HOME_INPUT = ("[Unit]\nAfter=systemd-udev-trigger.service\n"
              "[Service]\nExecStartPre=-/usr/bin/udevadm settle --timeout=30\n")
HOME_MOUNT = "/dev/mapper/blasto-home /home btrfs defaults,subvol=@home,compress=zstd:1 0 0"


def home_record(path):
    if not os.path.lexists(path):
        return None
    require(regular(path).stat().st_size <= 128, "Invalid encrypted home record.")
    ids = path.read_text().split()
    require(len(ids) == 2 and ids[0] != ids[1] and all(UUID.fullmatch(item) for item in ids),
            "Invalid encrypted home identifiers.")
    return tuple(ids)


def crypttab(luks):
    require(UUID.fullmatch(luks), "Invalid home partition ID.")
    return f"blasto-home UUID={luks} none luks,password-cache=no\n"


def home_configuration(root):
    directory(root / "etc")
    ids = home_record(root / "etc/blasto-home")
    if ids:
        require(regular(root / "etc/crypttab").stat().st_size <= 4096 and
                (root / "etc/crypttab").read_text() == crypttab(ids[0]), "Unexpected encrypted home settings.")
        path = root
        for parent in HOME_UNIT.split("/")[:-1]:
            path = path / parent
            directory(path)
        require(regular(root / HOME_UNIT).stat().st_size == len(HOME_INPUT) and
                (root / HOME_UNIT).read_bytes() == HOME_INPUT.encode(), "Unexpected home unlock unit.")
        fstab = regular(root / "etc/fstab")
        require(fstab.stat().st_size <= 16384, "Unexpected filesystem table.")
        rows = [r.split() for r in fstab.read_text().splitlines()]
        require([row for row in rows if len(row) >= 2 and row[1] == "/home"] == [HOME_MOUNT.split()],
                "Expected a mandatory encrypted home mount.")
    return ids


def boot_files(root, kernel):
    require(KERNEL.fullmatch(kernel), "Invalid kernel name")
    files = {name: digest(root, name) for name in ("etc/fstab", "var/lib/dpkg/status", "boot/blasto.cfg")}
    if home_configuration(root):
        for name in ("etc/blasto-home", "etc/crypttab", HOME_UNIT, "usr/bin/systemd-cryptsetup",
                     "usr/lib/systemd/system-generators/systemd-cryptsetup-generator"):
            files[name] = digest(root, name)
    config = root / "boot/blasto.cfg"
    require(config.stat().st_size < 1024 * 1024, "Unexpected menu size")
    text = config.read_text()
    if text.startswith("# Blasto kernel menu ") or (root / "usr/lib/blasto/bootmenu.py").exists():
        # Import the caller's trusted code. Never load a module from a snapshot.
        from bootmenu import recorded
        files["etc/blasto-root"] = digest(root, "etc/blasto-root")
        kernels = recorded(text, (root / "etc/blasto-root").read_text().strip(), kernel)
    else:
        # Retain verification of the original fixed one-kernel checkpoints.
        kernels = (kernel,)
    for name in kernels:
        for path in (f"boot/vmlinuz-{name}", f"boot/initrd.img-{name}",
                     f"usr/lib/modules/{name}/modules.dep"):
            files[path] = digest(root, path)
    return files


def exchange(left, right):
    # The failed system stays mounted nowhere and remains available for diagnosis.
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    at_fdcwd, rename_exchange = -100, 2
    if rename(at_fdcwd, os.fsencode(left), at_fdcwd, os.fsencode(right), rename_exchange):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def available(top, uuid):
    # Count only already allocated, unused metadata. Never assume another
    # metadata block group can be allocated from the device's free bytes.
    # Commit pending writes before reading pinned metadata and reservation
    # counters. A just-copied system can have a full transaction in memory.
    run("btrfs", "filesystem", "sync", top)
    stats = os.statvfs(top)
    data = stats.f_bavail * stats.f_frsize
    counters = Path("/sys/fs/btrfs") / uuid / "allocation/metadata"

    def read(field):
        value = int((counters / field).read_text())
        require(value >= 0, "Unknown Btrfs space accounting")
        return value

    metadata = read("total_bytes") - sum(read(name) for name in (
        "bytes_used", "bytes_reserved", "bytes_pinned", "bytes_may_use", "bytes_readonly"))
    return data // MIB, max(metadata, 0) // MIB


class Store:
    def __init__(self, top):
        self.top = Path(top)
        require(self.top.is_absolute() and self.top.resolve() == self.top, "Unexpected mount path")
        directory(self.top)
        mount = run("findmnt", "-nro", "FSTYPE,FSROOT,UUID", "-M", self.top).split()
        require(len(mount) == 3 and mount[:2] == ["btrfs", "/"] and UUID.fullmatch(mount[2]),
                "Need the Btrfs top-level mount")
        self.uuid = mount[2]
        require(run("btrfs", "inspect-internal", "rootid", self.top) == "5",
                "Expected Btrfs subvolume ID 5")
        devices = Path("/sys/fs/btrfs") / self.uuid / "devices"
        require(len(list(devices.iterdir())) == 1, "Expected a single-device Btrfs filesystem")
        layout = regular(self.top / ".blasto-layout").read_text().strip()
        require(layout == f"btrfs-root-v1 {self.uuid}", "Unrecognized system disk")
        for name in SUBVOLUMES:
            require(directory(self.top / name).st_ino == 256, f"Missing subvolume {name}")
        self.home = home_record(self.top / ".blasto-home")
        if self.home:
            # Preserve the v1 root layout. Never use its placeholder for user files.
            reserved = self.top / "@home"
            require(self.uuid not in self.home and not any(reserved.iterdir())
                    and not reserved.stat().st_mode & 0o777, "Unexpected unencrypted home data.")
        self.root = self.top / "@root"
        self.snapshots = self.top / "@snapshots"
        require(not self.snapshots.stat().st_mode & 0o077, "Checkpoints must be private")

    @contextmanager
    def locked(self):
        fd = os.open(self.snapshots, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)

    def create(self, kernel, update_mib):
        """Run before a transaction, under the caller's package lock."""
        with self.locked():
            require(type(update_mib) is int and 0 < update_mib <= 4294967295,
                    "A positive update space estimate in MiB is required")
            database = self.root / "var/lib/dpkg"
            require(home_configuration(self.root) == self.home, "Encrypted home configuration changed.")
            before = boot_files(self.root, kernel)
            audit = run("dpkg", f"--admindir={database}", "--audit")
            packages = "inconsistent" if audit else "consistent"
            data, metadata = available(self.top, self.uuid)
            result = run(POLICY, "btrfs-root-v1", packages, str(data), str(metadata), str(update_mib))
            require(result == "create-checkpoint",
                    f"{result} (free data {data} MiB, metadata {metadata} MiB)")
            # The record becomes visible only after both the snapshot and checks succeed.
            key = token()
            pending = self.snapshots / (".pending-" + key)
            pending.mkdir(mode=0o700)
            source = pending / "root"
            run("btrfs", "subvolume", "snapshot", "-r", self.root, source)
            require(run("btrfs", "property", "get", "-ts", source, "ro") == "ro=true",
                    "Checkpoint must be read-only")
            require(boot_files(source, kernel) == before, "System changed during checkpoint")
            manifest = {"version": 1, "disk": self.uuid, "id": key, "kernel": kernel,
                        "subvolume": run("btrfs", "inspect-internal", "rootid", source),
                        "files": before}
            (pending / "checkpoint.json").write_text(json.dumps(manifest, sort_keys=True) + "\n")
            run("btrfs", "filesystem", "sync", self.top)
            pending.rename(self.snapshots / key)
            run("btrfs", "filesystem", "sync", self.top)
            return key

    def verify(self, key):
        require(KEY.fullmatch(key), "Invalid checkpoint name")
        record = self.snapshots / key
        directory(record)
        source = record / "root"
        require(directory(source).st_ino == 256, "Checkpoint is missing")
        manifest = json.loads(regular(record / "checkpoint.json").read_text())
        require(isinstance(manifest, dict) and type(manifest.get("version")) is int and
                manifest["version"] == 1 and manifest.get("disk") == self.uuid and manifest.get("id") == key
                and isinstance(manifest.get("kernel"), str) and isinstance(manifest.get("files"), dict)
                and manifest["subvolume"] == run("btrfs", "inspect-internal", "rootid", source),
                "Checkpoint identity changed")
        require(run("btrfs", "property", "get", "-ts", source, "ro") == "ro=true",
                "Checkpoint is writable")
        require(home_configuration(source) == self.home, "Checkpoint home configuration changed.")
        require(boot_files(source, manifest["kernel"]) == manifest["files"],
                "Checkpoint files changed")
        return source, manifest

    def offline(self):
        volumes = run("findmnt", "-rn", "-t", "btrfs", "-o", "UUID,TARGET").splitlines()
        paths = [line.split()[1] for line in volumes if line.split()[0] == self.uuid]
        require(paths == [str(self.top)], "Recovery requires an offline system disk")

    def restore(self, key, confirmation):
        with self.locked():
            self.offline()
            source, manifest = self.verify(key)
            require(confirmation == f"RESTORE {self.uuid} {key}", "Cancelled. No root was changed.")
            failed = self.top / ("@failed-" + token())
            run("btrfs", "subvolume", "snapshot", source, failed)
            require(run("btrfs", "property", "get", "-ts", failed, "ro") == "ro=false",
                    "Recovery clone must be writable")
            require(boot_files(failed, manifest["kernel"]) == manifest["files"],
                    "Recovery clone failed validation")
            run("btrfs", "filesystem", "sync", self.top)
            self.offline()
            exchange(self.root, failed)
            run("btrfs", "filesystem", "sync", self.top)
            return failed.name
