"""Compare compiler output, then measure selected programs on an ARM64 Linux host."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
# Only direct Blasto decisions and the unprivileged guest-report collector.
# Keep test and executable selection independent of both spec inputs and the workflow.
POLICIES = {
    "apps-common-catalog": "common-app",
    "apps-selection": "app-choice",
    "apps-stack-action": "stack-action",
    "docker-preview": "engine",
    "hardware-wifi": "adviser",
    "install-action": "install-action",
    "install-guest-check": "guest-check",
    "install-target": "plan-fixture",
    "recovery-checkpoint": "snapshot",
    "recovery-transaction": "transaction",
    "release-download": "download",
    "resources-budget": "budget",
    "resources-live": "budget",
    "vm-host": "virtualization",
    "windows-action": "windows-action",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def generated(folder):
    files = sorted(folder.glob("*.rs"))
    require(set(POLICIES.values()) <= {p.stem for p in files}, "Incomplete compiler output.")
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
    for tool in sorted(set(POLICIES.values())):
        path = folder / (tool + "-arm64")
        executable(path, tool)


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
    for name in POLICIES:
        specs.measure(ROOT / "spec" / (name + ".blastospec"), "arm64")
    print(f"Native ARM64 checks passed for {len(POLICIES)} operations.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
