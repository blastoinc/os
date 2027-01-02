"""Simulate the installed guest's package database, kernel interfaces and system replies."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import preview_installed as probe


CASES = (
    ("amd64", "core", "qemu", "fresh", "vda", "virtio", "virtio_blk"),
    ("arm64", "core", "kvm", "app", "sda", "virtio", "virtio_scsi"),
    ("amd64", "core", "parallels", "restored", "sda", "pci", "ahci"),
    ("arm64", "desktop", "parallels", "fresh", "nvme0n1", "pci", "nvme"),
    ("amd64", "desktop", "vmware", "app", "sda", "pci", "vmw_pvscsi"),
    ("amd64", "desktop", "microsoft", "restored", "sda", "vmbus", "hv_storvsc"),
    ("arm64", "core", "vmware", "fresh", "nvme12n4", "pci", "nvme"),
    ("amd64", "core", "vmware", "app", "sda", "pci", "mptspi"),
    ("arm64", "desktop", "qemu", "restored", "sda", "pci", "mpt3sas"),
    ("amd64", "desktop", "qemu", "app", "sda", "pci", "ata_piix"),
    ("amd64", "core", "microsoft", "app", "sda", "vmbus", "hv_storvsc"),
    ("arm64", "desktop", "kvm", "app", "vda", "virtio", "virtio_blk"),
)
PRIVATE = "private-disk-identity"


def setup(root, n):
    base = 4 if n in (26, 27) or 48 <= n <= 55 else 0
    cpu, edition, family, phase, name, bus, driver = CASES[n if n < len(CASES) else base]
    app = probe.APPS[edition]
    args = [cpu, edition, family, phase]
    if 12 <= n <= 15:
        args[n - 12] = PRIVATE
    if n == 16:
        args.pop()
    if n == 17:
        args.append(PRIVATE)

    def write(path, value="", mode=0o644):
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value)
        p.chmod(mode)

    if n != 23:
        (root / "sys/firmware/efi").mkdir(parents=True)
    write("etc/os-release", "IMAGE_ID=" + (PRIVATE if n == 24 else "blasto-os") + "\n")
    if n in (25, 56, 57):
        write({25: "usr/bin/blasto-install", 56: "usr/lib/blasto-live/label", 57: "etc/sudoers.d/blasto-live"}[n])
    if n == 28:
        (root / "usr/sbin/blasto-checkpoint").mkdir(parents=True)
    else:
        write("usr/sbin/blasto-checkpoint", mode=0o644 if n == 29 else 0o755)
    if n == 26:
        (root / "usr/bin/startlxqt").mkdir(parents=True)
    elif (edition == "desktop" and n != 27) or n == 30:
        write("usr/bin/startlxqt", mode=0o755)
    if n == 51:
        (root / "usr/bin" / app).mkdir(parents=True)
    elif n == 60:
        target = root / "usr/bin" / app
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to("missing")
    elif (phase == "app" and n not in (49, 50)) or n == 47:
        write("usr/bin/" + app, mode=0o644 if n == 52 else 0o755)

    sysfs = root / "sys"
    block = sysfs / "block"
    (block / "sr0").mkdir(parents=True)
    controller = sysfs / "devices" / PRIVATE
    disk = controller / "child" / name
    disk.mkdir(parents=True)
    if n != 31:
        (block / name).symlink_to(disk)
    if n == 32:
        write(block / "sdb/ro", "0")
    if n in (0, 11):
        write(block / "vdb/ro", "1")
    prefix = name + ("p" if name.startswith("nvme") else "")
    for index in range(1, (2 if n == 33 else 4 if n == 34 else 3)):
        write(disk / (prefix + str(index)) / "partition", str(index))
    write(disk / "removable", "1" if n == 39 else "0")
    write(disk / "ro", "1" if n == 40 else "0")
    write(disk / "size", {41: "0", 42: "5123", 43: PRIVATE}.get(n, "50331648") + "\n")
    write(disk / "queue/logical_block_size", "4096" if n == 44 else "512")
    bound = sysfs / "bus" / ("other" if n == 62 else bus)
    directory = (root if n == 46 else bound) / "drivers" / (PRIVATE if n == 45 else driver)
    directory.mkdir(parents=True)
    if n != 58:
        (controller / "driver").symlink_to(directory)
    (controller / "subsystem").symlink_to(sysfs / "devices" if n == 63 else bound)
    mounts = {"/boot/efi": f"/dev/{prefix}1 vfat", "/": f"/dev/{prefix}2[/@root] btrfs",
              "/home": f"/dev/{prefix}2[/@home] btrfs", "/var/log": f"/dev/{prefix}2[/@log] btrfs"}
    if 35 <= n <= 38:
        mounts[list(mounts)[n - 35]] = "/dev/" + PRIVATE + " ext4"

    def run(argv, **kwargs):
        assert argv[0].startswith("/usr/bin/") and kwargs == {
            "stdin": subprocess.DEVNULL, "timeout": 10, "text": True,
            "capture_output": True, "env": {"LC_ALL": "C", "PATH": "/usr/bin:/bin"}}
        cmd, *words = argv
        status, answer, error = 0, "", ""
        if cmd == "/usr/bin/systemd-detect-virt":
            assert words in (["--vm"], ["--container"])
            if n == 59:
                raise subprocess.TimeoutExpired(argv, 10, PRIVATE)
            if words == ["--container"]:
                status, answer = (0, "docker") if n == 20 else (1, "none")
            else:
                answer = PRIVATE if n == 21 else family
        elif cmd == "/usr/bin/dpkg":
            assert words == ["--print-architecture"]
            answer = PRIVATE if n == 22 else cpu
        elif cmd == "/usr/bin/dpkg-query":
            assert words[:-1] == ["-W", r"-f=${Status} ${Architecture}\n"]
            assert words[-1] in ("blasto-hw", app)
            answer = ("hold" if n == 11 else "install") + " ok installed " + cpu
            if words[-1] == "blasto-hw" and n == 61:
                answer = PRIVATE
            if words[-1] == app:
                if phase != "app" or n == 49:
                    status, answer = 1, ""
                    error = f"dpkg-query: no packages found matching {app}\n"
                if n == 48:
                    status, error = 2, PRIVATE
                if n == 53:
                    answer = "install ok installed arm64"
                if n == 54:
                    answer = "install ok unpacked amd64"
                if n == 55:
                    error = PRIVATE
        else:
            assert cmd == "/usr/bin/findmnt" and words[:-1] == ["-knro", "SOURCE,FSTYPE", "-M"]
            answer = mounts[words[-1]]
        return subprocess.CompletedProcess(argv, status, answer + "\n" if answer else "", error)

    out, errors = StringIO(), StringIO()
    fake = SimpleNamespace(path=probe.os.path, access=probe.os.access, X_OK=probe.os.X_OK,
                           getuid=lambda: 0 if n == 18 else 1000,
                           geteuid=lambda: 0 if n in (18, 19) else 1000,
                           uname=lambda: SimpleNamespace(machine=probe.CPUS[cpu]))
    with patch.object(probe, "os", fake), patch.object(subprocess, "run", side_effect=run) as query, \
            redirect_stdout(out), redirect_stderr(errors):
        rc = probe.main(args, root)
    assert PRIVATE not in out.getvalue() + errors.getvalue()
    if 12 <= n < 20:
        query.assert_not_called()
    if rc:
        assert rc == (2 if 12 <= n < 18 else 1) and errors.getvalue() and not out.getvalue()
        return 0
    assert not errors.getvalue()
    assert out.getvalue().splitlines() == [
        f"Blasto OS | {cpu} | {edition} | VM {family}", f"Disk | {driver} | 24576 MiB | 512 byte sectors",
        "Boot | UEFI | EFI on partition 1 | Btrfs root, home and log on partition 2",
        f"Observation | {phase} | {app} {'installed' if phase == 'app' else 'absent'}"]
    return 1


def measure(scenario):
    with tempfile.TemporaryDirectory() as path:
        return setup(Path(path), scenario)
