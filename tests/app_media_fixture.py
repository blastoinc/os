"""Exercise the packager using test signatures and an isolated runtime cache."""
from contextlib import chdir, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from stack_fixture import fixture, FIXTURES, ROOT, stack

sys.path.insert(0, str(ROOT / "vm"))
import optional


def exercise(arch, scenario):
    cpu = ("arm64" if arch == "amd64" else "amd64") if scenario == 4 else arch
    profile = "core" if scenario in (1, 3) else "desktop"
    main = runpy.run_path(str(ROOT / "scripts/media-apps"))["main"]
    with TemporaryDirectory() as temp, chdir(temp):
        root = Path(temp).resolve()
        directory = Path("out/live.sample/iso/blasto")
        directory.mkdir(parents=True)
        source = root / "out" / ("apps-" + arch)
        publisher = FIXTURES / "publisher.asc"
        raw = root / "incoming"
        fixture(raw, cpu)
        stack.stage(raw, cpu, publisher, source)
        key = publisher
        if scenario == 5:
            key = FIXTURES / "detached.asc"
        if scenario == 6:
            key = source / "signer.pgp"
        if scenario == 7:
            key = Path("incoming/key")
            key.write_bytes(publisher.read_bytes())
        if scenario == 10:
            directory = root / directory
        if scenario == 11:
            directory.rename(directory.parent / "other")
            directory.symlink_to("other", target_is_directory=True)
        if scenario == 12:
            (directory / "apps").write_bytes(b"keep")
        if scenario == 13:
            (source / f"pulse-desktop_{arch}.deb").write_bytes(b"changed")
        if scenario == 14:
            (source / "unlisted.txt").write_text("must stay off media")
        # The trusted Debian metadata lookup runs during the real media build.
        # Use independent fixture digests to test the exact cache copy here.
        cache = root / "cache"
        libs = cache / ("app-runtime-" + arch)
        libs.mkdir(parents=True)
        records = []
        for package in sorted(optional.APP_LIBS):
            file = libs / f"{package}_1_{arch}.deb"
            file.write_bytes(package.encode())
            records.append((optional.digest(file), file.name, "fixture"))
        if scenario == 8:
            file.unlink()
        if scenario == 9:
            file.write_bytes(b"corrupt")
        if scenario == 15:
            file.rename(libs / "other")
            file.symlink_to("other")
        env = {} if scenario in (0, 1) else {"BLASTO_APP_KEYRING": str(key)}
        argv = ["media-apps", arch, profile, str(directory)]
        with patch.dict(main.__globals__, {"ROOT": root}), patch.object(sys, "argv", argv), \
                patch.dict(os.environ, dict(env, PATH=os.environ["PATH"]), clear=True), \
                patch.object(optional, "CACHE", cache), patch.object(optional, "approved", return_value=records), \
                redirect_stdout(StringIO()):
            try:
                main()
            except (ValueError, OSError, subprocess.SubprocessError):
                if scenario == 12:
                    assert (directory / "apps").read_bytes() == b"keep"
                else:
                    assert not list(directory.iterdir())
                return 1
        if not list(directory.iterdir()):
            return 0
        assert {p.name for p in directory.iterdir()} == {"apps", "app-runtime"}
        apps = directory / "apps"
        assert set(stack.packages(apps, arch)) == {"vibe", "pulse"}
        assert not (apps / "unlisted.txt").exists()
        runtime = directory / "app-runtime"
        assert (runtime / "SHA256SUMS").read_text() == "".join(f"{sha}  {name}\n" for sha, name, _ in records)
        assert all(optional.digest(runtime / name) == sha for sha, name, _ in records)
        return 2
