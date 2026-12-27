"""Pair trusted private installer media with a CPU, edition and installed package inventory."""
from contextlib import contextmanager
from pathlib import Path
import re
import shutil
import tempfile

import inventory as inv
from inventory import require
import preview
import source_review as review


@contextmanager
def opened(path, sha, label, packages, *, expected_loader=None, windows=False):
    edition, cpu = label.split("-")
    require(path.resolve() == path, "Provide a regular, local ISO")
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp).resolve()
        source = review.ordinary(path, 8 * 1024 ** 3)
        copy = scratch / "checked.iso"
        shutil.copyfile(source, copy)
        require(preview.digest(copy) == sha, "ISO checksum mismatch")
        image = preview.extract(copy, cpu, edition, scratch, windows=windows, expected_loader=expected_loader)
        (scratch / "status").write_bytes(preview.read(image, "/var/lib/dpkg/status"))
        require(inv.records(scratch, cpu) == sorted(packages), "ISO differs from the inventoried package set")
        yield image, scratch / "media"


def media(inputs, args):
    expected = {key for key in inputs if not key.startswith("cli-")}
    result = {}
    for name, sha in args:
        path = Path(name).absolute()
        found = re.fullmatch(r"blasto-((?:core|desktop)-(?:amd64|arm64))\.iso", path.name)
        require(found and found[1] in expected and found[1] not in result and review.SHA.fullmatch(sha),
                "Provide one standard ISO and SHA-256 per Core and Desktop inventory")
        result[found[1]] = path, sha
    require(result.keys() == expected, "Missing an ISO for an inventory")
    return result
