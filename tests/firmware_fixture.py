"""Exercise the Blasto policy, parsers, signed Debian fixtures and offline folder reader."""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import gzip
import hashlib
import lzma
import os
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FW = runpy.run_path(str(ROOT / "scripts/blasto-firmware"))
RESULT = ("refuse", "describe", "download", "local", "save", "verified")
PKG = "firmware-realtek"
NAME = "rtw89/rtw8852a_fw.bin"
AR7010 = "ath9k_htc/htc_7010-1.4.0.fw"
AR9271 = "ath9k_htc/htc_9271-1.4.0.fw"
POOL = f"pool/non-free-firmware/f/firmware-nonfree/{PKG}_1_all.deb"


def policy(cpu, case):
    mode = ["lookup", "prepare", "verify", "prepare", "verify"][case] if case < 5 else {
        9: "install", 10: "lookup", 12: "verify"}.get(case, "prepare")
    name = {0: "firmware-iwlwifi", 2: "firmware-brcm80211", 3: "firmware-atheros",
            4: "firmware-mediatek", 7: "firmware-amd-graphics"}.get(case, PKG)
    stage = {3: "checked", 4: "checked", 10: "checked", 11: "failed",
             12: "failed", 13: "unknown"}.get(case, "pending")
    return RESULT.index(FW["decision"]("x86" if case == 8 else cpu, mode, {5: 0, 6: 2}.get(case, 1),
                                       name, stage))


def header(cpu, now, contents, packages):
    return (f"Origin: Debian\nLabel: Debian\nVersion: 13.7\nCodename: trixie\nDate: {format_datetime(now)}\n"
            f"SHA256:\n {contents} non-free-firmware/Contents-all.gz\n"
            f" {packages} non-free-firmware/binary-{cpu}/Packages.xz\n")


def record(size, digest):
    return (f"Package: {PKG}\nVersion: 1\nArchitecture: all\nSection: non-free-firmware/kernel\n"
            f"Filename: {POOL}\nSize: {size}\nSHA256: {digest}\n\n")


def parse(cpu, case, root):
    if case in (77, 78, 79):
        now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        size = {77: 16777216, 78: 16777217, 79: 0}[case]
        text = main_header(cpu, now, "1" * 64 + f" {size}")
        stamp, hashes = FW["release"](text, cpu, now, htc=True)
        return int(stamp == now and hashes == {f"main/binary-{cpu}/Packages.xz": (size, "1" * 64)})
    if case <= 25:
        now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        date = now + timedelta(seconds={17: 301, 24: 300}.get(case, 0))
        size = {21: 0, 22: 1048577, 23: 1048576}.get(case, 99)
        text = header(cpu, date, "0" * 64 + f" {size}", "1" * 64 + " 10")
        if case == 18:
            text = f"Valid-Until: {format_datetime(now)}\n" + text
        if case == 20:
            text += text.splitlines(keepends=True)[-1]
        if case in (14, 15, 16, 19, 25):
            before, after = {14: ("Origin: Debian", "Origin: Other"), 15: ("13.7", "12.4"),
                             16: ("trixie", "other"), 19: (f"binary-{cpu}", "binary-all"),
                             25: ("0" * 64, "z" * 64)}[case]
            assert before in text
            text = text.replace(before, after)
        stamp, hashes = FW["release"](text, cpu, now)
        return int(stamp == date and len(hashes) == 2)
    if case <= 32 or case == 37:
        name = {26: "/etc/example", 27: "rtl/../file", 28: "rtl//file", 29: "--option",
                30: "file\nx", 31: "a" * 241, 32: "", 37: "x" * 240}[case]
        return int(FW["request"](name) == "usr/lib/firmware/" + name)
    text = record(67108865 if case == 36 else 10, "1" * 64)
    if case == 33:
        text = text.replace("Architecture: all", f"Architecture: {cpu}")
    if case == 34:
        text = text.replace(POOL, "pool/other.deb")
    if case == 35:
        text += text
    index = root / "Packages.xz"
    index.write_bytes(lzma.compress(text.encode()))
    return int(bool(FW["select"](index, PKG)))


