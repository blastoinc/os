"""Use disposable base-files packages, ext4 images and CLI copies. Never mount the test images."""
from io import BytesIO
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from inventory_fixture import fields, inv, row
import common_licenses as check

TEXT = b"Example common license\n"
NAME, ALIAS = "License-1.0", "License"


def archive(case):
    """Feed deliberately inconsistent tar entries directly to the reader."""
    stream = BytesIO()
    prefix = "." + check.COMMON + "/"
    with tarfile.open(fileobj=stream, mode="w") as tar:
        def add(name, kind=tarfile.REGTYPE, target="", data=TEXT):
            item = tarfile.TarInfo(prefix + name)
            item.type = kind
            item.linkname = target
            if kind == tarfile.REGTYPE:
                item.size = len(data)
            tar.addfile(item, BytesIO(data))

        if case != 0:
            add(NAME)
        if case in (1, 2):
            add(ALIAS, tarfile.SYMTYPE, NAME)
        if case == 2:
            add("Other", tarfile.SYMTYPE, ALIAS)
        if case == 3:
            add(ALIAS, tarfile.SYMTYPE, "Absent")
        if case == 4:
            add(ALIAS, tarfile.SYMTYPE, "../other")
        if case == 5:
            add(ALIAS, tarfile.LNKTYPE, NAME)
        if case == 6:
            add(NAME)
        if case == 7:
            add(NAME, tarfile.SYMTYPE, NAME)
        if case == 8:
            add("unexpected/" + NAME)
        if case == 9:
            add("bad\tname")
        if case == 10:
            add("Empty", data=b"")
        if case == 11:
            add("pipe", tarfile.FIFOTYPE)
        if case == 12:
            add("Other", data=TEXT + b"!")
    stream.seek(0)
    with patch.object(check, "LIMIT", len(TEXT)):
        texts, aliases = check.reference(stream)
    assert texts == {NAME: TEXT} and aliases == ({ALIAS: NAME} if case == 1 else {})
    return len(texts) + len(aliases)


def package(root, cpu, case):
    stage = root / "package"
    files = stage / check.COMMON[1:]
    files.mkdir(parents=True)
    (files / NAME).write_bytes(TEXT)
    (files / ALIAS).symlink_to(NAME)
    control = stage / "DEBIAN"
    control.mkdir(mode=0o755)
    control.chmod(0o755)
    (control / "control").write_text(fields("base-files", cpu, "2" if case == 9 else "1"))
    archive = root / "base.deb"
    inv.capture("dpkg-deb", "--build", "-Znone", "--root-owner-group", stage, archive)
    data = archive.read_bytes()
    folder = root / "cache"
    folder.mkdir()
    item = folder / inv.sha(data)
    if case == 6:
        item.symlink_to(archive)
    elif case != 7:
        item.write_bytes(data[::-1] if case == 8 else data)
    if case == 10:
        folder.symlink_to(folder.rename(root / "original"))
    return folder, inv.sha(data), len(data)


def disc(root, cpu, case):
    tree = root / "rootfs"
    files = tree / check.COMMON[1:]
    files.mkdir(parents=True)
    (files / NAME).write_bytes(b"Z" + TEXT[1:] if case == 24 else TEXT)
    if case == 25:
        (files / ALIAS).write_bytes(TEXT)
    elif case != 26:
        (files / ALIAS).symlink_to("other" if case == 27 else NAME)
    status = tree / "var/lib/dpkg"
    status.mkdir(parents=True)
    (status / "status").write_text(row("base-files", cpu, "2" if case == 28 else "1"))
    target = root / f"blasto-core-{cpu}.iso"
    with target.open("xb") as stream:
        stream.truncate(8 * 1024 * 1024)
    inv.capture("mkfs.ext4", "-q", "-F", "-d", tree, target)
    if case == 29:
        target.symlink_to(target.rename(root / "other.iso"))
    if case == 30:
        target = target.rename(root / f"blasto-windows-{cpu}.iso")
    sha = "0" * 64 if case == 23 else check.preview.digest(target.resolve())
    return target, sha


def run(root, cpu, case):
    cache, sha, length = package(root, cpu, case)
    dest = cache / "report" if case == 18 else root / "report"
    if case == 17:
        dest.mkdir()
        (dest / "saved").write_bytes(TEXT)
    folder = root / "inventory"
    d = folder / "common-licenses"
    d.mkdir(parents=True)
    (d / NAME).write_bytes(TEXT)
    if case == 4:
        (d / ALIAS).symlink_to(NAME)
    elif case != 1:
        (d / ALIAS).write_bytes(b"changed" if case == 3 else TEXT)
    if case == 2:
        (d / "extra").write_bytes(TEXT)
    if case == 5:
        d.symlink_to(d.rename(root / "moved"))
    cli = case < 19 or case == 31
    tag = ("cli-" if cli else "core-") + cpu
    scope = "container" if cli else "disk"
    images = [] if case < 19 or case == 21 else [disc(root, cpu, case)]
    if case == 20:
        images *= 2
    if case == 22:
        images[0] = images[0][0], "bad"
    if case == 32:
        images[0] = root / f"blasto-desktop-{cpu}.iso", images[0][1]

    def matched(sources, indexes, work, binaries):
        # The existing source and binary suites verify the signed index path separately.
        assert sources == [folder] and indexes == root / "indexes"
        pkg = inv.Package("base-files", "1", cpu, "other" if case == 11 else "base-files", "1")
        if case != 12:
            key = tag, scope, pkg.name
            binaries.entries[key] = cpu, pkg, ""
            binaries.notices[key] = folder, ""
            binaries.archives[pkg.name, pkg.version, pkg.arch] = pkg, sha, length + int(case == 13)
        return {"images": {tag: {}}, "indexes": {}, "unresolved": int(case == 14),
                "binary_records": {"unresolved": int(case == 15)}}

    def extracted(copy, arch, profile, destination, *, expected_loader, windows):
        assert expected_loader is None and not windows
        assert arch == cpu and profile == "core" and copy.parent == destination and copy != images[0][0]
        return copy

    with patch.object(check.review, "collect", side_effect=matched), \
            patch.object(check.preview, "extract", side_effect=extracted) as inspect:
        try:
            summary = check.build([folder], None if case == 16 else root / "indexes", cache, images, dest)
        except ValueError:
            if case == 17:
                assert (dest / "saved").read_bytes() == TEXT
            else:
                assert not dest.exists()
            if case in (20, 21, 22, 23, 29, 30, 31, 32):
                inspect.assert_not_called()
            return 0
    assert inspect.call_count == int(not cli)
    assert json.loads((dest / "summary.json").read_bytes()) == summary
    assert summary["records"] == 2 and summary["unique_texts"] == 1
    assert summary["qualification"] == "review required"
    if not cli:
        assert summary["images"][tag]["iso_sha256"] == images[0][1]
    actual = (dest / "common-licenses.tsv").read_bytes()
    assert inv.sha(actual) == summary["table_sha256"]
    digest = inv.sha(TEXT)
    assert (dest / "texts" / (digest + ".txt")).read_bytes() == TEXT
    rows = actual.decode().splitlines()
    assert rows == [check.HEADER, f"{tag}\t1\t{sha}\t{ALIAS}\t{NAME}\t{len(TEXT)}\t{digest}",
                    f"{tag}\t1\t{sha}\t{NAME}\t\t{len(TEXT)}\t{digest}"]
    return len(rows) - 1


def measure(arch, case):
    if case >= 33:
        try:
            return archive(case - 33)
        except ValueError:
            return 0
    with TemporaryDirectory() as tmp:
        return run(Path(tmp).resolve(), arch, case)
