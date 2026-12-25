"""Measure approved host inputs, exact HTTPS transfers and rejection paths."""
from contextlib import contextmanager
from dataclasses import replace
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from feed_packages import CLIENTS, FIXTURES, PUBLISHER, fixture, stack
from setup_fixture import ROOT, package

sys.path.insert(0, str(ROOT / "vm"))
import product_catalog as publisher
import product_feed as feed

URL = "https://downloads.example.invalid/approved/2026.12"
BAD_URLS = ("http://downloads.example.invalid", "https://user@example.invalid",
            "https://downloads.example.invalid?private=1", "https://example.invalid/#here",
            "https://example.invalid/../directory", "https://example.invalid/path%2Fname",
            "https://example.invalid:65536", "https://example.invalid/", "https://example..invalid",
            "https://example.invalid\nother", 42)


@contextmanager
def libraries(root, arch, scenario=None):
    cache = root / ("app-runtime-" + arch)
    cache.mkdir()
    records = []
    for name in sorted(feed.LIBRARIES):
        item = package(root, cache, name, arch)
        records.append((item.digest, item.file.name, "unused"))
    if scenario == 9:
        item.file.write_bytes(b"wrong")
    elif scenario == 10:
        item.file.unlink()
    elif scenario == 11:
        records.pop()
    with patch.object(publisher, "CACHE", root), patch.object(publisher, "approved", return_value=records):
        yield


def published(root, arch, case):
    source, target = root / "incoming", root / "delivery"
    fixture(source, arch)
    key = PUBLISHER
    if case == 1:
        key = FIXTURES / "publisher.asc"
    if case == 2:
        key = source / "certificate"
        shutil.copyfile(PUBLISHER, key)
    if case == 3:
        (source / f"stack-installer_{arch}.deb").unlink()
    if case == 4:
        (source / f"stack-installer_{arch}.deb").write_bytes(b"wrong")
    if case == 5:
        (source / f"node-desktop_{arch}.deb").write_bytes(b"wrong")
    if case == 6:
        target.mkdir()
    if case == 7:
        from stack_fixture import fixture as clients
        source = root / "old"
        clients(source, arch)
        key = FIXTURES / "publisher.asc"
    if case == 8:
        arch = "arm64" if arch == "amd64" else "amd64"
    with libraries(root, arch, case):
        try:
            catalog = publisher.publish(arch, URL, key, source, target)
        except (ValueError, OSError, subprocess.SubprocessError):
            assert not target.exists() or (case == 6 and not list(target.iterdir()))
            raise
    assert set(catalog.entries) == {"core", *CLIENTS, *feed.LIBRARIES}
    assert {p.name for p in (target / "downloads").iterdir()} == {
        item.digest + ".deb" for item in catalog.entries.values()}
    assert catalog == feed.Catalog.load(target / "products.json", arch)
    return catalog


@lru_cache(maxsize=2)
def inputs(arch):
    # Make the same authenticated input once per CPU. Each measurement below
    # gets a fresh working copy and calls the production reader or downloader.
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        published(root, arch, 0)
        return {file.relative_to(root): file.read_bytes() for file in
                (root / "delivery").rglob("*") if file.is_file()}


def invalid(catalog, case, root):
    file = root / "delivery/products.json"
    rows = json.loads(file.read_text())
    row = rows["entries"]["core"]
    other = "arm64" if catalog.arch == "amd64" else "amd64"
    if case == 23:
        del rows["entries"]["core"]
    elif case == 24:
        rows["entries"]["new"] = dict(row)
    elif case == 25:
        rows["schema"] = True
    elif case == 26:
        rows["arch"] = other
    elif case == 27:
        del rows["entries"]["libnotify4"]
    elif case == 28:
        rows["entries"]["libnotify4"]["libraries"] = ["libnss3"]
    elif case == 29:
        file.write_text(file.read_text().replace('{"arch":', '{"schema":1,"arch":', 1))
        return
    elif case == 30:
        file.write_bytes(b"x" * 16385)
        return
    elif case == 31:
        file.symlink_to(file.rename(root / "original"))
        return
    else:
        field, value = {32: ("size", True), 33: ("size", 0), 34: ("size", feed.MAX_ARCHIVE + 1),
                        35: ("kib", -1), 36: ("arch", other), 37: ("digest", "../changed"),
                        38: ("version", "bad version"), 39: ("libraries", ["apt"]),
                        40: ("libraries", ["libnss3", "libnss3"]), 41: ("url", "untrusted")}[case]
        row[field] = value
    file.write_text(json.dumps(rows))


