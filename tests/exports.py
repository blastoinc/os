"""Real conversions on a patterned disposable disk with no host devices."""
import fcntl
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def exports(dirpath):
    scripts, out = dirpath / "scripts", dirpath / "out"
    scripts.mkdir()
    out.mkdir()
    shutil.copy2(ROOT / "scripts/export-vm", scripts)
    shutil.copy2(ROOT / "out/download-amd64", out)
    disk = out / "test.qcow2"
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "64M"], check=True)
    subprocess.run(["qemu-io", "-f", "qcow2", "-c", "write -P 0xaa 0 1M",
                    "-c", "write -P 0x55 63M 1M", disk], check=True)
    original = hashlib.sha256(disk.read_bytes()).digest()

    def attempt(arch, fmt, reason="", src=disk):
        command = [scripts / "export-vm", src, arch, "desktop", fmt]
        result = subprocess.run(command, capture_output=True, text=True, timeout=90)
        if reason:
            assert result.returncode and reason in result.stderr, result
        else:
            assert result.returncode == 0, result
            output = out / "exports" / f"blasto-desktop-{arch}.{fmt}"
            subprocess.run(["sha256sum", "-c", output.name + ".sha256"], check=True, cwd=output.parent)
            subprocess.run(["qemu-img", "compare", "-f", "qcow2", "-F", fmt, disk, output], check=True)

    with (out / "vm.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        attempt("amd64", "vdi", "in use")
    assert not list(out.glob("exports/*.vdi"))
    link = out / "alias.qcow2"
    link.symlink_to(disk)
    attempt("amd64", "vdi", "regular standalone", link)
    child = out / "backed.qcow2"
    subprocess.run(["qemu-img", "create", "-q", "-F", "qcow2", "-b", disk, "-f", "qcow2", child],
                   check=True)
    attempt("amd64", "qcow2", "without a backing file", child)
    attempt("arm64", "vhdx", "not planned")
    for fmt in ["qcow2", "vhdx", "vmdk", "vdi"]:
        attempt("amd64", fmt)
        attempt("amd64", fmt, "previous export")
    attempt("arm64", "qcow2")
    assert hashlib.sha256(disk.read_bytes()).digest() == original
    print("All representations match. Locks, input checks and overwrite refusal passed.")


with tempfile.TemporaryDirectory() as temporary:
    exports(Path(temporary))
