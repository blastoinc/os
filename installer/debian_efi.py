"""Debian EFI files for the opt-in offline QEMU installation test."""
from dataclasses import dataclass
import hashlib
from pathlib import Path

from checkpoints import UUID, directory, regular, require, run

# The ordinary installer, Windows kits and installed system omit this directory.
# The test builds it inside the private initramfs from tests/secure-boot.sha256.
LIVE = Path("/usr/lib/blasto-live")
SYS = Path("/sys")
CMDLINE = Path("/proc/cmdline")
NAMESPACE = "-8be4df61-93ca-11d2-aa0d-00e098032b8c"
# These are disk GRUB files, not the optical loaders used by the temporary DVD.
PROGRAMS = {
    "amd64": (
        ("BOOTX64.EFI", "e103c5d02657879f141b086ed703584d28bb9e2721b423333be085ee1b4d397b"),
        ("grubx64.efi", "970bccf30d50a10b6f8559474a8de0f61218431c0f969a22231f8c8542573565"),
    ),
    "arm64": (
        ("BOOTAA64.EFI", "e5446d2a09dfae3fa476e7635e3d25733afefa3c821932c0684e1f57b60a4744"),
        ("grubaa64.efi", "17d0c5c79f3f941eabee2d577171021b5ec37dc44b68e3a0a8dd148e43d1146f"),
    ),
}


def requested():
    # A missing or unreadable GRUB supplement must not select the ordinary installer.
    args = [arg for arg in CMDLINE.read_bytes().split() if arg.partition(b"=")[0] == b"blasto.efi_test"]
    try:
        (LIVE / "test-efi").lstat()
    except FileNotFoundError:
        require(not args, "Missing Debian EFI test files.")
        return False
    require(args == [b"blasto.efi_test=1"], "Unexpected Debian EFI test files.")
    return True


def check_action(op, windows):
    if requested():
        require(not windows and op not in ("repair-efi", "check-efi"),
                "The EFI test media cannot set up Windows dual boot or repair a single unsigned loader.")


def check_guest():
    require(regular(LIVE / "target-kind").read_bytes() == b"blank\n", "Use the blank disk test media.")
    require(run("systemd-detect-virt", "--vm") == "qemu" and
            [p.name for p in (SYS / "class/net").iterdir()] == ["lo"],
            "This test requires an isolated QEMU guest.")
    for name, value in (("SecureBoot", 1), ("SetupMode", 0)):
        var = SYS / "firmware/efi/efivars" / (name + NAMESPACE)
        with var.open("rb") as stream:
            raw = stream.read(6)
        require(len(raw) == 5 and raw[4] == value, "Use enrolled firmware with Secure Boot enabled.")
    require((SYS / "kernel/security/lockdown").read_text().strip() == "none [integrity] confidentiality",
            "This test requires kernel integrity lockdown.")


@dataclass(frozen=True)
class Pair:
    arch: str
    shim: bytes
    grub: bytes

    def validate(self, arch):
        require(self.arch == arch and arch in PROGRAMS, "Wrong Debian EFI architecture.")
        for (name, digest), data in zip(PROGRAMS[arch], (self.shim, self.grub)):
            require(hashlib.sha256(data).hexdigest() == digest, "Unexpected Debian EFI file " + name)

    def stage(self, work, uuid, arch):
        """Only in installer scratch space. The firmware entry point must be published last."""
        self.validate(arch)
        require(UUID.fullmatch(uuid), "Invalid root identifier.")
        (shim, _), (grub, _) = PROGRAMS[arch]
        config = (f"search --no-floppy --fs-uuid --set=root {uuid}\n"
                  "configfile /@root/boot/blasto.cfg\n").encode("ascii")
        result = []
        for leaf, payload in (("grub.cfg", config), (grub, self.grub), (shim, self.shim)):
            path = work / leaf
            with path.open("xb") as stream:
                stream.write(payload)
            require(path.read_bytes() == payload, "Incomplete staged EFI file.")
            result.append(path)
        return result


def prepare(arch):
    """Validate both programs before partitioning. Never take a path or digest from the client."""
    if not requested():
        return None
    require(arch in PROGRAMS, "Unsupported Debian EFI architecture.")
    check_guest()
    folder = LIVE / "test-efi"
    directory(LIVE)
    directory(folder)
    require({p.name for p in folder.iterdir()} == {name for name, _ in PROGRAMS[arch]},
            "Expected a complete Debian EFI pair.")
    payloads = []
    for name, _ in PROGRAMS[arch]:
        path = regular(folder / name)
        require(path.stat().st_size <= 8 * 1024**2, "Oversized Debian EFI program.")
        payloads.append(path.read_bytes())
    result = Pair(arch, *payloads)
    result.validate(arch)
    return result
