"""Exercise signed-index version decisions with synthetic Debian metadata and real dpkg."""
from collections import Counter
from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import binary_review_fixture as binary
import source_review as review
import source_review_fixture as sources

BASE = "2.0-1+b1"
HIGH = "2.0-2"
SAME_ORDER = "2.0-1+b01"


def index(root, cpu, suite, case, second):
    other = "amd64" if cpu == "arm64" else "arm64"
    arch = "all" if case in (25, 26) else cpu
    data = binary.block("other", cpu, "1", "a", 0)
    if suite == "trixie":
        if case not in (7, 8, 9, 10, 11):
            data += binary.block("sample", arch, BASE, "a", 7 if case == 23 else 0)
        data += binary.block("busybox-static", cpu, "1", "b", 0)
        data += binary.block(f"grub-efi-{cpu}-bin", cpu, "1", "c", 0)
    elif suite == "trixie-updates":
        if case in (6, 16, 35):
            data += binary.block("sample", cpu, HIGH, "d", 0)
        if case in (21, 29):
            data += binary.block("sample", cpu, "1", "a", 0)
        if case == 4:
            data += binary.block("sample", cpu, "2.0-10", "d", 0)
        if case == 36:
            data += binary.block("sample", cpu, "2.0-02", "c", 0)
    elif case != 9 and not (case == 25 and second):
        version = {0: "1.99", 1: "2.0-1+b2", 2: "1:1", 3: BASE + "~rc1", 8: "1.99",
                   10: SAME_ORDER, 11: BASE, 12: SAME_ORDER, 13: BASE, 19: "2::1",
                   33: "1-", 35: "2.0-02"}.get(case, HIGH)
        if case in (11, 13, 14):
            arch = "all"
        if case == 32:
            arch = other
        checksum = "e" if case == 16 or (case == 26 and second) else "d"
        if case in (21, 29):
            data += binary.block("sample", arch, "1" if case == 21 else "01", "f", 0)
        if case in (22, 31):
            data += binary.block("busybox-static", cpu, "2", "d", 0)
        else:
            block = binary.block("sample", arch, version, checksum, {17: 17, 18: 16, 37: 17, 38: 7}.get(case, 0))
            data += block * (2 if case == 15 else 1)
    binary.write_index(cpu, root / suite, data, 37 if case == 34 else 0)


def measure(cpu, case):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        tables, dest = root / "indexes", root / "review"
        targets = [cpu]
        if case in (25, 26):
            targets.append("amd64" if cpu == "arm64" else "arm64")
        images = [root / target for target in targets]
        for target, image in zip(targets, images, strict=True):
            kind = {22: 25, 24: 4, 25: 2, 26: 2}.get(case, 0)
            binary.inventory(image, target, kind)
        if case in (30, 39):
            images.append(root / "cli")
            binary.inventory(images[-1], cpu, 4)
        if case in (20, 39):
            f = images[-1] / "binary-packages.tsv"
            f.write_text(f.read_text().replace(BASE, HIGH if case == 39 else "2::1"))
        for suite in review.ARCHIVES:
            sources.index(tables, suite, 41 if case == 27 else 0)
            for i, target in enumerate(targets):
                index(tables, target, suite, case, i > 0)
        enabled = case not in (28, 37)
        with patch.object(review, "download", side_effect=AssertionError("Unexpected network")), \
                patch.object(review, "verify", side_effect=lambda path, _: path.read_text()) as verifier, \
                redirect_stdout(StringIO()):
            try:
                result = review.build(images, tables, dest, check_versions=enabled, with_binaries=not enabled)
            except ValueError:
                assert not dest.exists()
                return 0
        assert verifier.call_count == 3 and result == json.loads((dest / "summary.json").read_text())
        path = dest / "binary-versions.tsv"
        records = result["binary_records"]
        code = review.exit_code(result)
        if not enabled:
            assert code == 0 and "version_check" not in records and not path.exists()
            return 6
        with path.open() as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        with (dest / "binary-matches.tsv").open() as f:
            exact = list(csv.DictReader(f, delimiter="\t"))
        for row, match in zip(rows, exact, strict=True):
            assert all(row[k] == match[k] for k in ("image", "scope", "package", "version", "architecture"))
            if row["status"] in ("absent", "local"):
                assert not any(list(row.values())[6:])
            if row["status"] == "same":
                assert match["status"] == "indexed" and row["version"] == row["highest_version"]
                assert row["architecture"] == row["highest_architecture"]
                assert all(row[k] == match[k] for k in ("suites", "sha256", "bytes", "source", "source_version"))
        counts = Counter(r["status"] for r in rows)
        assert counts == Counter(records["version_check"]) and counts["local"] == len(images)
        assert counts["local"] == sum(r["package"] == "blasto-hw" for r in rows)
        assert records["indexed"] == sum(r["status"] == "indexed" for r in exact)
        assert records["unresolved"] == sum(r["status"] == "unresolved" for r in exact)
        assert code == (3 if case in (7, 8, 9, 10, 11, 27) else 4 if counts["higher"] else 0)
        image = ("cli-" if case == 24 else "core-") + cpu
        name = "busybox-static" if case == 31 else "sample"
        selected, = (r for r in rows if r["image"] == image and r["package"] == name)
        if case == 4:
            assert selected["highest_version"] == "2.0-10" and selected["suites"] == "trixie-updates"
        if case == 6:
            assert selected["suites"] == "trixie-updates,trixie-security"
        if case == 14:
            assert selected["highest_architecture"] == "all"
        if case in (25, 30, 39):
            other, = (r for r in rows if r["image"] != image and r["package"] == name)
            assert other["status"] == ("higher" if case == 30 else "same")
        if case == 38:
            assert selected["source"] == "unrelated" and selected["sha256"] == "d" * 64
            assert any(r["package"] == name and r["source"] == "libsample" for r in exact)
        return {"same": 1, "higher": 2, "lower": 3, "absent": 4, "equivalent": 5}[selected["status"]]
