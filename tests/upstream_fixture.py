"""Measure the real pin, signed-metadata content and seed readers without networking."""
from datetime import datetime, timezone
import hashlib
import lzma
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vm"))
import pins
import refresh


def inputs(arch, scenario):
    with tempfile.TemporaryDirectory() as work:
        try:
            exercise(Path(work), arch, scenario)
        except ValueError:
            return 1
        return 0


def exercise(work, arch, scenario):
    release = "20260101-1" if scenario != 1 else "20260102-2"
    cloud = [f"{'a' * 128}  debian-13-generic-{a}-{release}.qcow2" for a in pins.ARCHES]
    if scenario == 2:
        cloud[1] = cloud[1].replace(release, "20260103-3")
    elif scenario == 3:
        cloud.append(cloud[0])
    if pins.images("\n".join(cloud))[arch][1] != f"debian-13-generic-{arch}-{release}.qcow2":
        raise AssertionError("Wrong image")
    version = "2.0+deb13u1" if scenario == 1 else "1"
    target = "arm64" if arch == "amd64" else "amd64"
    payload = b"package"
    digest = hashlib.sha256(payload).hexdigest()
    raw = ""
    lines = [f"{digest}  InRelease"]
    for cpu in pins.ARCHES:
        lines.append(f"{digest}  {cpu}/Packages.xz")
        for name, pool in pins.POOLS.items():
            file = f"{name}_{version}_{cpu}.deb"
            lines.append(f"{digest}  {cpu}/{file}")
            if cpu == arch:
                observed = target if scenario == 12 else cpu
                raw += (f"Package: {name}\nArchitecture: {observed}\n"
                        f"Filename: pool/main/{pool}/{file}\nSHA256: {digest}\n\n")
    index = work / "index"
    index.write_bytes(lzma.compress(raw.encode(), preset=0))
    size = index.stat().st_size
    sha = refresh.digest(index)
    metadata = ["Origin: Debian", "Version: 13.1", "Codename: trixie",
                "Date: Thu, 01 Jan 2026 00:00:00 UTC", "SHA256:"]
    metadata.extend(f" {sha} {size} main/binary-{a}/Packages.xz" for a in pins.ARCHES)
    if scenario == 4:
        lines.pop()
    elif scenario == 5:
        lines.append(lines[-1].replace(f"_{version}_", "_3_"))
    elif scenario == 6:
        lines[2] = lines[2].replace("hello_", "hello_../")
    elif scenario == 8:
        metadata[2] = "Codename: sid"
    elif scenario == 9:
        metadata.insert(4, "Valid-Until: Fri, 02 Jan 2026 00:00:00 UTC")
    elif scenario == 10:
        metadata[3] = "Date: Mon, 05 Jan 2026 00:00:00 UTC"
    elif scenario == 11:
        index.write_bytes(b"changed")
    elif scenario == 13:
        metadata.pop()
    _, signed = refresh.release("\n".join(metadata), datetime(2026, 1, 3, tzinfo=timezone.utc))
    selected = refresh.records(index, arch, signed[f"main/binary-{arch}/Packages.xz"])
    if selected["hello"] != f"{digest}  {arch}/hello_{version}_{arch}.deb":
        raise AssertionError("Wrong version")
    files = pins.packages("\n".join(lines))
    cache = work / "cache"
    for _, filename, _ in files:
        (cache / filename).parent.mkdir(parents=True, exist_ok=True)
        (cache / filename).write_bytes(payload)
    (cache / arch / f"hello_0_{arch}.deb").write_bytes(b"unreviewed")
    if scenario == 7:
        (cache / arch / f"hello_{version}_{arch}.deb").write_bytes(b"new")
    repo = work / "repo"
    pins.seed(files, cache, arch, repo)
    actual = sorted(x.name for x in repo.rglob("*.deb"))
    if actual != sorted(f"{p}_{version}_{arch}.deb" for p in pins.POOLS):
        raise AssertionError("Unexpected seed contents")
