"""Install Core once in WSL and export its unstarted disk for a private Hyper-V trial."""
from contextlib import redirect_stdout
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hyperv_exchange import build_input, digest, ordinary, require, volume_size

SIZE = 4 * 1024**3
DISK = "blasto-core-amd64.vhdx"


def export(root, expected):
    volume_size(expected[0], "core")
    require(re.fullmatch(r"[a-f0-9]{64}", expected[1]), "Missing input digest")
    out = root / "out"
    destination = out / "exports"
    require(out.resolve() == out and not os.path.lexists(destination), "Need a new export")
    iso = build_input(root)
    require((iso.stat().st_size, digest(iso)) == expected, "Expected the tested ISO")
    vm = runpy.run_path(str(root / "tests/install-vm.py"))
    path = destination / DISK
    with tempfile.TemporaryDirectory(dir=out) as text:
        work = Path(text)
        source = work / "test.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", source, str(SIZE)],
                       stdin=subprocess.DEVNULL, timeout=60, check=True)
        # The standard non-owner trial has no password, network or first login.
        vm["run"]("amd64", "core", work, "install", 3000, network="offline", fresh=True)
        require(ordinary(source) and ordinary(work / "checkpoint"), "Incomplete Core installation")
        before = digest(source)
        subprocess.run([root / "scripts/export-vm", source, "amd64", "core", "vhdx"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=900, check=True)
        require(digest(source) == before, "Installation changed during export")
        require(ordinary(path) and path.resolve() == path, "Missing VHDX")
        note = path.with_suffix(".vhdx.sha256")
        checksum = digest(path)
        require(ordinary(note) and note.stat().st_size < 128 and
                note.read_bytes() == (checksum + "  " + DISK + "\n").encode("ascii"), "Wrong export hash")
        require((iso.stat().st_size, digest(iso)) == expected, "Media changed")
        return path.stat().st_size, checksum


def main():
    root = Path(__file__).resolve().parents[1]
    require(len(sys.argv) == 3 and sys.platform == "linux" and os.getuid() == os.geteuid() != 0 and
            os.uname().machine == "x86_64" and Path.cwd() == root == Path.home() / "source",
            "Use the unprivileged WSL build account")
    os.umask(0o077)
    # Keep console data, paths and VM details out of the host protocol.
    with open(os.devnull, "w") as sink, redirect_stdout(sink):
        count, digest_ = export(root, (int(sys.argv[1]), sys.argv[2]))
    print(count, digest_)


if __name__ == "__main__":
    main()
