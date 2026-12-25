"""Exercise local source reports without accessing the network or loading a guest."""
from contextlib import redirect_stdout
from io import StringIO
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from hashlib import sha256
import json
import lzma
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import inventory as inv
import source_review as review
import refresh


def inventory(root, arch, case):
    root.mkdir()
    cli = case in (39, 40, 42, 43)
    scope = "container" if cli else "disk"
    source = "libsample"
    pkg = inv.Package("sample", "2.0-1+b1", arch, source, "1:2.0-1",
                      (("Static-Built-Using", "support", "1"),))
    local = inv.Package("blasto-hw", "0.4.0-1", arch, "blasto-hw", "0.4.0-1")
    items = [(scope, pkg, b"sample", ""), ("copied" if cli else scope, local, b"local", "")]
    if not cli:
        items += [(s, inv.Package(s, "1", arch, source, "1:2.0-1"), b"boot", "") for s in ("initramfs", "uefi")]
    meta = inv.tables(root, items)
    meta.update(cpu=arch, profile="cli" if cli else "core", format=1, installed=1 if cli else 2)
    if cli:
        meta.update(docker_sha256="e" * 64, oci_sha256="c" * 64, manifest="sha256:" + "b" * 64)
        if case == 42:
            meta["oci_sha256"] = "bad"
        if case == 43:
            meta["manifest"] = "bad"
    else:
        meta.update(disk_sha256="d" * 64, boot_inputs=2)
    if case == 26:
        meta["installed"] += 1
    if case == 27:
        meta["cpu"] = "arm64" if arch == "amd64" else "amd64"
    if case == 28:
        meta["disk_sha256"] = "bad"
    (root / "summary.json").write_text(json.dumps(meta))
    src = root / "source-packages.tsv"
    binary = root / "binary-packages.tsv"
    linked = root / "linked-sources.tsv"
    if case == 23:
        src.write_text(src.read_text().replace("support\t1\n", ""))
    if case == 24:
        linked.write_text(linked.read_text().splitlines()[0] + "\n")
    if case == 25:
        binary.write_text(binary.read_text().replace("disk\t", "other\t"))
    if case == 29:
        src.symlink_to(src.rename(root / "elsewhere"))
    if case == 35:
        linked.write_text(linked.read_text().replace("disk\tsample", "disk\tother"))
    if case == 36:
        binary.write_text(binary.read_text().replace("uefi\tuefi", "initramfs\tuefi"))
    if case == 38:
        linked.write_text(linked.read_text().replace("support\t1", "support\t../1"))
    if case == 40:
        binary.write_text(binary.read_text().replace("copied\tblasto-hw", "copied\tother"))


def package(suite, name, version, case):
    prefix = "libs" if name == "libsample" else name[0]
    base = "pool/updates/main" if suite == "trixie-security" else "pool/main"
    directory = f"{base}/{prefix}/{name}"
    ver = version.partition(":")[2] or version
    dsc = f"{name}_{ver}.dsc"
    tar = f"{name}_{ver}.tar.xz"
    if case == 15:
        directory += "/.."
    if case == 16:
        tar = f"{name}_1/../../payload"
    if case == 44:
        tar = f"{name}_{ver}.tar.xz.asc"
    if case == 17:
        dsc = f"{name}_5.dsc"
    checksum = "c" * 64 if case == 21 and suite == "trixie-updates" else "a" * 64
    if case == 22:
        checksum = checksum[:-1]
    lines = [f"Package: {name}", f"Version: {version}", "Checksums-Sha256:"]
    if case != 33:
        lines.append(f" {checksum} 20 {dsc}")
    if case != 34:
        lines.append(f" {'b' * 64} {0 if case == 18 else 30} {tar}")
    if case == 19:
        lines.append(lines[-1])
    lines.append("Directory: " + directory)
    return ("\n".join(lines) + "\n\n").encode()


