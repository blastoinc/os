"""Measure literal mentions, the inventory hash checks and the optional combined report."""
import csv
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

import common_licenses_fixture as sample
from common_licenses_fixture import ALIAS, NAME, TEXT, check, inv
import license_references as ref


ROOT = ref.DIRECTORY + b"/"
FILE = ROOT + NAME.encode()
LINK = ROOT + ALIAS.encode()
SHA = inv.sha(TEXT)
NAMES = {NAME: ("", SHA), ALIAS: (NAME, SHA), "GFDL": ("GFDL-1.3", SHA),
         "GFDL-1.3": ("", SHA), "A" * 96: ("", SHA), "A+B_1.2": ("", SHA), "sample.": ("", SHA)}
RESULTS = {"file": 2, "alias": 3, "unlisted": 4, "directory": 5, "inspect": 6}


def example(case):
    return (
        FILE, LINK, ROOT + b"GFDL-3", ROOT + b"MIT", b"/use/share/common-licenses/MIT",
        ROOT + b"{MPL-1.1,GPL-2,LGPL-2.1}", ref.DIRECTORY, ROOT + b" .", b"License: MIT\n",
        FILE.upper(), FILE + b", " + LINK + b"; " + ROOT + b"Other", FILE + b".\n",
        "‘".encode() + FILE + "’".encode(), b"<" + FILE + b">", FILE[1:], b"/mnt" + FILE,
        ref.DIRECTORY + b"-old/File", FILE + b"/extra", ROOT + b"/License", ROOT + b"../License",
        FILE + b"#note", FILE + "é".encode(), ROOT + b"A" * 96, ROOT + b"A" * 97,
        b"\xff\n\xfe\t" + FILE, ROOT + b"A+B_1.2", ROOT + b"sample.", FILE + b"...",
        FILE.lower(), FILE + b" " + FILE + b"\r\n" + FILE, b"common-licenses", FILE + b"*",
        b"# " + LINK, ROOT + b"-name", FILE + b"\0bad", b"not" + FILE + b" " + LINK,
        ROOT + b"GFDL-1.4", "é\n\n".encode() + b"`" + LINK + b"'",
    )[case]


def check_position(body, row):
    line, pos, status, name, target, digest = row
    assert line == 1 + body[:pos].count(b"\n") and body[pos:pos + 15].lower() == b"common-licenses"
    if status in ("file", "alias"):
        assert NAMES[name] == (target, digest) and bool(target) == (status == "alias")
        assert body.startswith(b"common-licenses/" + name.encode(), pos)
    else:
        assert not target and not digest
        assert bool(name) == (status == "unlisted")
        if name:
            assert name not in NAMES and body.startswith(b"common-licenses/" + name.encode(), pos)


def classify(case):
    body = example(case)
    rows = list(ref.scan(body, NAMES))
    assert [row[1] for row in rows] == [m.start() for m in re.finditer(b"common-licenses", body.lower())]
    for row in rows:
        check_position(body, row)
    if len(rows) > 1:
        assert [row[2] for row in rows] == {
            10: ["file", "alias", "unlisted"], 29: ["file"] * 3, 35: ["inspect", "alias"],
        }[case]
        return 7
    return RESULTS[rows[0][2]] if rows else 1


def notice(folder, body, case):
    docs = folder / "notices"
    docs.mkdir(parents=True, exist_ok=True)
    digest = inv.sha(body)
    path = docs / (digest + ".txt")
    if case != 42:
        path.write_bytes(body[::-1] if case in (41, 54, 57, 58) else body)
    if case == 40:
        path.symlink_to(path.rename(folder / "saved"))
    if case == 44:
        docs.symlink_to(docs.rename(folder / "moved"))
    return "bad" if case == 43 else digest


def check_table(dest, summary, records):
    data = (dest / "license-references.tsv").read_bytes()
    assert summary["table_sha256"] == inv.sha(data) and summary["records_checked"] == records
    lines = data.decode("ascii").splitlines()
    assert lines[0] == ref.HEADER
    rows = list(csv.DictReader(lines, delimiter="\t"))
    assert summary["occurrences"] == len(rows)
    states = [r["status"] for r in rows]
    assert summary["by_status"] == {k: states.count(k) for k in set(states)}
    return rows


