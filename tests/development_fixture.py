"""Exercise the unsigned path with test files only. Do not install any packages."""
from contextlib import chdir, redirect_stderr, redirect_stdout
from dataclasses import replace
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from delivery_fixture import Refused, live, native, populate
from feed_fixture import ROOT, FIXTURES, PUBLISHER, URL, feed, libraries, publisher, stack
from feed_packages import fixture, installer, unsigned


def inputs(root, arch, case):
    source = root / "packages"
    pins = root / "approved.sha256"
    target = root / "delivery"
    lines = unsigned(source, arch).splitlines()
    core = source / f"stack-installer_{arch}.deb"
    key = PUBLISHER if case == 2 else None
    if case == 3:
        pins = source / pins.name
    if case == 6:
        core.rename(root / "outside")
        core.symlink_to(root / "outside")
    if case == 7:
        lines = []
    if case == 8:
        lines = ["a" * 4097]
    if case == 9:
        lines[1] = lines[0]
    if case == 10:
        lines[0] = lines[0][:64].upper() + lines[0][64:]
    if case == 11:
        lines[0] = lines[0].replace("  ", " ")
    if case == 12:
        lines[0] = lines[0].replace("stack-installer", "other")
    if case == 13:
        lines[0] = lines[0].replace(arch, "arm64" if arch == "amd64" else "amd64")
    if case == 14:
        lines[0] = lines[0].replace("  ", "  ../packages/")
    if case == 15:
        lines.pop(0)
        core.unlink()
    if case == 16:
        core.unlink()
    if case == 17:
        lines.pop()
    if case == 18:
        (source / "InRelease").touch()
    if case == 19:
        lines[0] = "0" * 64 + lines[0][64:]
    if case == 20:
        core.write_bytes(b"changed")
    if case == 22:
        for other in list(source.iterdir()):
            if other != core:
                other.unlink()
        lines = lines[:1]
    pins.write_text("\n".join(lines) + "\n")
    if case == 4:
        pins = Path(pins.name)
    if case == 5:
        pins.rename(root / "other")
        pins.symlink_to(root / "other")
    if case == 1:
        pins = None
    url = URL.replace("https:", "http:") if case == 21 else URL
    with libraries(root, arch), patch.object(feed, "control", wraps=feed.control) as control:
        try:
            catalog = publisher.publish(arch, url, key, source, target, development=pins)
        finally:
            if case in (19, 20):
                assert not control.called and not target.exists()
    assert feed.Catalog.load(target / "products.json", arch) == catalog and catalog.development
    assert len(catalog.entries) == (3 if case == 22 else 8)
    assert {p.name for p in (target / "downloads").iterdir()} == {
        pin.digest + ".deb" for pin in catalog.entries.values()}
    return 1


def markers(root, arch, case):
    original = populate(root, arch)
    custom = replace(original, development=1 if case == 30 else case not in (31, 32))
    if case == 23:
        custom = custom.subset(["core", "vibe"])
        assert set(custom.entries) == {"core", "vibe", *feed.LIBRARIES}
    file = root / "products.json"
    custom.save(file)
    raw = json.loads(file.read_text())
    if case == 25:
        del raw["development"]
    if case in (26, 27, 28, 32):
        raw["development"] = {26: False, 27: "true", 28: 1, 32: False}[case]
    if case == 29:
        raw["schema"] = 1
    if case == 31:
        assert file.read_bytes() == (root / "delivery/products.json").read_bytes()
        assert "development" not in raw and raw["schema"] == 1
    file.write_text(json.dumps(raw))
    loaded = feed.Catalog.load(file, arch)
    assert loaded == custom
    if loaded.development:
        assert raw["development"] is True and raw["schema"] == 2
        return 2
    return 3


def stage(root, arch, case):
    out = root / "out"
    folder = Path("out/live.sample")
    destination = folder / "early/install/usr/lib/blasto-live"
    destination.mkdir(parents=True)
    pins = root / "approved.sha256"
    source = out / ("development-apps-" + arch)
    pins.write_text(unsigned(source, arch))
    env = {k: v for k, v in os.environ.items() if not k.startswith("BLASTO_PRODUCT_")}
    env["BLASTO_PRODUCT_DEV_PINS"] = str(pins)
    if case != 34:
        env["BLASTO_PRODUCT_URL"] = URL
    if case in (35, 37):
        env["BLASTO_PRODUCT_TRUST"] = str(PUBLISHER) if case == 35 else ""
    if case == 38:
        argv = ["product-feed", arch, "--development-pins", str(pins), "--url", URL]
        destination = out / ("delivery-" + arch)
    else:
        argv = ["media-products", arch, "core" if case == 36 else "desktop", str(folder)]
    main = runpy.run_path(str(ROOT / "scripts" / argv[0]))["main"]
    with patch.dict(main.__globals__, ROOT=root), patch.dict(os.environ, env, clear=True), \
            patch.object(sys, "argv", argv), patch.object(os, "geteuid", return_value=1000), \
            libraries(root, arch), redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
        main()
    assert feed.development_banner() in err.getvalue()
    assert feed.Catalog.load(destination / "products.json", arch).development
    if case != 38:
        assert list(destination.iterdir()) == [destination / "products.json"]
        assert str(pins) not in (destination / "products.json").read_text()
    return 4


