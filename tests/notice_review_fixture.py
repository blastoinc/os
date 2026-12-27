"""Compare small real Debian archives with temporary inventories and local index fixtures."""
from contextlib import redirect_stdout
from io import StringIO
import json
import lzma
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import inventory as inv
import notice_groups as groups
import notice_review as check
import source_review as review
import source_review_fixture as sources

NOTE = b"Copyright of the sample package\n"


def archive(root, package, target, case):
    """Build a local deb without installing it. Vary the contents independently of the signed record."""
    name = package.name
    folder = root / name
    control = folder / "DEBIAN"
    control.mkdir(parents=True)
    control.chmod(0o755)
    fields = [f"Package: {name}", f"Version: {package.version}", f"Architecture: {package.arch}",
              "Source: libsample (1:2.0-1)"]
    if package.linked:
        fields.append("Static-Built-Using: support (= 1)")
    actual = fields.copy()
    if case == 12:
        actual[1] = "Version: 2:2.0-1+b2"
    if case == 13:
        actual[2] = "Architecture: all"
    if case == 14:
        actual[3] = "Source: libsample (1:2.0-2)"
    if case == 15:
        actual.pop()
    actual += ["Maintainer: Test <packaging@example.invalid>", "Description: Local fixture"]
    (control / "control").write_text("\n".join(actual) + "\n")
    docs = folder / "usr/share/doc" / name
    docs.parent.mkdir(parents=True)
    if target:
        docs.symlink_to(target)
    else:
        docs.mkdir()
        if case == 11:
            (docs / "copyright").symlink_to("other")
            (docs / "other").write_bytes(NOTE)
        elif case != 9:
            (docs / "copyright").write_bytes(b"" if case == 10 else NOTE + (b"!" if case == 48 else b""))
    path = root / (name + ".deb")
    inv.capture("dpkg-deb", "--build", "-Znone", "--root-owner-group", folder, path)
    data = path.read_bytes()
    prefix = "pool/updates/main" if case == 1 else "pool/main"
    filename = f"{prefix}/libs/libsample/{name}_2.0-1+b1_{package.arch}.deb"
    if case == 18:
        filename = filename.replace("libs/", "libx/")
    if case == 19:
        filename = filename.replace("_2.", "_2:2.")
    if case == 20:
        filename = "https://example.invalid/" + filename
    fields.extend(["Filename: " + filename] * (0 if case == 16 else 2 if case == 17 else 1))
    fields.extend([f"Size: {len(data) + (case == 23)}", f"SHA256: {inv.sha(data)}"])
    return data, ("\n".join(fields) + "\n\n").encode()


def indexes(tables, arch, block, case):
    for suite in review.ARCHIVES:
        sources.index(tables, suite, {22: 41, 40: 5}.get(case, 0))
        data = b"Package: unrelated\nVersion: 1\n\n"
        if case != 21 and suite == ("trixie-security" if case == 1 else "trixie"):
            data += block
        packed = lzma.compress(data, preset=0)
        base = tables / suite
        (base / f"Packages-{arch}.xz").write_bytes(packed)
        with (base / "InRelease").open("a") as f:
            for ext, value in [("", data), (".xz", packed)]:
                f.write(f" {inv.sha(value)} {len(value)} main/binary-{arch}/Packages{ext}\n")