def report(tmp, cpu, case):
    bins = check.review.BinaryReview()
    first, second = "core-" + cpu, "desktop-" + cpu
    books = {first: NAMES}
    body = {46: b"", 50: b"Other terms"}.get(case, b"Title\n\n" + LINK + b".")

    def add(label, name, subdir, variant):
        parent = tmp / subdir
        key = label, "disk", name
        pkg = inv.Package(name, "1", cpu, name, "1")
        bins.entries[key] = cpu, pkg, ""
        bins.notices[key] = parent, notice(parent, body, variant)

    if case != 49:
        add(first, "blasto-hw" if case == 51 else "sample", "a", 0 if case in (57, 58) else case)
    if case in (38, 58):
        books[second] = {NAME: ("", SHA)}
        add(second, "sample", "b", case)
    if case == 39:
        add(first, "other", "a", 0)
    if case == 57:
        add(first, "blasto-hw", "b", case)
    if case == 47:
        books.clear()
    if case == 48:
        bins.notices.clear()
    dest = tmp / "report"
    dest.mkdir()
    if case == 59:
        (dest / "license-references.tsv").write_bytes(b"saved")
    with patch.object(ref.notice_review, "LIMIT", len(body) - 1 if case == 45 else 4096):
        try:
            summary = ref.write(dest, bins, books)
        except FileExistsError:
            assert case == 59 and (dest / "license-references.tsv").read_bytes() == b"saved"
            return 0
        except ValueError:
            return 0
    rows = check_table(dest, summary, len(bins.entries))
    if not rows:
        assert case == 50
        return 1
    assert [(r["image"], r["scope"], r["package"]) for r in rows] == sorted(bins.entries)
    for r in rows:
        assert r["version"] == "1" and r["architecture"] == cpu and r["copyright_sha256"] == inv.sha(body)
        if r["image"] == first:
            check_position(body, (int(r["line"]), int(r["byte"]), r["status"], r["filename"],
                                  r["alias_of"], r["text_sha256"]))
    if len(rows) > 1:
        assert [r["status"] for r in rows] == ["alias", "unlisted" if case == 38 else "alias"]
        if case == 38:
            assert rows[1]["filename"] == ALIAS and not rows[1]["text_sha256"] and not rows[1]["alias_of"]
        return 7
    return RESULTS[rows[0]["status"]]


def combined(tmp, cpu, case):
    disk = case == 56
    label, scope = ("core-" + cpu, "disk") if disk else ("cli-" + cpu, "container")
    folder, dest = tmp / "inventory", tmp / "report"
    files = folder / "common-licenses"
    files.mkdir(parents=True)
    for name in (NAME, ALIAS):
        (files / name).write_bytes(TEXT)
    note = notice(folder, ROOT + b"Other" if case == 55 else LINK, case)
    cache, sha, length = sample.package(tmp, cpu, 0)
    media = [sample.disc(tmp, cpu, 19)] if disk else []

    def matched(sources, indexes, work, bins):
        pkg = inv.Package("base-files", "1", cpu, "base-files", "1")
        key = (label, scope, pkg.name)
        bins.entries[key] = cpu, pkg, ""
        bins.notices[key] = folder, "bad" if case == 52 else note
        bins.archives[pkg.name, pkg.version, pkg.arch] = pkg, sha, length
        return {"images": {label: {}}, "indexes": {}, "unresolved": 0, "binary_records": {"unresolved": 0}}

    with patch.object(check.review, "collect", side_effect=matched), \
            patch.object(check.preview, "extract", side_effect=lambda path, *a, **kw: path):
        try:
            summary = check.build([folder], tmp / "indexes", cache, media, dest, references=case != 52)
        except ValueError:
            assert not dest.exists()
            return 0
    assert json.loads((dest / "summary.json").read_bytes()) == summary
    assert summary["records"] == 2 and summary["qualification"] == "review required"
    if case == 52:
        assert "references" not in summary and not (dest / "license-references.tsv").exists()
    else:
        row, = check_table(dest, summary["references"], 1)
        assert row["copyright_sha256"] == note and row["scope"] == scope and row["image"] == label
        if case == 55:
            assert row["status"] == "unlisted" and row["filename"] == "Other" and not row["text_sha256"]
        else:
            assert row["status"] == "alias" and row["alias_of"] == NAME and row["text_sha256"] == SHA
    return 8


def measure(arch, case):
    if case < 38:
        return classify(case)
    with TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        if 52 <= case <= 56:
            return combined(work, arch, case)
        return report(work, arch, case)
