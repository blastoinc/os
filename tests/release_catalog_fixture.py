"""Check the publisher comparison with local package data and no network."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import product_release_fixture as samples

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "release"))
import product_catalog_check as check

reader = check.release
feed = reader.product_feed
CLIENTS = ("vibe", "bots", "pulse", "command-center", "node")
SITE = "https://delivery.example.invalid/demo"
TRUST = b"independent public keyring"


def signed(root, cpu, case):
    """Use the actual signed-list reader, signature checks and Debian package inspection."""
    packages, files, keys, calls = {}, {}, [], []
    for product in ("core", "node"):
        d = root / product
        d.mkdir()
        key = d / "public.pgp"
        data = samples.release_files(d, product, cpu, 19 if case == 43 and product == "node" else 0, key)
        package = data[f"Sample-1.0.0-{cpu}.deb"]
        digest = sha256(package).hexdigest()
        if case == 42 and product == "node":
            digest = "0" * 64
        packages[product] = feed.Pin(cpu, "1.0.0", 1, len(package), digest, ())
        if case == 45 and product == "core":
            data["SHA256SUMS"] += b"changed"
        folder = "stack-installer" if product == "core" else "node-desktop"
        for name, body in data.items():
            files[samples.SITE + folder + "/releases/download/v1.0.0/" + name] = body
        keys.append(key.read_bytes())
    trusted = root / "trusted.pgp"
    trusted.write_bytes(keys[0] if case == 44 else b"".join(keys))
    path = root / "products.json"
    feed.Catalog(cpu, SITE, packages).save(path)

    def fetch(url, dest, limit):
        assert url in files and url not in calls and 0 < len(files[url]) <= limit
        calls.append(url)
        dest.write_bytes(files[url])

    with patch.object(reader, "fetch", fetch):
        try:
            results = check.check(cpu, path, trusted)
        finally:
            total = {44: 6, 45: 2}.get(case, 8)
            assert len(calls) == total
            assert all("/stack-installer/" in url for url in calls[:4])
            assert all("/node-desktop/" in url for url in calls[4:])
    assert list(results) == ["core", "node"] and results == packages
    return len(results)


def sample(root, cpu, case):
    other = "arm64" if cpu == "amd64" else "amd64"
    names = ("core", "node")
    if case in (0, 51):
        names = ("core",)
    if 1 <= case <= 5:
        names = ("core", CLIENTS[case - 1])
    if case in (6, 46, 53):
        names = ("core", *CLIENTS[:4 if case == 46 else 5])
    if case in (7, 37):
        names = ("core", "vibe", "bots")
    entries = {name: feed.Pin(cpu, f"1.{i}.0", 300 + i, 400 + i, sha256(name.encode()).hexdigest(), ())
               for i, name in enumerate(names)}
    if case == 7:
        entries["vibe"] = replace(entries["vibe"], libraries=("libnotify4",))
        entries["libnotify4"] = feed.Pin(cpu, "1:2.0-1", 12, 345, "a" * 64, ())
    path, key = root / "products.json", root / "authorized.pgp"
    key.write_bytes(TRUST)
    feed.Catalog(cpu, SITE, entries, development=case == 10).save(path)
    data = json.loads(path.read_bytes())
    items = data["entries"]
    if case == 8:
        del items["core"]
    elif case == 11:
        data["arch"] = other
    elif case == 12:
        items["node"]["arch"] = other
    elif case == 13:
        items["ghost"] = items["node"]
    elif case == 14:
        items["libnss3"] = items["node"]
    elif case == 15:
        items["node"]["libraries"] = ["libnotify4"]
    elif case == 16:
        data["url"] = "file:///tmp"
    elif case == 21:
        data["schema"] = 99
    elif case == 22:
        items["core"]["version"] = "1.2"
    elif case in (23, 47, 48, 49, 50):
        version = {23: "1.0.0+other", 47: "999999999.999999999.999999999", 48: "0.0.0",
                   49: "01.0.0", 50: "1000000000.0.0"}[case]
        items["node"]["version"] = version
        entries["node"] = replace(entries["node"], version=version)
    elif case == 54:
        items.clear()
    elif case == 55:
        items["node"]["digest"] = "z" * 64
    elif case == 56:
        items["node"]["size"] = 0
    raw = json.dumps(data).encode("ascii")
    if case == 17:
        raw = b'{"schema":1,' + raw[1:]
    if case in (19, 52):
        raw = raw.ljust(16385 if case == 19 else 16384)
    if case == 20:
        raw += b"\xff"
    if case == 57:
        raw += b"{}"
    path.write_bytes(raw)
    if case in (18, 26):
        link = path if case == 18 else key
        link.rename(root / "other")
        link.symlink_to("other")
    if case == 25:
        key = root / "missing"
    calls, temporary = [], []

    def read(arch, product, version, trusted):
        assert arch == cpu and version == entries[product].version
        assert trusted != key and trusted.read_bytes() == TRUST
        calls.append(product)
        temporary.append(trusted)
        if case == 38:
            key.write_bytes(b"changed")
        if case == 39:
            path.write_bytes(b"{}")
        pin = entries[product]
        if product == "core":
            if case == 27:
                return replace(pin, digest="0" * 64)
            if case == 34:
                raise ValueError("Untrusted")
        else:
            if case == 35:
                raise OSError("Unavailable")
            if case == 36:
                raise subprocess.TimeoutExpired(["curl"], 600)
            if case == 37 and product == "vibe":
                raise ValueError("No release")
            if case == 53:
                raise subprocess.CalledProcessError(1, ["sqv"])
            fields = {28: dict(digest="f" * 64), 29: dict(size=999), 30: dict(kib=999),
                      31: dict(libraries=("libnotify4",)), 32: dict(version="2.0.0"), 33: dict(arch=other)}
            pin = replace(pin, **fields.get(case, {}))
        return pin

    output = io.StringIO()
    with patch.object(reader, "check", read), patch.object(check.os, "geteuid", return_value=0 if case == 24 else 1000):
        try:
            with redirect_stdout(output):
                results = check.check(cpu, path, key, require_all=case in (6, 9, 46, 51))
                check.report(results)
        finally:
            assert all(not entry.exists() for entry in temporary)
            if 8 <= case <= 26 or case in (46, 49, 50, 51, 54, 55, 56, 57):
                assert calls == []
            elif case in (27, 34):
                assert calls == ["core"]
            elif case == 53:
                assert calls == ["core", "bots"]
            else:
                assert calls == ["core", *sorted(names[1:])]
    assert list(results) == calls and results == {name: entries[name] for name in calls}
    if case == 40:
        lines = output.getvalue().splitlines()
        assert len(lines) == 4 and lines[0].startswith("stack-installer ") and lines[1].startswith("node-desktop ")
        for name, line in zip(calls, lines):
            assert entries[name].digest in line and cpu in line and entries[name].version in line
        assert "2 of 6" in lines[2] and "No check of the delivery server" in lines[3]
    return len(results)


def command(root, cpu, case):
    script = Path(__file__).resolve().parents[1] / "scripts/check-product-catalog"
    path, key = root / "products.json", root / "trusted.pgp"
    key.write_bytes(TRUST)
    choices = ("core", *CLIENTS) if case in (58, 61) else ("core", "vibe")
    pins = {n: feed.Pin(cpu, "3.1.5", 71, 100, sha256(n.encode()).hexdigest(), ()) for n in choices}
    feed.Catalog(cpu, SITE, pins, development=case == 62).save(path)
    args = [str(script), cpu, str(path), "--keyring", str(key)]
    if case in (58, 59):
        args.append("--require-all")
    if case == 63:
        args.append("--require")
    called = []

    def read(arch, product, version, trusted):
        assert arch == cpu and version == "3.1.5" and trusted.read_bytes() == TRUST
        called.append(product)
        if case == 61 and product == "vibe":
            raise ValueError("private diagnostic")
        return pins[product]

    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "argv", args), patch.object(reader, "check", read), patch.object(check.os, "umask"):
        with patch.object(sys, "path", sys.path.copy()), redirect_stdout(out), redirect_stderr(err):
            try:
                runpy.run_path(str(script), run_name="__main__")
            except SystemExit as error:
                assert error.code and not out.getvalue() and "private diagnostic" not in str(error)
                if case == 61:
                    assert called == ["core", *sorted(CLIENTS)]
                else:
                    assert not called
                return 0
    assert not err.getvalue() and called == ["core", *sorted(choices[1:])]
    lines = out.getvalue().splitlines()
    assert len(lines) == len(called) + 2 and f"Matched {len(called)} of 6" in lines[-2]
    return len(called)


def measure(cpu, scenario):
    with TemporaryDirectory() as folder:
        try:
            if 58 <= scenario <= 63:
                return command(Path(folder), cpu, scenario)
            if 41 <= scenario <= 45:
                return signed(Path(folder), cpu, scenario)
            return sample(Path(folder), cpu, scenario)
        except (OSError, ValueError):
            return 0