def prepare(root, image, tables, cache, dest, arch, case):
    image.mkdir()
    cache.mkdir()
    cli = case not in (39, 41)
    scope = "container" if cli else "disk"
    target = {3: "shared", 4: "shared", 5: "absent", 6: "shared", 7: "../other", 8: "blasto-hw",
              38: "shared", 39: "busybox-static", 44: "shared"}.get(case)
    names = [(scope, "sample", target)]
    if target == "shared":
        names += [(scope, "shared", {4: "provider", 6: "sample"}.get(case))]
    if case == 4:
        names += [(scope, "provider", None)]
    if case in (45, 46):
        chain = ["sample"] + [f"part-{i}" for i in range(1, 8 if case == 45 else 9)]
        names = [(scope, name, alias) for name, alias in zip(chain, [*chain[1:], None], strict=True)]
    if not cli:
        names += [("initramfs", "busybox-static", None), ("uefi", f"grub-efi-{arch}-bin", None)]
    local = inv.Package("blasto-hw", "1", arch, "blasto-hw", "1")
    rows = [("copied" if cli else scope, local, b"local", "1" * 64 if cli else "")]
    blocks, files = b"", {}
    for area, name, alias in names:
        linked = (("Static-Built-Using", "support", "1"),) if name == "sample" else ()
        pkg = inv.Package(name, "2:2.0-1+b1", "all" if case == 2 else arch, "libsample", "1:2.0-1", linked)
        data, block = archive(root, pkg, alias, case)
        blocks += block
        files[name] = data
        blob = cache / inv.sha(data)
        if case not in (16, 17, 18, 19, 20, 21, 22, 24, 32, 33, 37, 43, 44) or name == "shared":
            blob.write_bytes(data)
        if case == 25:
            blob.symlink_to(blob.rename(root / "other"))
        if case in (26, 34):
            blob.write_bytes(data[::-1])
        body = b"different" if case in (31, 38) and name == "sample" else NOTE
        rows.append((area, pkg, None if case == 30 else body, "" if area == scope else inv.sha(data)))
    meta = inv.tables(image, rows)
    meta.update(format=1, cpu=arch, profile="cli" if cli else "core", installed=sum(s == scope for s, *_ in rows))
    if cli:
        meta.update(docker_sha256="e" * 64, oci_sha256="c" * 64, manifest="sha256:" + "b" * 64)
    else:
        meta.update(disk_sha256="d" * 64, boot_inputs=2)
    (image / "summary.json").write_text(json.dumps(meta))
    notice = image / "notices" / (inv.sha(NOTE) + ".txt")
    if case == 27:
        notice.write_bytes(b"changed")
    if case == 28:
        notice.unlink()
    if case == 29:
        notice.symlink_to(notice.rename(root / "other"))
    if case == 35:
        dest.mkdir()
        (dest / "existing").write_text("keep")
    if case == 37:
        cache.symlink_to(cache.rename(root / "other"))
    if case == 42:
        (image / "notices" / (inv.sha(b"local") + ".txt")).write_bytes(b"changed")
    indexes(tables, arch, blocks, case)
    return files


def grouped_files(dest, summary, packages, arch, cli):
    count = len(packages)
    group = summary["groups"]
    assert (group["source_versions"], group["linked_only"]) == (2, 1)
    for label in ("source", "notice"):
        assert group[label + "_groups_sha256"] == inv.sha((dest / f"{label}-groups.tsv").read_bytes())
    image = ("cli-" if cli else "core-") + arch
    scope = "container" if cli else "disk"
    example = min((r[1], r[2]) for r in packages)
    notices = list(review.rows(dest, "notice-groups.tsv", groups.NOTICE))
    assert notices == [(inv.sha(NOTE), str(count), str(count), "1", image, image, *example)]
    sources = list(review.rows(dest, "source-groups.tsv", groups.SOURCE))
    assert sources == [
        ("support", "1", "0", "1", "0", image, image, scope, "sample", "Static-Built-Using"),
        ("libsample", "1:2.0-1", str(count), "0", "1", image, image, *example, "source"),
    ]


def grouped_records(arch, case):
    """Probe grouping across inventories separately from the archive checks."""
    b = review.BinaryReview()
    core, desktop = "core-" + arch, "desktop-" + arch
    package = inv.Package("sample", "1", "all", "source", "1")
    second = package
    if case == 59:
        second = inv.Package("other", "1", arch, "library", "2", (("Built-Using", "source", "1"),))
    if case == 60:
        package = inv.Package("sample", "1", arch, "source", "1",
                              tuple((field, "extra", "3") for field in inv.LINK_FIELDS))
    if case == 61:
        second = inv.Package("sample", "2", "all", "source", "2")
    if case == 62:
        second = inv.Package("other", "1", arch, "source", "1")
    pairs = [(core, package, NOTE)]
    if case != 60:
        pairs.append((desktop, second, b"Different" if case == 62 else NOTE))
    for label, item, text in reversed(pairs):
        key = (label, "disk", item.name)
        b.entries[key] = arch, item, ""
        b.notices[key] = None, inv.sha(text)
    count = 1 if case in (58, 62) else 2
    checked = {"indexed": count, "binary_records": {"indexed": len(pairs)}}
    try:
        notices, sources, indirect = groups.summarize(b, checked, 2 if case == 62 else 1)
    except ValueError as exc:
        if case != 63 or "Incomplete source groups" not in str(exc):
            raise
        return 0
    n = [row.split("\t") for row in notices.decode().splitlines()[1:]]
    s = [row.split("\t") for row in sources.decode().splitlines()[1:]]
    assert len(s) == count and indirect == (case == 60)
    if case == 58:
        assert n == [[inv.sha(NOTE), "2", "1", "1", core + "," + desktop, core, "disk", "sample"]]
    if case == 59:
        assert n[0][1:4] == ["2", "2", "2"]
        assert s[1] == ["source", "1", "1", "1", "1", core + "," + desktop, core, "disk", "sample", "source"]
    if case == 60:
        assert s[0] == ["extra", "3", "0", "1", "0", core, core, "disk", "sample", "Built-Using"]
    if case == 61:
        assert [row[:3] for row in s] == [["source", "1", "1"], ["source", "2", "1"]]
    if case == 62:
        assert len(n) == 2 and n == sorted(n) and s[0][:5] == ["source", "1", "2", "0", "2"]
    return sum(int(row[1]) for row in n)