def sign(root, text):
    # Never use a user's keyring or directory. The test key lives for one example.
    home = root / "gpg"
    home.mkdir(mode=0o700)
    env = dict(os.environ, GNUPGHOME=str(home), HOME=str(root), LC_ALL="C")
    env.pop("GPG_AGENT_INFO", None)

    def gpg(*args, data=b""):
        return subprocess.check_output(["gpg", "--no-options", "--batch", "--pinentry-mode",
                                        "loopback", "--passphrase", "", *args], input=data,
                                       env=env, timeout=45, stderr=subprocess.PIPE)

    keys = root / "archive.pgp"
    try:
        gpg("--quick-generate-key", "Firmware fixture <test@example.invalid>", "ed25519", "sign", "1d")
        keys.write_bytes(gpg("--export"))
        (root / "InRelease").write_bytes(gpg("--clearsign", data=text.encode()))
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], env=env, check=True, timeout=20)
    return keys


def main_header(cpu, now, packages):
    return (f"Origin: Debian\nLabel: Debian\nVersion: 13.7\nCodename: trixie\nDate: {format_datetime(now)}\n"
            f"SHA256:\n {packages} main/binary-{cpu}/Packages.xz\n")


def main_records(data, cpu, case, pool):
    pkg = "firmware-ath9k-htc"
    src = "open-ath9k-htc-firmware"
    data = data.replace(POOL, pool).replace(f"Package: {PKG}", f"Package: {pkg}\nSource: {src}")
    data = data.replace("Section: non-free-firmware/kernel", "Section: misc")
    if case == 62:
        data = data.replace(f"Source: {src}", "Source: other")
    elif case == 63:
        data = data.replace("Section: misc", "Section: other")
    elif case == 64:
        data = data.replace("Architecture: all", f"Architecture: {cpu}")
    elif case == 65:
        data = data.replace(pool, "pool/main/o/other/other_1_all.deb")
    elif case == 66:
        data = ""
    elif case == 67:
        data += data
    return "Package: before\nVersion: 2\n\n" + data + "Package: after\nVersion: 3\n\n"