def fetched(root, catalog, case):
    folder = root / "temp"
    folder.mkdir()
    names = {42: ["core", "libnotify4", "libnss3"], 43: ["vibe", "pulse"],
             44: ["unknown"], 45: ["vibe", "vibe"], 46: []}.get(case, ["vibe"])
    seen = []

    def transfer(command, *, env, stdin, capture_output, timeout):
        assert command[:2] == ["/usr/bin/curl", "-q"] and "--location" not in command
        assert command[command.index("--proto") + 1] == "=https"
        assert command[command.index("--noproxy") + 1] == "*"
        assert set(env) == {"PATH", "LC_ALL"} and stdin == subprocess.DEVNULL
        assert capture_output and 0 < timeout < 1000
        name = names[len(seen)]
        pin = catalog.entries[name]
        assert command[command.index("--max-filesize") + 1] == str(pin.size)
        file = folder / (pin.digest + ".deb")
        assert command[-1] == URL + "/" + file.name
        assert command[command.index("--output") + 1] == str(file)
        seen.append(name)
        if case == 48:
            raise subprocess.TimeoutExpired(command, timeout)
        data = (root / "delivery/downloads" / file.name).read_bytes()
        if case == 49:
            data = data[:-1]
        if case == 50:
            data = bytes([data[0] ^ 1]) + data[1:]
        file.write_bytes(data)
        return SimpleNamespace(returncode=60 if case == 51 else 0,
                               stdout={52: b"301", 53: b"404", 54: b"206"}.get(case, b"200"))

    available = SimpleNamespace(f_bavail=1 if case == 47 else 10**7, f_frsize=4096)
    if case == 55:
        catalog.entries["vibe"] = replace(catalog.entries["vibe"], version="2")
    if case == 56:
        catalog.entries["vibe"] = catalog.entries["bots"]
    if case == 57:
        (folder / (catalog.entries["vibe"].digest + ".deb")).write_bytes(b"preserve")
    if case == 58:
        catalog.entries["vibe"] = replace(catalog.entries["vibe"], kib=999)
    if case == 59:
        catalog.entries["vibe"] = replace(catalog.entries["vibe"], libraries=("libnss3",))
    messages = []
    real = subprocess.run

    def run(argv, **kwargs):
        if argv[0] == "/usr/bin/curl":
            return transfer(argv, **kwargs)
        assert case not in (48, 49, 50, 51, 52, 53, 54), "Parsed before authentication"
        return real(argv, **kwargs)

    with patch.object(os, "statvfs", return_value=available), patch.object(subprocess, "run", run):
        try:
            records = feed.download(catalog, names, folder, messages.append)
        finally:
            if case in (44, 45, 46, 47, 57):
                assert seen == []
    assert seen == names and len(messages) == len(names)
    assert set(records) == {feed.package_id(name) for name in names}
    return 2 if case == 42 else 3


def exercise(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        try:
            if 12 <= case < 23:
                feed.base_url(BAD_URLS[case - 12])
                return 1
            if case < 12:
                published(root, arch, case)
                return 1
            for path, data in inputs(arch).items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(data)
            catalog = feed.Catalog.load(root / "delivery/products.json", arch)
            if case < 42:
                invalid(catalog, case, root)
                feed.Catalog.load(root / "delivery/products.json", arch)
                return 1
            if case < 60:
                return fetched(root, catalog, case)
            if case >= 65:
                from feed_packages import installer
                file = installer(root, arch)
                source = root / "source"
                subprocess.run(["dpkg-deb", "--raw-extract", file, source], check=True)
                command = source / "usr/bin/blasto-stack"
                if case in (65, 66):
                    command.unlink()
                    if case == 66:
                        command.symlink_to("other")
                else:
                    command.chmod(0o644 if case == 67 else 0o777)
                subprocess.run(["dpkg-deb", "--root-owner-group", "--build", source, file],
                               check=True, stdout=subprocess.DEVNULL)
                feed.inspect(file, "core", arch, stack.checksum(file))
                return 1
            chosen = {60: ["core"], 61: ["core", "node", "bots"], 62: ["vibe"],
                      63: ["core", "new"], 64: []}[case]
            subset = catalog.subset(chosen)
            assert set(subset.entries) == set(chosen) | feed.LIBRARIES
            return 4
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0
