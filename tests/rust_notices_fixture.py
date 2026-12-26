"""Exercise the Rust notice rules using files extracted from each actual guest package."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

from cli_inventory import ROOT, DOC, rust_notices


def measure(arch, scenario):
    with TemporaryDirectory() as temp:
        folder = Path(temp).resolve()
        base = folder / "package"
        subprocess.run(["dpkg-deb", "--extract", ROOT / "out" / f"blasto-hw-{arch}.deb", base],
                       stdin=subprocess.DEVNULL, check=True, timeout=30)
        source = base / DOC / "rust"
        # A missing or incorrect package must fail the entire suite, including rejection cases.
        good = rust_notices.checked(source)
        assert len(good) == 13 and sum(map(len, good.values())) == 458581
        assert b"Copyright notices for The Rust Standard Library" in good["COPYRIGHT-library.html"]
        assert b"The Rust Project Developers" in good["COPYRIGHT-library.html"]
        assert b"Permission is hereby granted" in good["licenses/MIT.txt"]
        assert all((source / name).stat().st_mode & 0o777 == 0o644 for name in good)
        files = sorted(good)
        destination = folder / "copy"
        compiler = False
        first = source / files[0]
        if 1 <= scenario <= 13:
            (source / files[scenario - 1]).unlink()
        if 14 <= scenario <= 26:
            name = files[scenario - 14]
            data = bytearray(good[name])
            data[-1] ^= 1
            (source / name).write_bytes(data)
        if scenario == 27:
            first.write_bytes(good[files[0]][:-1])
        if scenario == 28:
            first.write_bytes(good[files[0]] + b" ")
        if scenario == 29:
            first.rename(folder / "elsewhere")
            first.symlink_to(folder / "elsewhere")
        if scenario == 30:
            (source / "licenses").rename(folder / "original")
            (source / "licenses").symlink_to(folder / "original")
        if scenario == 31:
            (source / "licenses" / "other.txt").write_text("extra")
        if scenario in (32, 33):
            (source / "COPYRIGHT.html").write_text("other toolchain material")
            compiler = scenario == 33
        if scenario == 34:
            source.rename(folder / "real")
            source.symlink_to(folder / "real")
        if scenario == 35:
            destination.mkdir()
            (destination / "keep").write_text("existing")
        if scenario == 36:
            destination.symlink_to(source)
        if scenario == 37:
            destination.symlink_to(folder / "missing")
        if scenario == 38:
            (folder / "real").mkdir()
            (folder / "alias").symlink_to(folder / "real")
            destination = folder / "alias" / "copy"
        if scenario == 39:
            first.unlink()
            first.mkdir()
        if scenario == 40:
            compiler = True
            (source / "licenses" / "new.txt").write_text("a new license")
        if scenario == 41:
            compiler = True
            (source / "licenses/MIT.txt").unlink()
        try:
            rust_notices.copy(source, destination, compiler=compiler)
        except (OSError, ValueError):
            if scenario == 35:
                assert [p.name for p in destination.iterdir()] == ["keep"]
                assert (destination / "keep").read_text() == "existing"
            elif scenario in (36, 37):
                assert destination.is_symlink() and not (folder / "missing").exists()
                assert rust_notices.checked(source) == good
            else:
                assert not destination.exists()
            return 0
        assert rust_notices.checked(destination) == good
        assert all((destination / name).read_bytes() == payload for name, payload in good.items())
        assert {name: (len(blob), sha256(blob).hexdigest()) for name, blob in good.items()} == rust_notices.FILES
        return 1