def flow(cpu, case, root):
    htc = 57 <= case <= 74 or case == 80
    lookup = case in (38, 57)
    offline = case in (40, 49, 50, 51, 53, 59, 60, 61, 73, 74)
    pkg, name, pool = PKG, NAME, POOL
    if htc:
        pkg = "firmware-ath9k-htc"
        name = AR7010 if case in (58, 60) else AR9271
        pool = f"pool/main/o/open-ath9k-htc-firmware/{pkg}_1_all.deb"
    if case == 76:
        name = AR9271.upper()
    if case == 81:
        name = AR9271.replace("1.4.0", "1.4.1")
    wanted = "usr/lib/firmware/" + name
    tree = root / "tree"
    (tree / "DEBIAN").mkdir(parents=True)
    (tree / "DEBIAN").chmod(0o755)
    (tree / "DEBIAN/control").write_text(f"Package: {pkg}\nVersion: 1\nArchitecture: all\n"
                                        "Maintainer: Fixture <test@example.invalid>\nDescription: Test only\n")
    blob = tree / wanted
    blob.parent.mkdir(parents=True)
    if case == 68:
        blob = tree / "usr/lib/firmware" / AR7010
    if case in (48, 70):
        blob.symlink_to("different.bin")
    elif case != 47:
        blob.write_bytes(b"" if case == 56 else b"fixture")
    if case not in (46, 69):
        notice = tree / "usr/share/doc" / pkg / "copyright"
        notice.parent.mkdir(parents=True)
        notice.write_text("Synthetic data only\n")
    package = root / Path(pool).name
    subprocess.run(["dpkg-deb", "-Zxz", "--root-owner-group", "--build", tree, package],
                   check=True, stdout=subprocess.DEVNULL)
    data = record(package.stat().st_size, FW["checksum"](package))
    if htc:
        data = main_records(data, cpu, case, pool)
    if case == 54:
        data = data.replace("Section: non-free-firmware/kernel", "Section: main")
    index = root / "Packages.xz"
    index.write_bytes(lzma.compress(data.encode()))
    listing = f"{wanted}      non-free-firmware/kernel/{pkg}\n"
    if case == 41:
        listing = listing.replace(name, name + ".extra")
    if case == 42:
        listing += listing
    if case == 55:
        listing = listing.replace(name, name.upper())
    if case == 75:
        listing = listing.replace(PKG, "firmware-ath9k-htc")
    if case in (76, 81):
        listing = listing.replace(name, AR9271)
    contents = root / "Contents-all.gz"
    contents.write_bytes(gzip.compress(listing.encode()))

    def meta(item):
        return f'{FW["checksum"](item)} {item.stat().st_size}'

    release = header(cpu, datetime.now(timezone.utc), meta(contents), meta(index))
    if htc and case != 80:
        release = main_header(cpu, datetime.now(timezone.utc), meta(index))
    keys = sign(root, release)
    signed = root / "InRelease"
    if case == 43:
        signed.write_bytes(signed.read_bytes().replace(b"13.7", b"13.8"))
    if case in (44, 71):
        index.write_bytes(index.read_bytes()[:-1])
    if case in (45, 72):
        with package.open("r+b") as target:
            target.write(b"x")
    folder = root / "kit"
    if case == 52:
        folder.mkdir()
        (folder / "preserve").write_bytes(b"private")
    online = True
    allowed = ["dists/trixie/InRelease"]
    if htc:
        allowed.append(f"dists/trixie/main/binary-{cpu}/Packages.xz")
    else:
        allowed.extend(["dists/trixie/non-free-firmware/Contents-all.gz",
                        f"dists/trixie/non-free-firmware/binary-{cpu}/Packages.xz"])
    if not lookup:
        allowed.append(pool)
    calls = []

    def fetch(url, path, limit):
        assert online and url == allowed[len(calls)]
        calls.append(url)
        shutil.copyfile(root / Path(url).name, path)

    resolve = FW["resolve"]
    with patch.dict(resolve.__globals__, KEYS=keys, fetch=fetch):
        try:
            if lookup:
                result = resolve(cpu, name, "lookup")
                assert not folder.exists()
            else:
                result = resolve(cpu, name, "prepare", folder)
                assert set(f.name for f in folder.iterdir()) == {Path(url).name for url in allowed}
                if offline:
                    online = False
                    local = folder / package.name
                    if case == 49:
                        local.unlink()
                    elif case == 73:
                        (folder / index.name).unlink()
                    elif case in (50, 74):
                        local.write_bytes(b"changed")
                    elif case == 51:
                        local.unlink()
                        local.symlink_to(package)
                    if case in (53, 61):
                        cpu = "arm64" if cpu == "amd64" else "amd64"
                    result = resolve(cpu, name, "verify", folder)
            assert calls == allowed and result[1:3] == (pkg, "1")
            return RESULT.index(result[0])
        except (ValueError, subprocess.CalledProcessError) as exc:
            if isinstance(exc, subprocess.CalledProcessError):
                if case != 43 or exc.cmd[0] != "/usr/bin/sqv":
                    raise
            if offline:
                assert not online, "Expected preparation to succeed before testing the offline media"
                assert calls == allowed
            if case == 52:
                assert not calls and (folder / "preserve").read_bytes() == b"private"
            elif online:
                assert not folder.exists()
            if case in (41, 42, 43, 44, 54, 55):
                assert pool not in calls
            if case in (62, 63, 64, 65, 66, 67, 71):
                assert calls == allowed[:-1]
            if case in (75, 76, 81):
                assert calls == allowed[:2]
            if case == 80:
                assert calls == allowed[:1]
            if case in (45, 46, 47, 48, 56, 68, 69, 70, 72):
                assert calls == allowed
            return RESULT.index("refuse")


def measure(cpu, program, case):
    with patch.dict(FW["decision"].__globals__, POLICY=program):
        if case < 14:
            return policy(cpu, case)
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            if case <= 37 or case in (77, 78, 79):
                try:
                    return parse(cpu, case, root)
                except ValueError:
                    return 0
            return flow(cpu, case, root)
