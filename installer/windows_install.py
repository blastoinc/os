"""Live-only dual boot. No GPT writer, Windows filesystem writes or user paths."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import struct
import tempfile

from binding import exclusive, mapped
from checkpoints import KEY, MIB, Store, UUID, require, run
import delivery
from install import mounted, populate, preflight
import target
import windows_disk as gpt
import windows_uefi as firmware

ACTION = "/usr/lib/blasto/windows-action"


@dataclass(frozen=True)
class Review:
    layout: gpt.Layout
    firmware: firmware.Firmware
    fat: str

    def phrase(self, disk):
        evidence = self.layout.fingerprint + self.firmware.order + self.firmware.original + self.fat.encode()
        tag = hashlib.sha256(evidence + disk.identity.encode()).hexdigest()[:8]
        return f"INSTALL {disk.name} {tag}"

    def guard(self, disk, state, confirmation, required):
        expected = self.phrase(disk) + " " + self.layout.code
        consent = "inspect" if not confirmation else "matched" if confirmation == expected else "wrong"
        decision = run(ACTION, "windows-uefi-reserved", disk.profile, str(self.layout.capacity // MIB),
                       state, consent)
        require(decision == required, f"Dual boot refused ({decision}). Check the Windows reservation and code.")


@contextmanager
def volume(disk, fd, part, write=False):
    require(part.kind in (gpt.BOOT, gpt.ROOT) or (part.kind == gpt.EFI and not write),
            "Windows partitions are protected.")
    with mapped(disk, fd, write, region=(part.start, part.size)) as device:
        yield device


def read_efi(disk, fd, layout):
    # No writable handle for the Windows ESP is ever passed to a filesystem tool.
    with volume(disk, fd, layout.one(gpt.EFI)) as device:
        require(run("blkid", "-p", "-s", "TYPE", "-o", "value", device.path) == "vfat",
                "Windows EFI volume unavailable.")
        fat = run("blkid", "-p", "-s", "UUID", "-o", "value", device.path)
        require(re.fullmatch("[0-9A-F]{4}-[0-9A-F]{4}", fat), "Missing Windows EFI volume ID.")
        with tempfile.TemporaryDirectory(dir="/run") as work, mounted(
                device.path, Path(work), "ro,nodev,nosuid,noexec,umask=0077") as root:
            loader = root / "EFI/Microsoft/Boot/bootmgfw.efi"
            require(loader.is_file(), "Windows Boot Manager is missing.")
            with loader.open("rb") as file:
                header = file.read(64)
                require(len(header) == 64 and header.startswith(b"MZ"), "Invalid Windows boot file.")
                offset, = struct.unpack_from("<I", header, 60)
                require(64 <= offset <= 65536, "Invalid Windows executable header.")
                file.seek(offset)
                machine = {"amd64": 0x8664, "arm64": 0xaa64}[layout.arch]
                require(file.read(6) == b"PE\0\0" + struct.pack("<H", machine),
                        "Windows and Blasto must use the same architecture.")
        return fat


def review(disk, fd, arch):
    require(disk.state == "occupied", "Run Blasto Setup in Windows to reserve space first.")
    layout = gpt.inspect(fd, disk.size, arch)
    require(run("findmnt", "-nro", "FSTYPE", "-M", firmware.VARIABLES) == "efivarfs",
            "UEFI variables are unavailable.")
    return Review(layout, firmware.inspect(layout), read_efi(disk, fd, layout))


def preview(disk, arch):
    with exclusive(disk, write=False) as fd:
        plan = review(disk, fd, arch)
        plan.guard(disk, "reserved", "", "review-reservation")
    boot, root = (plan.layout.one(kind) for kind in (gpt.BOOT, gpt.ROOT))
    return {"confirmation": plan.phrase(disk),
            "windows": {"boot": str(disk.part(boot.number)), "system": str(disk.part(root.number)),
                        "capacity": plan.layout.capacity // MIB, "start": boot.start // MIB}}


def empty(fd, part, report=None):
    return target.scan_region(fd, part.start, part.size, report) == "zeroed"


@dataclass(frozen=True)
class Pair:
    boot: object
    root: object
    layout: gpt.Layout

    def check(self):
        self.boot.check()
        self.root.check()
        require(gpt.inspect(self.boot.source, self.layout.size, self.layout.arch) == self.layout,
                "The disk layout changed during setup.")


def install(disk, confirmation, progress, actions, trial, account, docker, **options):
    require(account.mode == "owner", "Dual boot requires a password-protected owner.")
    kernel, arch = preflight()
    with exclusive(disk, write=False) as fd:
        plan = review(disk, fd, arch)
        plan.guard(disk, "reserved", confirmation, "inspect-both-partitions")
    with delivery.confirmed(actions, trial, disk, arch, docker, account.mode, progress, **options) as products:
        require(target.detect(windows=True) == disk, "The Windows disk changed.")
        with exclusive(disk, write=True) as fd:
            require(review(disk, fd, arch) == plan, "Check the Windows disk and firmware again.")
            boot, system = (plan.layout.one(kind) for kind in (gpt.BOOT, gpt.ROOT))
            progress("Checking every block of both Blasto partitions")
            verified = (empty(fd, boot, lambda n: progress(f"Checking the Blasto boot partition · {n}%")) and
                        empty(fd, system, lambda n: progress(f"Checking the Blasto system partition · {n}%")))
            state = "empty-pair" if verified else "occupied"
            plan.guard(disk, state, confirmation, "install-in-pair")
            require(gpt.inspect(fd, disk.size, arch) == plan.layout and
                    firmware.inspect(plan.layout) == plan.firmware, "Reservation or firmware changed.")
            progress("Creating filesystems only inside the verified Blasto partitions")
            with volume(disk, fd, boot, True) as a, volume(disk, fd, system, True) as b:
                pair = Pair(a, b, plan.layout)
                key = populate(pair, a.path, b.path, kernel, arch, progress, products, account, windows=plan)
            require(review(disk, fd, arch) == plan, "Windows boot configuration changed during setup.")
            plan.guard(disk, "checkpoint-and-loader", confirmation, "add-boot-choice")
            progress("Adding the UEFI choice with Windows as the default")
            firmware.register(plan.layout, plan.firmware)
            return key


GROWROOT = "etc/growroot-disabled"


def protected(root):
    marker = root / GROWROOT
    require(not (root / "etc").is_symlink() and not marker.is_symlink() and marker.is_file(),
            "The system must disable automatic partition expansion before boot.")


def protect(root):
    # cloud-initramfs-growroot runs before cloud-init or systemd. Its separate
    # opt-out must be on the mounted root, including every recovery snapshot.
    require(not (root / "etc").is_symlink(), "Invalid system configuration directory.")
    marker = root / GROWROOT
    if not marker.exists() and not marker.is_symlink():
        marker.touch(mode=0o644, exist_ok=False)
    protected(root)


@contextmanager
def recovery(disk, *, approved=None):
    write = approved is not None
    arch = run("dpkg", "--print-architecture")
    with exclusive(disk, write) as fd:
        layout = gpt.inspect(fd, disk.size, arch)
        with volume(disk, fd, layout.one(gpt.BOOT)) as loader:
            fat = run("blkid", "-p", "-s", "UUID", "-o", "value", loader.path)
            require(re.fullmatch("[0-9A-F]{4}-[0-9A-F]{4}", fat), "Cannot identify the Blasto boot volume.")
        mode = "rw" if write else "ro,rescue=nologreplay"
        with volume(disk, fd, layout.one(gpt.ROOT), write) as system:
            require(run("blkid", "-p", "-s", "TYPE", "-o", "value", system.path) == "btrfs",
                    "Expected an installed Blasto system.")
            observed = layout, fat, run("blkid", "-p", "-s", "UUID", "-o", "value", system.path)
            require(not write or observed == approved, "The Windows reservation changed before restore.")
            with tempfile.TemporaryDirectory(dir="/run") as work, mounted(
                    system.path, Path(work), mode + ",subvolid=5,nodev,nosuid,noexec") as top:
                store = Store(top)
                proof = top / ".blasto-windows"
                require(not proof.is_symlink() and proof.is_file() and proof.stat().st_size < 128 and
                        proof.read_text() == f"{layout.code} {store.uuid} {fat}\n",
                        "The Windows reservation no longer matches this checkpoint volume.")
                store.offline()
                require(store.uuid == observed[2], "The system volume changed.")
                yield store, observed


def restore(disk, confirmation):
    fields = confirmation.split(" ")
    require(len(fields) == 3 and fields[0] == "RESTORE" and UUID.fullmatch(fields[1])
            and KEY.fullmatch(fields[2]), "Invalid checkpoint selection.")
    _, uuid, key = fields
    with recovery(disk) as (store, observed):
        require(store.uuid == uuid, "The installation changed.")
        source, _ = store.verify(key)
        protected(source)
    require(target.detect(windows=True) == disk, "The Windows disk changed.")
    with recovery(disk, approved=observed) as (store, _):
        source, _ = store.verify(key)
        protected(source)
        return store.restore(key, confirmation)
