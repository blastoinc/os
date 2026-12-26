"""Read-only preflight for explicit native KVM live and installation tests."""
import grp
import os
from pathlib import Path
import stat
import sys

CPUS = {"amd64": "x86_64", "arm64": "aarch64"}


def host_device(arch):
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
    return device, info


def preflight(arch):
    device, _ = host_device(arch)
    if not os.access(device, os.R_OK | os.W_OK):
        raise ValueError("This account cannot use KVM.")


def hosted_command(arch, phase, env):
    # Only the explicit workflow on a disposable runner gets this path.
    if (env.get("BLASTO_KVM_RUNNER") != "github-hosted" or env.get("GITHUB_ACTIONS") != "true" or
            env.get("RUNNER_OS") != "Linux" or env.get("GITHUB_REF") != "refs/heads/main" or
            env.get("GITHUB_EVENT_NAME") != "workflow_dispatch" or phase not in ("preflight", "boot", "install")):
        raise ValueError("Expected a manual Linux test on a GitHub-hosted runner on main.")
    device, info = host_device(arch)
    tests = Path(__file__).resolve().parent
    program = {
        "preflight": [str(tests / "live_kvm.py"), arch],
        "boot": [str(tests / "boot.py"), arch, "--profile", "core", "--live-kvm"],
        "install": [str(tests / "install_kvm.py"), arch],
    }[phase]
    command = ["/usr/bin/python3", "-IS", *program]
    if os.access(device, os.R_OK | os.W_OK):
        return command
    # Use the existing device group for just this command and its children.
    # Never change permissions, edit group membership or run QEMU as root.
    try:
        group = grp.getgrnam("kvm").gr_gid
    except KeyError:
        raise ValueError("The runner has no KVM group.") from None
    if (group == 0 or info.st_uid != 0 or info.st_gid != group or
            info.st_mode & 0o060 != 0o060 or os.getuid() != os.geteuid()):
        raise ValueError("Expected a root-owned KVM device with read/write access for the KVM group.")
    # The hosted sudo policy supports ordinary non-interactive admin tools,
    # but not sudo -g. Only setpriv starts privileged. Drop all extra groups
    # and capabilities before the first instruction from the checkout runs.
    return ["/usr/bin/sudo", "-n", "--", "/usr/bin/setpriv",
            f"--reuid={os.geteuid()}", f"--regid={group}", "--clear-groups",
            "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all",
            "--no-new-privs", "--reset-env", "--", *command]


if __name__ == "__main__":
    try:
        if len(sys.argv) == 4 and sys.argv[1] == "--hosted":
            args = hosted_command(sys.argv[2], sys.argv[3], os.environ)
            if args[0] == "/usr/bin/sudo":
                print("Using the runner account with the KVM group for " + sys.argv[3], flush=True)
            os.execv(args[0], args)
        if len(sys.argv) != 2:
            raise ValueError("Choose amd64 or arm64.")
        preflight(sys.argv[1])
    except (OSError, ValueError) as exc:
        sys.exit(f"Unable to start a KVM test. {exc}")
