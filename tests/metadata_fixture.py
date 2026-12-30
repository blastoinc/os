"""Exercise release metadata staging and isolation of the on-demand test VM."""
from contextlib import chdir, redirect_stdout, redirect_stderr
from io import StringIO
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from feed_fixture import FIXTURES, PUBLISHER, ROOT, URL, feed, fixture, libraries
import guest_products


def stage(root, arch, case):
    main = runpy.run_path(str(ROOT / "scripts/media-products"))["main"]
    work = Path("out/live.sample")
    target = work / "early/install/usr/lib/blasto-live"
    target.mkdir(parents=True)
    source = root / "out" / ("apps-" + arch)
    fixture(source, arch)
    url = guest_products.URL if case in (11, 13, 14, 17) else URL
    if case == 10:
        url = URL.replace("https:", "http:")
    if case == 19:
        url = ""
    key = FIXTURES / "publisher.asc" if case == 8 else PUBLISHER
    cert = root / "server.pem"
    cert.write_text("-----BEGIN CERTIFICATE-----\nZml4dHVyZQ==\n-----END CERTIFICATE-----\n")
    if case == 13:
        cert.write_text("other-data")
    if case == 14:
        cert.write_text("X" * 4096)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BLASTO_PRODUCT_")}
    if case not in (0, 3, 29):
        env["BLASTO_PRODUCT_URL"] = url
    if case not in (0, 2, 29):
        env["BLASTO_PRODUCT_TRUST"] = str(key)
    if case in (11, 12, 13, 14, 29):
        env["BLASTO_PRODUCT_TEST_CA"] = str(cert)
    if case == 7:
        target.rename(target.with_name("other"))
        target.symlink_to("other")
    if case == 9:
        (source / f"stack-installer_{arch}.deb").unlink()
    if case == 15:
        (target / "products.json").write_text("preserve")
    if case == 18:
        target.rmdir()
    argv = ["media-products", "i386" if case == 5 else arch, "core" if case == 4 else "desktop",
            str(root / work if case == 6 else work)]
    with patch.dict(main.__globals__, ROOT=root), patch.dict(os.environ, env, clear=True), \
            patch.object(sys, "argv", argv), patch.object(os, "geteuid", return_value=0 if case == 16 else 1000), \
            libraries(root, arch), redirect_stdout(StringIO()):
        try:
            main()
        finally:
            if case == 15:
                assert (target / "products.json").read_text() == "preserve"
    files = {p.name for p in target.iterdir()}
    if not files:
        return 1
    pins = feed.Catalog.load(target / "products.json", arch)
    assert pins.url == url and "core" in pins.entries and "vibe" in pins.entries
    if "product-test-ca.pem" in files:
        assert (target / "product-test-ca.pem").read_bytes() == cert.read_bytes()
        assert files == {"products.json", "product-test-ca.pem"}
        return 3
    assert files == {"products.json"}
    return 2


def simulator(case):
    path = {21: "/tmp/serve.py", 22: "/tmp/blasto-apps-one,two/serve.py",
            28: "/tmp/blasto-apps-one/serve.py extra"}.get(case, "/tmp/blasto-apps-one/serve.py")
    args = guest_products.devices(path)
    assert args[0] == "-netdev" and args[1].startswith("user,id=products,ipv6=off,restrict=on,")
    assert "guestfwd=tcp:10.0.2.100:9443-cmd:/usr/bin/python3 -IS " + path in args[1]
    assert len(args) == 4 and args[2] == "-device" and "hostfwd" not in args[1]
    return 4


def reject(arch, case):
    main = runpy.run_path(str(ROOT / "tests/install-vm.py"))["main"]
    options = {23: ["--test-product", "vibe", "--gui"],
               24: ["--fixture-apps"], 25: ["--fixture-apps", "--network-test", "isolated"],
               26: ["--fixture-apps", "--boot-only"], 27: ["--fixture-apps", "--test-product-link", "bots"]}
    argv = ["install-vm.py", arch, "--profile", "core" if case == 24 else "desktop", *options[case]]
    with patch.object(sys, "argv", argv), redirect_stderr(StringIO()) as err, \
            patch.object(Path, "mkdir", side_effect=AssertionError("Created a test folder")), \
            patch.object(subprocess, "Popen", side_effect=AssertionError("Launched a VM")):
        try:
            main()
        except SystemExit as error:
            assert error.code == 2 and "error:" in err.getvalue()
            return 5
    raise AssertionError("Unexpected product test mode")


def exercise(arch, case):
    with TemporaryDirectory() as tmp, chdir(tmp), patch.object(sys, "path", sys.path.copy()):
        try:
            if case in (20, 21, 22, 28):
                return simulator(case)
            if 23 <= case <= 27:
                return reject(arch, case)
            return stage(Path(tmp).resolve(), arch, case)
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0
