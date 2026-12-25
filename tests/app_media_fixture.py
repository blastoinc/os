"""Exercise the product exclusion guard on the real ISO paths in a temporary workspace."""
from contextlib import chdir
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from setup_fixture import products
from stack_fixture import fixture, FIXTURES, ROOT, stack

sys.path.insert(0, str(ROOT / "live"))
import audit


def exercise(arch, scenario):
    cpu = "i386" if scenario == 4 else arch
    profile = "core" if scenario in (1, 3) else "desktop"
    if scenario == 5:
        profile = "unknown"
    main = runpy.run_path(str(ROOT / "scripts/media-apps"))["main"]
    with TemporaryDirectory() as temp, chdir(temp):
        root = Path(temp).resolve()
        work = Path("out/live.sample")
        media = work / "iso/blasto"
        early = work / "early/install/usr/lib/blasto-live"
        early.mkdir(parents=True)
        media.mkdir(parents=True)
        (media / "vmlinuz").write_bytes(b"kernel")
        env = {}
        if scenario in (0, 1, 2, 3, 25):
            source = root / "out" / ("apps-" + arch) if scenario != 25 else media / "apps"
            raw = root / "incoming"
            fixture(raw, arch)
            stack.stage(raw, arch, FIXTURES / "publisher.asc", source)
            if scenario == 25:
                with patch.object(products, "LIVE", work):
                    assert products.catalogue("desktop", arch) == ({}, "")
                return 0
        if scenario in (2, 3):
            env["BLASTO_APP_KEYRING"] = str(FIXTURES / "publisher.asc") if scenario == 2 else ""
        if scenario in (6, 7):
            (media / ("apps" if scenario == 6 else "app-runtime")).mkdir()
        if scenario == 8:
            (media / "blasto-core.deb").touch()
        if scenario == 9:
            (media.parent / "Stack.AppImage").touch()
        if scenario == 10:
            work = root / work
        if scenario in (11, 28):
            path = media if scenario == 11 else media.parent
            path.rename(path.with_name("other"))
            path.symlink_to("other", target_is_directory=True)
        if scenario in (12, 13, 14):
            (early / {12: "extra.deb", 13: "blasto-stack", 14: "Extra.AppImage"}[scenario]).touch()
        if 15 <= scenario <= 19 or scenario in (27, 31):
            if scenario != 27:
                env["BLASTO_INCLUDE_DOCKER"] = "1"
            folder = media / "docker-packages"
            folder.mkdir()
            (folder / "SHA256SUMS").touch()
            for name in sorted(main.__globals__["DOCKER"]):
                file = folder / f"{name}_1_{arch}.deb"
                file.touch()
            if scenario == 16:
                (folder / f"vibe-desktop_1_{arch}.deb").touch()
            if scenario == 17:
                file.unlink()
            if scenario == 18:
                file.unlink()
                file.symlink_to("SHA256SUMS")
            if scenario == 19:
                file.rename(folder / f"{name}_1_i386.deb")
        if 30 <= scenario <= 36:
            if scenario != 36:
                env["BLASTO_INCLUDE_ENCRYPTION"] = "1"
            folder = media / "home-packages"
            folder.mkdir()
            (folder / "SHA256SUMS").touch()
            for name in sorted(main.__globals__["HOME"]):
                file = folder / f"{name}_1_{arch}.deb"
                file.touch()
            if scenario == 32:
                (folder / f"stack-installer_1_{arch}.deb").touch()
            if scenario in (33, 34):
                file.unlink()
            if scenario == 34:
                file.symlink_to("SHA256SUMS")
            if scenario == 35:
                file.rename(folder / f"{name}_1_i386.deb")
        if scenario == 26:
            (media / "vmlinuz").rename(root / "old")
            (media / "vmlinuz").symlink_to(root / "old")
        argv = ["media-apps", cpu, profile, str(work)]
        with patch.dict(main.__globals__, {"ROOT": root}), patch.object(sys, "argv", argv), \
                patch.dict(os.environ, dict(env, PATH=os.environ["PATH"]), clear=True):
            try:
                if scenario in (20, 21, 23, 29):
                    names = {20: ["blasto-core"], 21: ["blasto-stack"], 29: ["stack-installer"],
                             23: ["blasto-hw", "coreutils", "libpulse0", "pipewire-pulse", "nodejs"]}
                    audit.check_products(names[scenario])
                if scenario == 22:
                    for product in stack.PRODUCTS:
                        try:
                            audit.check_products([f"{product}-desktop:{arch}"])
                        except ValueError:
                            continue
                        raise AssertionError(product)
                    return 1
                if scenario == 24:
                    status = b"Package: pulse-desktop\nStatus: deinstall ok config-files\n"
                    with patch.object(audit, "read", return_value=status):
                        audit.audit("before", Path("image"), root / "state", "core", arch, root / "listing")
                main()
            except ValueError:
                return 1
        if scenario in (0, 1):
            assert list(media.iterdir()) == [media / "vmlinuz"] and not list(early.iterdir())
        return 0
