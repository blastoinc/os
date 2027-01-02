"""Compare compiler output, then measure all current Blasto programs on an ARM64 Linux host."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
# Fix the operation and executable lists here. Neither the workflow inputs nor
# examples in a spec choose what runs on the host.
POLICIES = {
    "account-local": ("account-action",),
    "apps-common-catalog": ("common-app",),
    "apps-selection": ("app-choice",),
    "apps-stack-action": ("stack-action",),
    "docker-preview": ("engine",),
    "docker-setup": ("engine-choice", "app-choice", "transaction"),
    "efi-recovery": ("efi-action",),
    "hardware-aliases": ("firmware-action",),
    "hardware-ath9k": ("firmware-action",),
    "hardware-links-iwlwifi": ("firmware-action",),
    "hardware-links-atheros": ("firmware-action",),
    "hardware-links-brcm80211": ("firmware-action",),
    "hardware-links-mediatek": ("firmware-action",),
    "hardware-links-realtek": ("firmware-action",),
    "hardware-links-checks": ("firmware-action",),
    "hardware-links-policy": ("firmware-action",),
    "hardware-brcm-board": ("firmware-action",),
    "hardware-cypress": ("firmware-action",),
    "hardware-firmware": ("firmware-action",),
    "hardware-wifi": ("adviser",),
    "install-action": ("install-action",),
    "install-encrypted-home": ("home-action", "account-action"),
    "install-guard": ("install-action", "storage-action"),
    "install-guest-check": ("guest-check",),
    "install-guest-display": ("guest-check",),
    "install-guest-model": ("guest-check",),
    "install-guest-window": ("guest-check",),
    "install-guest-windows": ("guest-check",),
    "install-physical-drivers": ("guest-check",),
    "install-radio-bindings": ("guest-check",),
    "install-pvscsi": ("guest-check",),
    "install-vmware-nvme": ("guest-check",),
    "install-target": ("plan-fixture",),
    "kernel-menu": ("kernel-action",),
    "recovery-checkpoint": ("snapshot",),
    "recovery-transaction": ("transaction",),
    "release-download": ("download",),
    "resources-budget": ("budget",),
    "resources-live": ("budget",),
    "tools-read-only": ("install", "recovery"),
    "vm-host": ("virtualization",),
    "windows-action": ("windows-action",),
}
TOOLS = frozenset(tool for group in POLICIES.values() for tool in group)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def generated(folder):
    files = sorted(folder.glob("*.rs"))
    require(TOOLS <= {p.stem for p in files}, "Incomplete compiler output.")
    result = hashlib.sha256()
    for path in files:
        require(re.fullmatch(r"[a-z][a-z0-9-]*\.rs", path.name) and not path.is_symlink() and
                path.is_file() and 0 < path.stat().st_size <= 1024 * 1024, "Invalid Rust output.")
        result.update(path.name.encode("ascii") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return result.hexdigest()


def executable(path, tool):
    require(not path.is_symlink() and path.is_file() and os.access(path, os.X_OK),
            "Expected an executable file for " + tool)
    with path.open("rb") as stream:
        header = stream.read(64)
    # ELF64, little-endian, ET_EXEC or PIE, EM_AARCH64.
    require(len(header) == 64 and header[:7] == b"\x7fELF\x02\x01\x01" and
            header[16:18] in (b"\x02\0", b"\x03\0") and header[18:20] == b"\xb7\0",
            "Expected an ARM64 ELF executable for " + tool)


def check(folder, expected, *, system, machine, uid, euid, prefix, compiler):
    require(system == "Linux" and machine == "aarch64" and 0 < uid == euid,
            "Use an ordinary user on ARM64 Linux.")
    require(prefix == [], "Run ARM64 programs directly.")
    require(re.fullmatch("[a-f0-9]{64}", expected) and generated(folder) == expected,
            "Generated Rust differs from the reference build.")
    require(compiler is not None, "Missing Blasto compiler.")
    executable(Path(compiler), "blasto")
    for tool in sorted(TOOLS):
        path = folder / (tool + "-arm64")
        executable(path, tool)


class Launches:
    """Count direct executable paths in this test process. Never save arguments."""

    def __init__(self, folder, target):
        self.names = {str(folder / f"{tool}-{target}"): tool for tool in TOOLS}
        self.seen = set()

    def begin(self):
        self.seen.clear()

    def __call__(self, event, args):
        if event == "subprocess.Popen":
            name = self.names.get(os.fsdecode(args[0]))
            if name is not None:
                self.seen.add(name)

    def verify(self, required):
        missing = set(required) - self.seen
        require(not missing, "Missing direct launches for " + ", ".join(sorted(missing)))


def observe(target):
    launches = Launches(OUT, target)
    sys.addaudithook(launches)
    return launches


def main(args):
    if args == ["digest"]:
        print(generated(OUT))
        return
    if len(args) != 2 or args[0] != "verify":
        raise ValueError("Usage: tests/arm_host.py digest | verify REFERENCE_SHA256")
    import specs
    host = os.uname()
    check(OUT, args[1], system=host.sysname, machine=host.machine, uid=os.getuid(),
          euid=os.geteuid(), prefix=specs.TARGETS["arm64"], compiler=shutil.which("blasto"))
    print("Matched the reference Rust output. Running ARM64 binaries directly.", flush=True)
    launches = observe("arm64")
    for name in POLICIES:
        specs.measure(ROOT / "spec" / (name + ".blastospec"), "arm64", launches=launches)
    print(f"Native ARM64 checks passed for {len(POLICIES)} operations and {len(TOOLS)} programs.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
