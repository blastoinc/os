"""Check signed-index matching and inventory decisions with tiny local Debian records."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import lzma
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import inventory as inv
import source_review as review
import source_review_fixture as sources


def inventory(dest, arch, case):
    dest.mkdir()
    cli = case in (4, 46)
    link = (("Built-Using" if case == 50 else "Static-Built-Using", "support", "1"),)
    pkg = inv.Package("sample", "2.0-1+b1", "all" if case in (2, 29, 30, 31) else arch,
                      "libsample", "1:2.0-1", link)
    local = inv.Package("blasto-hw", "0.6.1-1", arch, "blasto-hw", "0.6.1-1")

    def boot(name):
        return inv.Package(name, "1", arch, "libsample", "1:2.0-1")

    rows = [("container" if cli else "disk", pkg, b"sample", "0" * 64 if case == 33 else "")]
    if case != 26:
        rows.append(("copied" if cli else "disk", local, b"local", "5" * 64 if cli and case != 46 else ""))
    if not cli:
        rows.extend([("initramfs", boot("busybox-static"), b"boot", "b" * 64 if case != 24 else ""),
                     ("uefi", boot(f"grub-efi-{arch}-bin"), b"boot", ("d" if case == 25 else "c") * 64)])
    meta = inv.tables(dest, rows)
    meta.update(cpu=arch, profile="cli" if cli else "core", format=1, installed=len(rows) - (1 if cli else 2))
    if cli:
        meta.update(docker_sha256="e" * 64, oci_sha256="c" * 64, manifest="sha256:" + "b" * 64)
    else:
        meta.update(disk_sha256="d" * 64, boot_inputs=2)
    binary = dest / "binary-packages.tsv"
    text = binary.read_text()
    if case == 22:
        text = text.replace("initramfs\tbusybox-static", "initramfs\tother")
    if case == 23:
        text = text.replace("b" * 64, "b" * 63)
    if case == 27:
        text = text.replace("disk\tblasto-hw\t", "disk\tunexpected\t")
    if case == 28:
        text = text.replace("disk\tblasto-hw\t0.6.1-1", "disk\tblasto-hw\t0.6.2-1")
    if case == 48:
        text = text.replace("blasto-hw\t0.6.1-1\t" + arch + "\t", "blasto-hw\t0.6.1-1\tall\t")
    if case == 35:
        text += text.splitlines()[1].replace("\t" + arch + "\t", "\tall\t") + "\n"
        meta["installed"] += 1
    if case == 36:
        file = dest / "linked-sources.tsv"
        file.write_text(file.read_text() + file.read_text().splitlines()[1] + "\n")
        meta["additional_source_references"] += 1
    binary.write_text(text)
    (dest / "summary.json").write_text(json.dumps(meta))


def block(name, arch, version, checksum, case):
    lines = [f"Package: {name}", f"Version: {version}", f"Architecture: {arch}", "Source: libsample (1:2.0-1)",
             "Size: 128", "SHA256: " + checksum * 64]
    if name == "sample":
        lines.append("Static-Built-Using: support (= 1)")
        if case == 5:
            lines[1] = "Version: 2.0-2"
        elif case == 6:
            lines[2] = "Architecture: all"
        elif case == 7:
            lines[3] = "Source: unrelated (1:2.0-1)"
        elif case == 8:
            lines[3] = "Source: libsample"
        elif case == 9:
            lines.pop()
        elif case in (10, 50):
            lines[-1] = "Built-Using: support (= 1)"
        elif case == 11:
            lines[-1] = "Static-Built-Using: support (= 2)"
        elif case == 12:
            lines[-1] = "Static-Built-Using: support (>= 1)"
        elif case in (13, 14, 15):
            lines.append(lines[{13: 1, 14: 4, 15: 5}[case]])
        elif case == 16:
            lines[5] = "SHA256: " + "x" * 64
        elif case == 17:
            lines[4] = "Size: 0"
        elif case == 18:
            lines[4] = f"Size: {16 * 1024**3 + 1}"
        elif case == 19:
            lines[4] = f"Size: {16 * 1024**3}"
        elif case == 20:
            lines[0], lines[1] = lines[1], lines[0]
        elif case == 45:
            lines[-1] = "Static-Built-Using: support (= 1),\n other (= 2)"
    return ("\n".join(lines) + "\n\n").encode()


def binary_index(arch, tables, suite, case, second):
    root = tables / suite
    architecture = "all" if case in (2, 29, 30, 31) else arch
    conflicting = (case == 31 and second) or (case == 21 and suite == "trixie-security")
    sample = block("sample", architecture, "2.0-1+b1", "d" if conflicting else "a", case)
    data = block("other", arch, "1", "a", case)
    primary = "trixie-security" if case == 1 else "trixie"
    if suite == primary:
        if case != 30 or not second:
            data += sample
        data += block("busybox-static", arch, "1", "b", case)
        data += block(f"grub-efi-{arch}-bin", arch, "1", "c", case)
        if case == 34:
            data += sample
    if case in (3, 21) and suite == "trixie-security":
        data += sample
    if case == 47:
        data = data[:-1]
    write_index(arch, root, data, case)


def write_index(arch, root, data, case):
    packed = lzma.compress(data, preset=0)
    path = f"main/binary-{arch}/Packages"
    lines = []
    for ext, value in (("", data), (".xz", packed)):
        checksum = sha256(value).hexdigest()
        size = len(value)
        if (case == 37 and ext == ".xz") or (case == 38 and not ext):
            checksum = "0" * 64
        if case in (39, 49) and not ext:
            size += -1 if case == 39 else 1
        lines.append(f" {checksum} {size} {path}{ext}\n")
    if case == 40:
        lines.pop()
    if case == 41:
        lines.append(lines[-1])
    with (root / "InRelease").open("a") as f:
        f.writelines(lines)
    target = root / f"Packages-{arch}.xz"
    if case != 42:
        target.write_bytes(packed)
    if case == 43:
        target.symlink_to(target.rename(root / "alternate"))


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        tables, dest = work / "indexes", work / "result"
        targets = [arch]
        if case in (29, 30, 31):
            targets.append("arm64" if arch == "amd64" else "amd64")
        images = [work / target for target in targets]
        for target, folder in zip(targets, images, strict=True):
            inventory(folder, target, case)
        for suite in review.ARCHIVES:
            sources.index(tables, suite, 41 if case == 32 else 0)
            for i, target in enumerate(targets):
                binary_index(target, tables, suite, case, i == 1)
        with patch.object(review, "download", side_effect=AssertionError("Unexpected network")), \
                patch.object(review, "verify", side_effect=lambda path, _: path.read_text()) as verifier, \
                redirect_stdout(StringIO()):
            try:
                result = review.build(images, tables, dest, with_binaries=case != 44)
            except ValueError:
                assert not dest.exists()
                return 0
        assert verifier.call_count == 3 and json.loads((dest / "summary.json").read_text()) == result
        output = dest / "binary-matches.tsv"
        if case == 44:
            assert "binary_records" not in result and not output.exists()
            return 3
        rows = output.read_text().splitlines()[1:]
        report = result["binary_records"]
        assert len(rows) == sum(report[key] for key in ("indexed", "unresolved", "local"))
        assert len(rows) == (2 if case == 4 else 4) * len(targets)
        assert report["local"] == len(targets)
        assert sum("\tindexed\t" in line for line in rows) == report["indexed"]
        for line in rows:
            fields = line.split("\t")
            assert len(fields) == 11
            if fields[7] != "indexed":
                assert fields[8:] == ["", "", ""]
                continue
            assert fields[5:7] == ["libsample", "1:2.0-1"] and fields[8]
            assert fields[9] == {"disk": "a", "container": "a", "initramfs": "b", "uefi": "c"}[fields[1]] * 64
            assert fields[10] == (str(16 * 1024**3) if case == 19 and fields[2] == "sample" else "128")
        assert sum("\tblasto-hw\t0.6.1-1\tlocal\t\t\t" in line for line in rows) == len(targets)
        if case == 1:
            assert any("\tindexed\ttrixie-security\t" in line for line in rows)
        if case == 3:
            assert any("\tindexed\ttrixie,trixie-security\t" in line for line in rows)
        if case == 29:
            assert report["distinct_indexed"] == 5 and report["indexed"] == 6
        if report["unresolved"]:
            assert report["unresolved"] == 1 and sum("\tunresolved\t" in line for line in rows) == 1
        if review.exit_code(result) == 3:
            assert report["unresolved"] or result["unresolved"]
            return 2
        assert review.exit_code(result) == 0 and not report["unresolved"] and not result["unresolved"]
        return 1