def index(folder, suite, case):
    root = folder / suite
    root.mkdir(parents=True)
    primary = "trixie-security" if case in (2, 9) else "trixie"
    if suite == primary or (case in (1, 21) and suite == "trixie-updates"):
        data = package(suite, "libsample", "1:2.0-2" if case == 3 else "1:2.0-1", case)
        if case != 41:
            data += package(suite, "support", "1", case)
        if case == 20:
            data += data
    else:
        data = package(suite, "unrelated", "3", 0)
    packed = lzma.compress(data, preset=0)
    now = datetime.now(timezone.utc)
    date = now + timedelta(days=1) if case == 6 else now - timedelta(hours=1)
    valid = now + timedelta(days=-1 if case == 5 else 1)
    entries = ["Origin: " + ("other" if case == 8 else "Debian"),
               "Codename: " + ("sid" if case == 7 else suite), "Date: " + format_datetime(date)]
    if case != 9 or suite != "trixie-security":
        entries.append("Valid-Until: " + format_datetime(valid))
    entries.append("SHA256:")
    digest = "0" * 64 if case == 11 else sha256(data).hexdigest()
    entries.append(f" {digest} {len(data) + (case == 12)} main/source/Sources")
    if case != 14:
        entries.append(f" {sha256(packed).hexdigest()} {len(packed)} main/source/Sources.xz")
    if case == 13:
        entries.append(entries[-1])
    (root / "InRelease").write_text("\n".join(entries) + "\n")
    file = root / "Sources.xz"
    file.write_bytes(packed[::-1] if case == 10 else packed)
    if case == 37:
        file.symlink_to(file.rename(root / "alternate"))


def unsigned(image, tables, dest):
    # A missing or broken verifier is a failed test, never the expected refusal.
    fixtures = Path(__file__).resolve().parent / "fixtures/inputs"
    if not Path(refresh.KEYRING).read_bytes():
        raise RuntimeError("Missing Debian archive keyring")
    with patch.object(refresh, "KEYRING", fixtures / "fixture.asc"):
        control = review.verify(fixtures / "InRelease", dest.parent / "control")
    if "Label: Blasto Offline Fixture" not in control.splitlines():
        raise RuntimeError("Signed control did not verify")
    try:
        review.build([image], tables, dest)
    except subprocess.CalledProcessError as error:
        if (error.returncode != 1 or error.cmd[:4] != ["sqv", "--keyring", refresh.KEYRING, "--cleartext"]
                or Path(error.cmd[-1]).name != "InRelease" or dest.exists()):
            raise
        return 0
    raise AssertionError("Unsigned release was accepted")


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        image, tables, dest = root / "inventory", root / "meta", root / "report"
        inventory(image, arch, case)
        for suite in review.ARCHIVES:
            index(tables, suite, case)
        if case == 31:
            dest.mkdir()
            (dest / "old").write_text("existing")
        # Synthetic data stands in for the decoded release fields. Case 32
        # deliberately passes unsigned text to the real Debian verifier.
        if case == 32:
            with patch.object(review, "download", side_effect=AssertionError("Unexpected network")):
                return unsigned(image, tables, dest)
        with patch.object(review, "verify", side_effect=lambda release, out: release.read_text()), \
                redirect_stdout(StringIO()), \
                patch.object(review, "download", side_effect=AssertionError("Unexpected network")):
            try:
                result = review.build([image, image] if case == 30 else [image], tables, dest)
            except ValueError:
                if case == 31:
                    assert (dest / "old").read_text() == "existing"
                else:
                    assert not dest.exists()
                return 0
        assert result["versions"] == 3 and result["local"] == 1
        assert result == json.loads((dest / "summary.json").read_text())
        versions = (dest / "requirements.tsv").read_text()
        assert "blasto-hw\t0.4.0-1\tlocal\t" in versions
        if result["unresolved"]:
            assert versions.count("\tunresolved\t") == 1 and result["indexed"] == 1
            return 2
        assert "libsample\t1:2.0-1\tindexed\t" in versions
        assert result["archive_bytes"] == 100 and result["distinct_paths"] == 4
        files = (dest / "source-files.tsv").read_text()
        assert "libsample_2.0-1.dsc" in files and "support_1.tar.xz" in files
        if case == 2:
            assert "/debian-security/pool/updates/main/" in files
        return 1
