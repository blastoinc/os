"""Exercise signed firmware records and exact archive pairs without extracting any archive."""
import csv
from datetime import datetime, timezone
import gzip
from io import BytesIO
import lzma
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from firmware_fixture import FW, RESULT, ROOT, PKG, POOL, header, record, sign

BRCM = "firmware-brcm80211"
CATALOG = "non-free-firmware/kernel/"
BASE = "usr/lib/firmware/"
CASES = (
    "save",
    "lookup",
    "regular",
    "target-first",
    "wrong-relative",
    "slash",
    "case",
    "dot",
    "extra",
    "no-link",
    "empty-target",
    "no-target",
    "chain",
    "hardlink",
    "hard-target",
    "duplicate",
    "duplicate-target",
    "no-notice",
    "linked-notice",
    "empty-notice",
    "dup-notice",
    "no-owner",
    "other-owner",
    "two-owners",
    "dup-owner",
    "source-dup",
    "other-package",
    "unlisted",
    "suffix",
    "board",
    "wrong-target",
    "bad-local",
    "bad-contents",
    "other-cpu",
    "symlink",
    "local-bad-link",
    "local-missing",
    "local-owner",
    "bad-package",
    "bad-blob",
    "native-save",
    "native-verify",
    "native-other",
    "native-lookup",
    "native-count",
)


def names(scenario):
    # Use the recorded kernel and archive results as an independent source of names.
    with (ROOT / "evidence/drivers/wireless-targets.csv").open() as data:
        pairs = [(r["refused_link"], r["regular_file"]) for r in csv.DictReader(data)]
    assert len(pairs) == 19
    assert FW["BRCM_PAIRS"] == {BASE + a: b for a, b in pairs}
    if scenario < len(pairs):
        return "offline", *pairs[scenario]
    case = CASES[scenario - len(pairs)]
    part = {"unlisted": "9999-sdio.bin", "suffix": "43362-sdio.clm_blob",
            "board": "4356-pcie.other.bin"}.get(case, "4356-pcie.bin")
    return case, "brcm/brcmfmac" + part, "cypress/cyfmac" + part


def native(cpu, case):
    mode = {"native-save": "prepare", "native-lookup": "lookup"}.get(case, "verify")
    pkg = PKG if case == "native-other" else BRCM
    count = 2 if case == "native-count" else 1
    return RESULT.index(FW["decision"](cpu, mode, count, pkg, "brcm-pair"))


def make_archive(root, package, pkg, name, dest, case, link_text):
    # Build the data tar directly so that duplicates and ordering survive packaging.
    (root / "debian-binary").write_bytes(b"2.0\n")
    with tarfile.open(root / "control.tar", "w") as controls:
        info = tarfile.TarInfo("./control")
        control = (f"Package: {pkg}\nVersion: 1\nArchitecture: all\n"
                   "Maintainer: Fixture <test@example.invalid>\nDescription: Fixture\n").encode()
        info.size = len(control)
        controls.addfile(info, BytesIO(control))
    wanted, other = BASE + name, BASE + dest
    text = {"slash": "/" + other, "wrong-relative": dest, "case": "../" + dest.upper(),
            "dot": ".././" + dest, "extra": "../../" + dest,
            "local-bad-link": "other.bin"}.get(case, link_text if link_text is not None else "../" + dest)
    with tarfile.open(root / "data.tar", "w") as files:
        def put(path, content=b"sample", *, symlink=None, hardlink=None):
            info = tarfile.TarInfo("./" + path)
            if symlink or hardlink:
                info.type = tarfile.SYMTYPE if symlink else tarfile.LNKTYPE
                info.linkname = symlink or hardlink
            else:
                info.size = len(content)
            files.addfile(info, BytesIO(content))

        if case == "target-first":
            put(other)
        if case in ("regular", "bad-blob"):
            put(wanted, b"ok" if case == "regular" else b"")
        elif case == "hardlink":
            put(wanted, hardlink=other)
        elif case != "no-link":
            put(wanted, symlink=text)
            if case == "duplicate":
                put(wanted, symlink=text)
        if case == "chain":
            put(other, symlink="another.bin")
            put(BASE + "cypress/another.bin")
        elif case == "hard-target":
            put(other, hardlink=wanted)
        elif case not in ("target-first", "no-target", "local-missing", "regular"):
            put(other, b"" if case == "empty-target" else b"target")
            if case == "duplicate-target":
                put(other)
        notice = f"usr/share/doc/{pkg}/copyright"
        if case == "linked-notice":
            put(notice, symlink="terms")
        elif case != "no-notice":
            put(notice, b"" if case == "empty-notice" else b"Test only")
            if case == "dup-notice":
                put(notice)
    subprocess.run(["ar", "rc", package, "debian-binary", "control.tar", "data.tar"],
                   check=True, cwd=root)


