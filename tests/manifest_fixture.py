"""Exercise the real unprivileged inventory export on a disposable ext4 filesystem."""
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


def disk_fixture(work, target, arch, case):
    tree = work / "guest"
    db = tree / "var/lib/dpkg"
    db.mkdir(parents=True)
    other = "arm64" if arch == "amd64" else "amd64"
    tool = f"Package: blasto-hw\nStatus: install ok installed\nVersion: 1\nArchitecture: {arch}\n"
    common = "Package: base-files\nVersion: 1:3.4+deb13u1~test-2\nStatus: hold ok installed\nArchitecture: all\n"
    removed = "Package: old\nStatus: deinstall ok config-files\n"
    tool = {
        4: tool.replace(arch, other),
        5: tool.replace(arch, "all"),
        6: tool.replace("blasto-hw", "other"),
        7: tool.replace("installed", "half-configured"),
        8: tool.replace("installed", "unpacked"),
        9: tool + "\n" + tool,
        10: tool + "Version: 2\n",
        11: tool + "Status: install ok installed\n",
        12: tool.replace("Version: 1\n", ""),
        13: tool.replace("Version: 1", "Version: 1\tbad"),
        14: tool.replace("blasto-hw", "invalid name"),
        15: tool.replace("install ok", "install reinstreq"),
        28: tool + "Architecture: all\n",
        29: tool.replace("install ok", "hold ok"),
        31: tool.replace("install ok", "deinstall ok"),
        32: tool.replace("install ok", "purge ok"),
        33: tool.replace("install ok", "unknown ok"),
        34: tool.replace("install ok", "purge reinstreq"),
        35: tool.replace("install ok", "bogus ok"),
        36: tool.replace("install ok", "install"),
        37: tool.replace("install ok installed", "purge ok half-installed"),
    }.get(case, tool)
    if case == 38:
        removed = removed.replace("deinstall ok config-files", "install ok not-installed")
    if case == 27:
        common = common.replace("all", other)
    if case != 16:
        (db / "status").write_text("\n".join((tool, removed, common)))
    # The source Debian generic disks have a 128 MiB prefix. Recreate that
    # offset, with only a tiny test filesystem and no mounted volumes.
    raw = work / "disk.raw"
    with raw.open("wb") as stream:
        stream.truncate(136 * 1024 * 1024)
    subprocess.run(["mkfs.ext4", "-q", "-F", "-E", "offset=134217728", "-d", tree,
                    raw, "8M"], check=True, capture_output=True)
    subprocess.run(["qemu-img", "convert", "-f", "raw", "-O", "qcow2", raw, target], check=True)
    if case == 17:
        backing = work / "base.qcow2"
        target.rename(backing)
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-b", backing,
                        "-F", "qcow2", target], check=True)


def measure(arch, case):
    with TemporaryDirectory(prefix="manifest test ") as tmp:
        work = Path(tmp)
        for name in ("scripts/manifest", "live/source.py", "vm/inventory.py"):
            (work / name).parent.mkdir()
            shutil.copy2(ROOT / name, work / name)
        profile = {1: "desktop", 2: "docker", 3: "recovery"}.get(case, "core")
        folder = work / "out" / {"core": arch, "recovery": "vm-recovery-" + arch}.get(
            profile, profile + "-" + arch)
        folder.mkdir(parents=True)
        scratch = work / "sparse scratch"
        scratch.mkdir()
        disk = folder / (profile + ".qcow2")
        seed = folder / "seed.img"
        listing = folder / "packages.tsv"
        sums = folder / "SHA256SUMS"
        lock = folder / "vm.lock"
        disk_fixture(work, disk, arch, case)
        seed.write_bytes(b"seed")
        listing.write_bytes(b"previous package list")
        sums.write_bytes(b"previous hashes")
        if case == 18:
            seed.unlink()
        if case in (19, 20, 21, 22):
            link = {19: seed, 20: disk, 21: listing, 22: sums}[case]
            target = work / link.name
            link.rename(target)
            link.symlink_to(target)
        if case == 23:
            lock.symlink_to(seed)
        if case == 24:
            seed.write_bytes(b"")
        if case == 30:
            destination = work / "other"
            folder.rename(destination)
            folder.symlink_to(destination)
        env = dict(os.environ, TMPDIR=str(scratch / "missing" if case == 25 else scratch))
        with lock.open("ab") as gate:
            if case == 26:
                fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = subprocess.run(["scripts/manifest", arch, profile], cwd=work, env=env,
                                    capture_output=True, timeout=60)
        assert not list(scratch.iterdir()) and not list(folder.glob("export.*"))
        if result.returncode:
            assert listing.read_bytes() == b"previous package list"
            assert sums.read_bytes() == b"previous hashes"
            return 0
        assert listing.read_text() == ("base-files\t1:3.4+deb13u1~test-2\tall\n"
                                       f"blasto-hw\t1\t{arch}\n")
        assert sums.read_text() == "".join(
            f"{hashlib.sha256(item.read_bytes()).hexdigest()}  {item.name}\n"
            for item in (disk, seed, listing))
        return 1
