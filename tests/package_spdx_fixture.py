"""Measure the SPDX exporter against fresh package tables and separate notice files."""
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

import inventory as inv
import package_spdx as spdx


NOTE = b"Sample package notice. Do not include this text in the report.\n"
OTHER = b"Another copyright notice.\n"
SCRIPT = Path(spdx.__file__).resolve()


def fixture(folder, arch, case):
    folder.mkdir()
    cli = case in (2, 36, 37, 38, 39)
    other = "arm64" if arch == "amd64" else "amd64"
    linked = [("Built-Using", "helper", "3.1-1"), ("Static-Built-Using", "libexample", "5-2")]
    if case == 7:
        linked[1] = ("Static-Built-Using", "helper", "3.1-1")
    if case == 35:
        linked.append(linked[0])
    if case == 43:
        linked[0] = ("Depends", "helper", "3.1-1")
    src, version = {
        4: ("libexample", "1:6.2-1"),
        5: ("suite", "1:4.0~rc1-1"),
        42: ("suite", "bad version"),
    }.get(case, ("shared", "1"))
    primary = "container" if cli or case == 18 else "disk"
    cpu = "all" if case == 6 else other if case == 19 else arch
    program = inv.Package("sample", "1:4.0~rc1-1+b1", cpu, "suite", "1:4.0~rc1-1", tuple(linked))
    data = inv.Package("sample-data", "1", "all", src, version)
    name = "other-name" if case == 30 else "blasto-hw"
    tools = inv.Package(name, "2-1", arch, name, "2-2" if case == 31 else "2-1")
    rows = [(primary, program, NOTE, "a" * 64 if case == 28 else ""),
            (primary, data, NOTE if case == 3 else OTHER, ""),
            ("copied" if cli else "disk", tools, NOTE, "b" * 64 if cli and case != 36 else "")]
    if case == 20:
        rows.append(("disk", inv.Package("sample", "1", "all", "shared", "1"), OTHER, ""))
    if case == 21:
        rows.append(rows[0])
    if not cli:
        loader = "grub-efi-" + (other if case == 29 else arch) + "-bin"
        init = "extra" if case == 26 else "busybox-static"
        rows += [("uefi", inv.Package(loader, "1", arch, "grub2", "1"), NOTE, "c" * 64),
                 ("initramfs", inv.Package(init, "1", arch, "busybox", "1"), NOTE,
                  "" if case == 27 else "d" * 64)]
    summary = inv.tables(folder, rows)
    summary.update(format=1, profile="cli" if cli else "desktop" if case == 1 else "core",
                   cpu=arch, installed=sum(scope in ("disk", "container") for scope, *_ in rows))
    if cli:
        summary.update(manifest="sha256:" + "1" * 64, docker_sha256="2" * 64, oci_sha256="3" * 64)
    else:
        summary.update(disk_sha256="4" * 64, boot_inputs=2)
    overrides = {
        13: {"missing_notices": ["disk/sample/" + arch]}, 14: {"unique_notices": 0},
        16: {"disk_sha256": "XYZ"}, 17: {"cpu": ""}, 22: {"installed": 100},
        24: {"format": True}, 25: {"qualification": "approved"}, 37: {"manifest": "1" * 64},
        38: {"oci_sha256": "x" * 64}, 39: {"docker_sha256": ""},
    }
    summary.update(overrides.get(case, {}))
    text = json.dumps(summary)
    if case == 23:
        text = '{"format":1,' + text[1:]
    (folder / "summary.json").write_text("{" if case == 46 else text)
    notice = folder / "notices" / (inv.sha(NOTE) + ".txt")
    binaries = folder / "binary-packages.tsv"
    links = folder / "linked-sources.tsv"
    if case in (10, 44):
        notice.write_bytes(b"" if case == 44 else OTHER)
    if case in (11, 48):
        notice.unlink()
    if case in (12, 40):
        path = notice if case == 12 else binaries
        path.symlink_to(path.rename(folder / "outside"))
    if case == 15:
        binaries.write_text(binaries.read_text().replace(inv.sha(NOTE), "../unexpected"))
    if case == 32:
        sources = folder / "source-packages.tsv"
        sources.write_text("\n".join(sources.read_text().splitlines()[:-1]) + "\n")
    if case == 33:
        links.write_text(links.read_text().replace("\tsample\t", "\tunknown\t"))
    if case == 34:
        links.write_text(links.read_text().splitlines()[0] + "\n")
    return rows, summary, cli


