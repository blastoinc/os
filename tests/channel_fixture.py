"""Check local APT package selection and metadata. Actual signatures use tests/check-channel.py."""
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import channel


def fixture(folder, arch, path, scenario):
    version = subprocess.check_output(["dpkg-deb", "-f", ROOT / f"out/blasto-hw-{arch}.deb", "Version"],
                                      text=True, timeout=30).strip()
    if scenario == 3:
        version += ".2"
    fields = {
        "Package": "unrelated-app" if scenario == 4 else "blasto-hw",
        "Version": "1:1.2" if scenario == 8 else version,
        "Architecture": arch,
        "Maintainer": "APT test <qa@example.invalid>",
        "Depends": "coreutils",
        "Description": "Test only",
    }
    if scenario != 18:
        fields["Installed-Size"] = {19: "0", 20: "200 MB", 21: "4294967296"}.get(scenario, "1")
    if scenario == 5:
        fields["X-Extra"] = "test"
    folder.mkdir()
    (folder / "DEBIAN").mkdir()
    (folder / "DEBIAN").chmod(0o755)
    (folder / "DEBIAN/control").write_text("".join(f"{key}: {value}\n" for key, value in fields.items()))
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", folder, path],
                   check=True, timeout=30, stdout=subprocess.DEVNULL)


def measure(arch, scenario):
    start = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    now = start
    other = next(cpu for cpu in channel.ARCHES if cpu != arch)
    with TemporaryDirectory() as name:
        root = Path(name)
        for cpu in channel.ARCHES:
            shutil.copyfile(ROOT / f"out/blasto-hw-{cpu}.deb", root / f"blasto-hw-{cpu}.deb")
        path = root / f"blasto-hw-{arch}.deb"
        if scenario == 1:
            path.unlink()
        if scenario == 2:
            shutil.copyfile(root / f"blasto-hw-{other}.deb", path)
        if scenario in (3, 4, 5, 8, 18, 19, 20, 21):
            path.unlink()
            fixture(root / "new", arch, path, scenario)
        if scenario == 6:
            path.write_bytes(b"")
        if scenario == 7:
            path.unlink()
            path.symlink_to(ROOT / f"out/blasto-hw-{arch}.deb")
        if scenario in (22, 23):
            data = path.read_bytes()
            # Keep the valid control archive. Remove all or part of the final data member.
            member = data.index(b"data.tar.")
            path.write_bytes(data[:member if scenario == 22 else (len(data) + member) // 2])
            assert subprocess.check_output(["dpkg-deb", "--field", path, "Package"], timeout=30) == b"blasto-hw\n"
        if scenario == 17:
            fixture(root / "extra", arch, root / "other.deb", 4)
        try:
            files = channel.archive(root)
            text = channel.metadata(files, start)
            prefix = f"dists/trixie/main/binary-{arch}"
            if scenario == 9:
                path.write_bytes(path.read_bytes() + b"\n")
                files = channel.archive(root)
            if scenario == 10:
                files[prefix + "/Packages"] += b"changed"
            if scenario == 11:
                now = start + timedelta(days=7)
            if scenario == 12:
                now = start - timedelta(seconds=1)
            if scenario == 13:
                now = start + timedelta(days=7, seconds=-1)
            if scenario == 14:
                text = text.replace(b"08 Dec 2026", b"15 Dec 2026")
            if scenario == 15:
                text = text.replace(b"trixie", b"unstable")
            if scenario == 16:
                text += next(line for line in text.splitlines() if line.startswith(b"Date:")) + b"\n"
            channel.compare_release(text, files, now)
        except (FileNotFoundError, ValueError):
            return 0
        index = files[prefix + "/Packages"]
        assert gzip.decompress(files[prefix + "/Packages.gz"]) == index
        assert index.count(b"Package: ") == 1 and index.startswith(b"Package: blasto-hw\n")
        assert f"Architecture: {arch}\n".encode() in index
        assert len([n for n in files if n.startswith("pool/")]) == 2
        assert hashlib.sha256(path.read_bytes()).hexdigest().encode() in index
        for suffix in ("Packages", "Packages.gz"):
            data = files[prefix + "/" + suffix]
            digest = hashlib.sha256(data).hexdigest()
            assert digest.encode() in text and files[prefix + "/by-hash/SHA256/" + digest] == data
        return 1
