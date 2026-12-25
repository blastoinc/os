"""Read-only preflight for an explicitly requested native KVM live boot."""
import os
from pathlib import Path
import stat
import sys

CPUS = {"amd64": "x86_64", "arm64": "aarch64"}


def preflight(arch):
    if arch not in CPUS or os.uname().machine != CPUS[arch]:
        raise ValueError("KVM requires a Linux host with the same CPU architecture as the guest.")
    if os.geteuid() == 0:
        raise ValueError("Run this test from an unprivileged account.")
    device = Path("/dev/kvm")
    info = device.lstat()
    if not stat.S_ISCHR(info.st_mode):
        raise ValueError("Expected a KVM character device.")
    numbers = f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
    if not Path("/sys/class/misc/kvm").samefile(Path("/sys/dev/char") / numbers):
        raise ValueError("The KVM device does not match sysfs.")
    if not os.access(device, os.R_OK | os.W_OK):
        raise ValueError("This account cannot use KVM.")


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("Choose amd64 or arm64.")
        preflight(sys.argv[1])
    except (OSError, ValueError) as exc:
        sys.exit(f"Unable to start a KVM test. {exc}")
