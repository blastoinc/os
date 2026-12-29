"""Measure exports on a patterned disposable volume with no host devices."""
from contextlib import contextmanager, nullcontext
import hashlib
import os
from pathlib import Path
import select
import shutil
import subprocess
import tempfile

import export_boot

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def running(root, target, env):
    # Use the project's actual launcher. Keep its emulator subprocess waiting
    # while the exporter tries to take the same disk lock.
    name = {"amd64": "qemu-system-x86_64", "arm64": "qemu-system-aarch64"}[target]
    wrapper = root / name
    wrapper.write_text("#!/bin/sh\necho started\nread -r stop\n")
    wrapper.chmod(0o755)
    with subprocess.Popen(["scripts/vm", target, "offline"], env=env, cwd=root,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as vm:
        try:
            if not select.select([vm.stdout], [], [], 10)[0] or vm.stdout.readline() != b"started\n":
                raise RuntimeError("Launcher did not reach QEMU")
            yield
        finally:
            vm.communicate(input=b"stop\n", timeout=5)
        if vm.returncode:
            raise RuntimeError(f"Launcher exited {vm.returncode}")


def published(path):
    return {p.name: p.read_bytes() for p in path.iterdir() if p.is_file() and p.name != ".lock"}


def attempt(root, target, scenario, fmt):
    scripts, out = root / "scripts", root / "out"
    scripts.mkdir()
    for name in ("export-vm", "vm"):
        shutil.copy2(ROOT / "scripts" / name, scripts)
    folder = out / target
    folder.mkdir(parents=True)
    tool = export_boot.EXPORT["selector"]()
    if scenario == 9:
        # Even if the other program exists, the native selector is required.
        other = "download-amd64" if tool.name == "download-arm64" else "download-arm64"
        shutil.copy2(tool, out / other)
    else:
        shutil.copy2(tool, out)
        if scenario == 10:
            (out / tool.name).chmod(0o600)
    profile = "desktop" if scenario == 11 else "core"
    disk = folder / f"{profile}.qcow2"
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "16M"], check=True)
    subprocess.run(["qemu-io", "-f", "qcow2", "-c", "write -P 0xaa 0 1M",
                    "-c", "write -P 0x55 15M 1M", disk], check=True, stdout=subprocess.DEVNULL)
    original = hashlib.sha256(disk.read_bytes()).digest()
    src, arch = disk, target
    env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"], BLASTO_PROFILE=profile)
    destination = out / "exports"
    if scenario == 8:
        (root / "elsewhere").mkdir()
        destination.symlink_to(root / "elsewhere")
    else:
        destination.mkdir()
    if scenario == 4:
        src = folder / "alias.qcow2"
        src.symlink_to(disk)
    elif scenario == 5:
        src = folder / "backed.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-F", "qcow2", "-b", disk, "-f", "qcow2", src],
                       check=True)
    elif scenario == 6:
        arch, fmt = "arm64", "vhdx"
    elif scenario == 7:
        # Modify only the temporary candidate directly before real QEMU comparison.
        env["REAL_QEMU_IMG"] = shutil.which("qemu-img")
        wrapper = root / "qemu-img"
        wrapper.write_text("""#!/bin/bash
set -eu
if [[ $1 == compare ]]; then
    candidate=${!#}
    [[ $candidate == */out/exports/tmp*/blasto-core-*.qcow2 ]]
    qemu-io -f qcow2 -c 'write -P 0xbb 512 512' "$candidate"
fi
exec "$REAL_QEMU_IMG" "$@"
""")
        wrapper.chmod(0o755)
    output = destination / f"blasto-{profile}-{arch}.{fmt}"
    checksum = destination / f"{output.name}.sha256"
    if scenario in (2, 3):
        (output if scenario == 2 else checksum).write_bytes(b"must remain untouched")
    before = published(destination)
    with running(root, target, env) if scenario == 1 else nullcontext():
        result = subprocess.run([scripts / "export-vm", src, arch, profile, fmt],
                                env=env, capture_output=True, text=True, timeout=90)
    if hashlib.sha256(disk.read_bytes()).digest() != original:
        raise ValueError("Source changed")
    if result.returncode == 0:
        if before or set(published(destination)) != {output.name, checksum.name}:
            raise ValueError("Unexpected publication")
        subprocess.run(["sha256sum", "-c", checksum.name], check=True, cwd=destination,
                       stdout=subprocess.DEVNULL)
        subprocess.run(["qemu-img", "compare", "-q", "-f", "qcow2", "-F", fmt, disk, output], check=True)
        return 0
    if published(destination) != before:
        raise ValueError("Failed conversion published files")
    for code, reason in enumerate(("in use", "previous export", "regular standalone",
                                   "without a backing file", "not planned", "Guest sectors differ",
                                   "local export directory", "Build the native selector"), start=1):
        if reason in result.stderr:
            return code
    raise RuntimeError(result)


def exercise(target, scenario, fmt="qcow2"):
    with tempfile.TemporaryDirectory() as temporary:
        return attempt(Path(temporary), target, scenario, fmt)


if __name__ == "__main__":
    print("Disk export selector", export_boot.EXPORT["selector"]().name, "on", os.uname().machine)
    for target in ("amd64", "arm64"):
        for profile, scenario in (("core", 0), ("desktop", 11)):
            for fmt in export_boot.formats(target, profile):
                if exercise(target, scenario, fmt) != 0:
                    raise SystemExit("Expected matching disks")
                print(f"{profile} {target} {fmt} and checksum match")