def measure(arch, case):
    if case >= 58:
        return grouped_records(arch, case)
    group = case >= 49
    if group:
        case = (0, 3, 41, 45, 32, 38, 35, 28, 40)[case - 49]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        image, tables, cache = root / "inventory", root / "indexes", root / "cache"
        dest = cache / "report" if case == 36 else root / "report"
        files = prepare(root, image, tables, cache, dest, arch, case)
        sample = files["sample"]
        blob = cache / inv.sha(sample)
        fetch = case in (16, 17, 18, 19, 20, 21, 22, 32, 33, 34, 37, 43, 44)

        def transfer(url, path, limit):
            assert case in (32, 33, 44) and limit == len(sample)
            assert url == f"https://deb.debian.org/debian/pool/main/libs/libsample/sample_2.0-1+b1_{arch}.deb"
            path.write_bytes(sample[::-1] if case == 33 else sample)

        # Scale the byte limit for the two one-byte boundary cases.
        limit = len(NOTE) if case in (47, 48) else check.LIMIT
        with patch.object(check, "LIMIT", limit), \
                patch.object(check, "inspect", wraps=check.inspect) as reader, \
                patch.object(review, "verify", side_effect=lambda path, _: path.read_text()) as verify, \
                patch.object(review, "download", side_effect=transfer) as download, redirect_stdout(StringIO()):
            try:
                summary = check.build([image], None if case == 43 else tables, dest, cache, fetch, group=group)
            except ValueError as error:
                if case in (6, 46):
                    assert "Cyclic or long documentation link" in str(error)
                if case in (10, 11, 48):
                    assert "Invalid copyright file" in str(error)
                if case in (31, 38):
                    assert "Copyright differs" in str(error)
                if case in (5, 8, 39):
                    assert "Unresolved doc link" in str(error)
                if 16 <= case <= 30 or case in (33, 34, 35, 36, 37, 40, 42, 43):
                    reader.assert_not_called()
                if case == 35:
                    assert (dest / "existing").read_text() == "keep"
                else:
                    assert not dest.exists()
                if case == 34:
                    assert blob.read_bytes() == sample[::-1]
                if case == 33:
                    assert not blob.exists()
                assert download.call_count == (case == 33)
                return 0
            assert verify.call_count == 3
            assert download.call_count == (case in (32, 44))
            if case == 32:
                second = root / "repeat"
                assert check.build([image], tables, second, cache, False, group=group) == summary
                assert verify.call_count == 6 and download.call_count == 1
                assert sorted(f.name for f in second.iterdir()) == sorted(f.name for f in dest.iterdir())
                for name in (f.name for f in dest.iterdir()):
                    assert (second / name).read_bytes() == (dest / name).read_bytes()
        assert json.loads((dest / "summary.json").read_text()) == summary
        assert summary["distinct_notices"] == 1 and summary["local_records"] == 1
        assert summary["archives"] == len(files) and summary["archive_bytes"] == sum(map(len, files.values()))
        data = (dest / "archive-notices.tsv").read_bytes()
        assert inv.sha(data) == summary["table_sha256"]
        table = list(review.rows(dest, "archive-notices.tsv", check.HEADER))
        assert sorted(r[2] for r in table) == sorted(files)
        for row in table:
            body = files[row[2]]
            assert row[3] == "2:2.0-1+b1" and row[4] == ("all" if case == 2 else arch)
            assert row[5:7] == (inv.sha(body), str(len(body))) and row[8] == inv.sha(NOTE)
            chain = list(files) if "shared" in files or "part-1" in files else [row[2]]
            assert row[7] == ",".join(chain[chain.index(row[2]):])
        assert summary["shared"] == sum("," in row[7] for row in table)
        assert summary["direct"] + summary["shared"] == len(table)
        names = {"archive-notices.tsv", "summary.json"}
        if group:
            grouped_files(dest, summary, table, arch, case != 41)
            names.update(("source-groups.tsv", "notice-groups.tsv"))
        else:
            assert "groups" not in summary
        assert {p.name for p in dest.iterdir()} == names
        return len(table)