def ownership(root, arch, case):
    # Reproduce packages whose tar headers omit the textual owner fields.
    file = installer(root, arch)
    archive = root / "data.tar"
    data = subprocess.check_output(["ar", "p", file, archive.name])
    with tarfile.open(fileobj=BytesIO(data)) as source, tarfile.open(archive, "w") as output:
        for member in source:
            if member.name.endswith("/blasto-stack"):
                member.uname = member.gname = ""
                member.uid = 1000 if case == 40 else 0
                member.gid = 1000 if case == 41 else 0
            output.addfile(member, source.extractfile(member) if member.isfile() else None)
    subprocess.run(["ar", "r", file, archive], check=True)
    feed.inspect(file, "core", arch, stack.checksum(file))
    return 5


def review(root, arch, case):
    catalog = replace(populate(root, arch), development=case != 52)
    program = runpy.run_path(str(ROOT / "installer/blasto-products"))["finish"].__globals__
    with redirect_stdout(StringIO()) as screen:
        if case == 53:
            def forbidden(*args):
                raise AssertionError("Started a product before separate consent")

            with patch.dict(program, installed=lambda *a: True, run_stack=forbidden, clients=forbidden), \
                    patch("builtins.input", return_value="DEV"):
                program["finish"](catalog, object(), "a" * 64, policy=native(arch, "stack-action"),
                                  receipt=root / "receipt")
            assert "Cancelled" in screen.getvalue()
            assert not (root / "receipt").exists()
            return 13
        program["describe"](catalog, case == 51)
    output = screen.getvalue()
    assert "Full service stack" in output
    if feed.UNSIGNED not in output:
        return 12
    assert feed.development_banner() in output and "!" * 72 in output
    return 11


def dispatch(case):
    request = {"action": "preview", "confirmation": "", "apps": {}, "trial": False}
    if case == 54:
        request["development"] = True
    if case == 55:
        request.update(action="install", account={}, development="yes")
    if case == 56:
        request["checksums"] = {}
    runpy.run_path(str(ROOT / "installer/action"))["dispatch"](request, SimpleNamespace())
    raise AssertionError("Invalid approval succeeded")


def exercise(arch, case):
    with TemporaryDirectory() as tmp, chdir(tmp):
        root = Path(tmp).resolve()
        try:
            if case < 23:
                return inputs(root, arch, case)
            if case < 33:
                return markers(root, arch, case)
            if case < 39:
                return stage(root, arch, case)
            if case < 42:
                return ownership(root, arch, case)
            if case < 50 or case == 57:
                selection = {42: 4, 46: 7, 47: 8, 49: 25, 57: 7}.get(case, 13)
                approval = 1 if case == 45 else case in (43, 48, 49, 57)
                result = live(root, arch, selection, development=case != 48, approval=approval)
                return {3: 6, 4: 7, 1: 8, 2: 9, 7: 10}[result]
            if case < 54:
                return review(root, arch, case)
            if case < 57:
                return dispatch(case)
            if case == 58:
                source = root / "signed"
                fixture(source, arch)
                with patch.object(publisher, "development_inputs",
                                  side_effect=AssertionError("Fell back to development mode")):
                    publisher.catalog(arch, URL, FIXTURES / "publisher.asc", source)
                raise AssertionError("Accepted the wrong publisher")
            # The unsupported target is a second guard against running a real build.
            result = subprocess.run([ROOT / "scripts/build-iso", "unsupported", "desktop", "--preview-zip"],
                                    env={"PATH": os.environ["PATH"], "BLASTO_PRODUCT_DEV_PINS": "example"},
                                    capture_output=True, text=True, timeout=10)
            assert result.returncode == 2 and "Use standard media" in result.stderr
            return 0
        except (ValueError, Refused, subprocess.CalledProcessError):
            return 0
