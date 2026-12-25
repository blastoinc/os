"""Exercise the real package extractor on small ext4 files with synthetic indexes."""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vm"))
import docker_bundle as bundle


def build(arch, case, source, payload):
    other = "arm64" if arch == "amd64" else "amd64"
    lists = source / "lists"
    lists.mkdir()
    now = datetime.now(timezone.utc)
    for slot, suite in enumerate(bundle.SUITES):
        archive = "debian-security" if slot == 2 else "debian"
        prefix = f"deb.debian.org_{archive}_dists_{suite}_"
        rows = []
        for name in sorted(bundle.NAMES):
            if name == "tini" and case == 9:
                continue
            if slot > 0 and (name != "containerd" or case not in (1, 2, 3, 11)
                             or slot == 1 and case != 3):
                continue
            version = "1.0-9"
            if slot == 2:
                version = {2: "1.0-8", 11: "1.0-9"}.get(case, "1.0-10")
            if slot == 1:
                version = "1.1-1"
            cpu = other if case == 10 and name == "runc" else arch
            filename = f"{name}_{version}_{cpu}.deb"
            data = filename.encode()
            if slot == 2 and case == 11:
                data += b"conflict"
            if case == 22:
                filename = "unexpected.deb"
            if name != "tini" or case != 14:
                (payload / filename).write_bytes(data + (b"x" if case == 13 else b""))
            row = (f"Package: {name}\nVersion: {version}\nArchitecture: {cpu}\nFilename: pool/{filename}\n"
                   f"SHA256: {sha256(data).hexdigest()}\n\n")
            rows.append(row)
            if case == 12 and name == "docker.io":
                rows.append(row)
        raw = "".join(rows).encode()
        index = lists / (prefix + f"main_binary-{arch}_Packages")
        if case != 20 or slot != 1:
            index.write_bytes(raw + (b"x" if case == 8 and slot == 2 else b""))
        if case == 21:
            Path(str(index) + ".xz").write_bytes(b"extra")
        date = now + timedelta(hours=1) if case == 5 else now - timedelta(days=1)
        end = now + timedelta(hours=-1 if case == 4 else 1)
        expiry = "" if case == 19 and slot == 2 else f"Valid-Until: {format_datetime(end)}\n"
        codename = "forky" if case == 6 else suite
        origin = "other" if case == 7 else "Debian"
        (lists / (prefix + "InRelease")).write_text(
            f"Origin: {origin}\nCodename: {codename}\nDate: {format_datetime(date)}\n{expiry}"
            f"SHA256:\n {sha256(raw).hexdigest()} {len(raw)} main/binary-{arch}/Packages\n")
    (payload / "other.deb").write_bytes(b"ignore")
    (source / "packages.sha256").write_text("".join(
        f"{sha256(path.read_bytes()).hexdigest()}  ./{path.name}\n" for path in payload.iterdir()))
    subprocess.run(["mkfs.ext4", "-q", "-F", "-d", payload, source / "apps.img", "4M"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=15)


def exercise(arch, case):
    def fixture_release(path, output):
        if case == 18:
            raise subprocess.CalledProcessError(1, "sqv")
        return path.read_text()

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source, payload, target = root / "source", root / "payload", root / "result"
        source.mkdir()
        payload.mkdir()
        build(arch, case, source, payload)
        if case == 15:
            target.mkdir()
            (target / "keep").write_text("old")
        if case == 16:
            (source / "apps.img").rename(source / "other.img")
            (source / "apps.img").symlink_to("other.img")
        if case == 23:
            target.symlink_to("missing")
        with patch.object(bundle, "verify", side_effect=fixture_release):
            try:
                bundle.stage("other" if case == 17 else arch, source, target)
            except (ValueError, subprocess.CalledProcessError):
                if case == 15:
                    assert (target / "keep").read_text() == "old"
                elif case == 23:
                    assert target.is_symlink()
                else:
                    assert not target.exists() and not target.is_symlink()
                return 0

        files = sorted(target.glob("*.deb"))
        assert len(files) == len(bundle.NAMES) and not (target / "other.deb").exists()
        assert all(file.read_bytes() == file.name.encode() for file in files)
        rows = (target / "SHA256SUMS").read_text().splitlines()
        assert sorted(rows) == sorted(f"{sha256(f.read_bytes()).hexdigest()}  {f.name}" for f in files)
        version = next(target.glob("containerd_*.deb")).name.split("_")[1]
        return {"1.0-9": 1, "1.0-10": 2, "1.1-1": 3}[version]