def exercise(root, cpu, case, name, dest, *, link_text=None, source=BRCM):
    pkg = PKG if case in ("other-package", "board-package") else source
    pool = POOL.replace(PKG, pkg)
    if case == "wrong-target":
        dest = "cypress/cyfmac4356-sdio.bin"
    package = root / Path(pool).name
    make_archive(root, package, pkg, name, dest, case, link_text)
    data = record(package.stat().st_size, FW["checksum"](package)).replace(PKG, pkg)
    index = root / "Packages.xz"
    index.write_bytes(lzma.compress(data.encode()))
    listing = f"{BASE}{name}    {CATALOG}{pkg}\n"
    if case == "source-dup":
        listing *= 2
    if case not in ("no-owner", "regular"):
        owner = PKG if case in ("other-owner", "local-owner") else pkg
        if case == "two-owners":
            owner += "," + CATALOG + PKG
        listing += f"{BASE}{dest}    {CATALOG}{owner}\n" * (2 if case == "dup-owner" else 1)
    contents = root / "Contents-all.gz"
    contents.write_bytes(gzip.compress(listing.encode()))

    def meta(item):
        return f'{FW["checksum"](item)} {item.stat().st_size}'

    keys = sign(root, header(cpu, datetime.now(timezone.utc), meta(contents), meta(index)))
    if case == "bad-package":
        package.write_bytes(package.read_bytes()[:-1] + b"x")
    direct = case.startswith("local-")
    expected = ["dists/trixie/InRelease", "dists/trixie/non-free-firmware/Contents-all.gz",
                f"dists/trixie/non-free-firmware/binary-{cpu}/Packages.xz", pool]
    calls = []
    offline = direct
    folder = root / "kit"

    def fetch(url, path, limit):
        assert not offline and url == expected[len(calls)]
        calls.append(url)
        shutil.copyfile(root / Path(url).name, path)

    resolve = FW["resolve"]
    with patch.dict(resolve.__globals__, KEYS=keys, fetch=fetch):
        try:
            if direct:
                result = resolve(cpu, name, "verify", root)
            elif case == "lookup":
                result = resolve(cpu, name, "lookup")
                assert calls == expected[:-1] and not folder.exists()
            else:
                result = resolve(cpu, name, "prepare", folder)
                assert calls == expected and result[0] == "save"
                assert {f.name for f in folder.iterdir()} == {Path(url).name for url in expected}
                if case != "save":
                    offline = True
                    if case == "bad-local":
                        (folder / package.name).write_bytes(b"changed")
                    elif case == "bad-contents":
                        (folder / contents.name).write_bytes(b"changed")
                    elif case == "symlink":
                        (folder / package.name).unlink()
                        (folder / package.name).symlink_to(package)
                    elif case == "other-cpu":
                        cpu = "arm64" if cpu == "amd64" else "amd64"
                    result = resolve(cpu, name, "verify", folder)
            assert result[1:3] == (pkg, "1")
            return RESULT.index(result[0])
        except ValueError:
            short = case in ("source-dup", "board-package")
            assert calls == ([] if direct else expected[:2] if short else expected)
            assert offline == (direct or case in ("bad-local", "bad-contents", "other-cpu", "symlink"))
            assert folder.exists() == (offline and not direct)
            return RESULT.index("refuse")


def measure(cpu, program, scenario):
    case, name, dest = names(scenario)
    with patch.dict(FW["decision"].__globals__, POLICY=program):
        if case.startswith("native-"):
            return native(cpu, case)
        with TemporaryDirectory() as temporary:
            return exercise(Path(temporary).resolve(), cpu, case, name, dest)
