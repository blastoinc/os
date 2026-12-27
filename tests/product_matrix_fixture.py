"""Build harmless apt inputs and a disposable ext4 file. No product or guest code runs."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
import fcntl
from itertools import combinations
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from feed_fixture import URL, feed, inputs, libraries, publisher
from feed_packages import CLIENTS, PUBLISHER, fixture, unsigned
from setup_fixture import package
import product_matrix as checker


def status(arch, *names):
    return "".join(f"Package: {name}\nVersion: 1\nArchitecture: {arch}\nStatus: install ok installed\n"
                   "Description: Test entry\nMaintainer: Local <test@example.invalid>\n\n"
                   for name in names).encode()


def files(root, arch):
    for name, body in inputs(arch).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    catalog = feed.Catalog.load(root / "delivery/products.json", arch)
    return catalog, root / "delivery/downloads"


def plans(root, arch, case):
    data = status(arch, "blasto-hw", "lxqt-session")
    catalog, downloads = files(root, arch)
    other = "arm64" if arch == "amd64" else "amd64"
    if case in (1, 2, 3, 4, 5, 6, 7):
        group = {1: (), 2: ("vibe",), 3: ("node", "pulse"), 4: ("bots", "vibe", "node")}.get(case, ("vibe",))
        catalog = catalog.subset(["core", *group])
        for item in downloads.iterdir():
            if item.name not in {pin.digest + ".deb" for pin in catalog.entries.values()}:
                item.unlink()
    if case in (5, 6, 7, 8):
        dep = {5: "stack-installer (= 1)", 6: "blasto-missing", 7: "stack-installer (>= 2)",
               8: "stack-installer\nConflicts: bots-desktop"}[case]
        new = package(root, root, "vibe-desktop", arch, dep)
        (downloads / (catalog.entries["vibe"].digest + ".deb")).unlink()
        path = downloads / (new.digest + ".deb")
        new.file.rename(path)
        catalog.entries["vibe"] = feed.inspect(path, "vibe", arch, new.digest)
    first = downloads / (catalog.entries["core"].digest + ".deb")
    if case == 9:
        first.unlink()
    elif case == 10:
        first.write_bytes(b"short")
    elif case == 11:
        first.write_bytes(b"\0" * first.stat().st_size)
    elif case == 12:
        first.rename(root / "outside")
        first.symlink_to(root / "outside")
    elif case == 13:
        (downloads / "extra").touch()
    elif case == 14:
        catalog.entries.pop("core")
    elif case == 15:
        catalog.entries.pop("libnotify4")
    elif case == 16:
        catalog.entries["core"] = replace(catalog.entries["core"], arch=other)
    elif case == 17:
        data = status(other, "blasto-hw")
    elif case == 18:
        data += status(arch, "stack-installer")
    elif case == 19:
        data += status(arch, "libnotify4")
    elif case == 20:
        catalog.entries["core"] = replace(catalog.entries["core"], version="99")
    elif case == 21:
        catalog = replace(catalog, development=True)
    seen = []
    real = checker.products.simulate

    def run(packages, target, base):
        assert target == arch
        current = (base / "var/lib/dpkg/status").read_bytes()
        if not seen:
            assert set(packages) == {"stack-installer", "libnotify4", "libnss3"}
            assert current == data
        else:
            assert current.count(b"Status: install ok installed") == 5
            assert b"Package: stack-installer\n" in current
            assert set(packages) <= {name + "-desktop" for name in CLIENTS}
        seen.append(tuple(sorted(packages)))
        return real(packages, target, base)

    with patch.object(checker.products, "simulate", run):
        try:
            count = checker.matrix(catalog, downloads, data, root)
        except ValueError as exc:
            if case in (6, 7, 8):
                assert "Offline APT simulation failed for" in str(exc) and "vibe" in str(exc)
                if case == 8:
                    assert seen[-1] == ("bots-desktop", "vibe-desktop")
            raise
    clients = sorted(n + "-desktop" for n in CLIENTS if n in catalog.entries)
    groups = [group for size in range(1, len(clients) + 1) for group in combinations(clients, size)]
    assert seen[1:] == groups and len(groups) == count
    return count + 1


def desktop(root, arch, case):
    out = root / "out" / ("desktop-" + arch)
    out.mkdir(parents=True)
    if case == 22:
        return checker.desktop(out, arch, root)
    names = ["blasto-hw", "linux-image-6.12.0-" + arch]
    if case != 23:
        names.append("lxqt-session")
    tree = root / "guest/var/lib/dpkg"
    tree.mkdir(parents=True)
    contents = status(arch, *names)
    (tree / "status").write_bytes(contents)
    ext = root / "base.img"
    raw = root / "disk.raw"
    subprocess.run(["mke2fs", "-q", "-F", "-t", "ext4", "-d", root / "guest", ext, "12M"],
                   stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=30)
    with raw.open("xb") as disk, ext.open("rb") as source:
        disk.seek(128 * 1024**2)
        shutil.copyfileobj(source, disk)
    disk = out / "desktop.qcow2"
    subprocess.run(["qemu-img", "convert", "-f", "raw", "-O", "qcow2", raw, disk],
                   stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=45)
    listing = out / "packages.tsv"
    listing.write_text("".join(f"{n}\t{1 if case != 24 else 2}\t{arch}\n" for n in names))
    seed = out / "seed.img"
    seed.write_bytes(b"fixture")
    (out / "SHA256SUMS").write_text("".join(f"{checker.checksum(p)}  {p.name}\n" for p in (disk, listing, seed)))
    if case == 25:
        seed.write_bytes(b"changed")
    if case == 26:
        with (out / "vm.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return checker.desktop(out, arch, root)
    if case == 27:
        assert checker.desktop(out, arch, root) == contents
        return 1
    source, dest = root / "incoming", root / "delivery"
    pins = None
    publisher_key = PUBLISHER
    if case == 28:
        pins = root / "approved"
        pins.write_text(unsigned(source, arch))
        publisher_key = None
    else:
        fixture(source, arch)
    if case == 29:
        seed.write_bytes(b"unverified")
    with libraries(root, arch), patch.object(checker, "ROOT", root), redirect_stdout(StringIO()) as output:
        try:
            result = publisher.publish(arch, URL, publisher_key, source, dest, development=pins,
                                       preflight=checker.preflight)
        except Exception:
            assert not dest.exists()
            raise
    assert result.development == (case == 28)
    assert feed.Catalog.load(dest / "products.json", arch) == result
    assert "31 client combinations" in output.getvalue() and "Simulation only" in output.getvalue()
    return 32


def measure(arch, case):
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        try:
            if case <= 21:
                return plans(root, arch, case)
            return desktop(root, arch, case)
        except BlockingIOError:
            assert case == 26
            return 0
        except ValueError as exc:
            reason = {
                6: "Offline APT simulation failed for vibe.",
                7: "Offline APT simulation failed for vibe.",
                8: "Offline APT simulation failed for bots, vibe.",
                9: "Incomplete or unexpected download files.",
                10: "Changed staged package.", 11: "Changed staged package.",
                12: "Missing regular file", 13: "Incomplete or unexpected download files.",
                14: "A verified Stack Installer", 15: "Unexpected or missing product library.",
                16: "Wrong CPU in product catalog.", 17: "Wrong package architecture",
                18: "Use a clean Desktop build", 19: "Use a clean Desktop build",
                20: "The simulated package set differs", 22: "Missing local inventory",
                23: "Missing Desktop session.", 24: "Disk package records differ from the verified inventory",
                25: "Changed file seed.img.", 29: "Changed file seed.img.",
            }
            assert case in reason and str(exc).startswith(reason[case]), (case, str(exc))
            return 0