def verify(report, rows, summary, cli, folder):
    assert report["spdxVersion"] == "SPDX-2.3" and report["dataLicense"] == "CC0-1.0"
    assert report["SPDXID"] == "SPDXRef-DOCUMENT"
    assert report["documentNamespace"].startswith("urn:uuid:") and UUID(report["documentNamespace"]).version == 4
    assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", report["creationInfo"]["created"])
    serialized = json.dumps(report)
    assert str(folder) not in serialized and NOTE.decode().strip() not in serialized
    assert all(word in report["name"] for word in (summary["profile"], summary["cpu"]))
    items = {entry["SPDXID"]: entry for entry in report["packages"]}
    assert len(items) == len(report["packages"]) == 1 + len(rows) + summary["sources"]
    for key, entry in items.items():
        assert re.fullmatch(r"SPDXRef-[A-Za-z0-9.-]+", key)
        assert entry["filesAnalyzed"] is False and "packageVerificationCode" not in entry
        for field in ("copyrightText", "licenseDeclared", "licenseConcluded", "downloadLocation"):
            assert entry[field] == "NOASSERTION"
    root = "SPDXRef-Image"
    item = items[root]
    assert item["primaryPackagePurpose"] == ("CONTAINER" if cli else "OPERATING-SYSTEM")
    assert item["checksums"] == [{"algorithm": "SHA256", "checksumValue": ("2" if cli else "4") * 64}]
    if cli:
        assert summary["manifest"] in item["sourceInfo"] and summary["oci_sha256"] in item["sourceInfo"]
    sources = {(p["name"], p["versionInfo"]): k for k, p in items.items() if p.get("primaryPackagePurpose") == "SOURCE"}
    assert len(sources) == summary["sources"]
    links = [(x["spdxElementId"], x["relationshipType"], x["relatedSpdxElement"], x.get("comment", ""))
             for x in report["relationships"]]
    assert len(links) == len(set(links)) == 1 + 2 * len(rows) + summary["additional_source_references"]
    assert ("SPDXRef-DOCUMENT", "DESCRIBES", root, "") in links
    for scope, binary, body, digest in rows:
        key, = (k for k, p in items.items() if p["name"] == binary.name and p.get("primaryPackagePurpose") != "SOURCE")
        entry = items[key]
        assert entry["versionInfo"] == binary.version
        assert f"Scope {scope}." in entry["sourceInfo"] and f"architecture {binary.arch}." in entry["sourceInfo"]
        assert f"notices/{inv.sha(body)}.txt" in entry["sourceInfo"]
        if digest:
            assert entry["checksums"] == [{"algorithm": "SHA256", "checksumValue": digest}]
        else:
            assert "checksums" not in entry
        if scope in ("disk", "container"):
            assert (root, "CONTAINS", key, "") in links
        elif scope == "copied":
            assert any(edge[:3] == (key, "BUILD_DEPENDENCY_OF", root) for edge in links)
        else:
            assert any(edge[:3] == ("SPDXRef-DOCUMENT", "DESCRIBES", key) and scope in edge[3] for edge in links)
        assert (key, "GENERATED_FROM", sources[binary.source, binary.source_version], "") in links
        for field, source, version in binary.linked:
            assert (sources[source, version], "BUILD_DEPENDENCY_OF", key, field) in links


def measure(arch, case):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve() / "inventory"
        rows, summary, cli = fixture(folder, arch, case)
        if case == 41:
            alias = folder.parent / "alias"
            alias.symlink_to(folder, target_is_directory=True)
            folder = alias
        if case in (47, 48):
            run = subprocess.run([sys.executable, "-IB", SCRIPT, folder], capture_output=True, timeout=30)
            if run.returncode:
                assert not run.stdout and run.stderr.startswith(b"Cannot export package inventory.")
                return 0
            assert not run.stderr
            report = json.loads(run.stdout)
        else:
            def read(*args):
                content = original(*args)
                if case == 45:
                    (folder / "summary.json").write_text("{}")
                return content

            original = spdx.verified_notice
            with patch.object(spdx, "verified_notice", side_effect=read):
                try:
                    report = spdx.document(folder)
                except (ValueError, OSError):
                    return 0
            if case in (8, 9):
                if case == 9:
                    for name in ("binary-packages.tsv", "linked-sources.tsv"):
                        path = folder / name
                        header, *data = path.read_text().splitlines()
                        path.write_text("\n".join([header, *reversed(data)]) + "\n")
                second = spdx.document(folder)
                assert report["documentNamespace"] != second["documentNamespace"]
                assert report["packages"] == second["packages"] and report["relationships"] == second["relationships"]
        verify(report, rows, summary, cli, folder)
        return 1
