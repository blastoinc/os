"""Index common-licenses mentions in inventoried notices. Never follow a path from the text."""
from collections import Counter
import hashlib
import re

from inventory import require
import notice_review

COMMON = "/usr/share/common-licenses"
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9+._-]{0,95}")
WORD = re.compile(rb"common-licenses", re.IGNORECASE)
DIRECTORY = COMMON.encode("ascii")
CANDIDATE = re.compile(NAME.pattern.encode("ascii"))
SPACE = b" \t\r\n\v\f"
LEFT = tuple(bytes([b]) for b in SPACE + b"'\"<([`") + ("‘".encode(), "“".encode())
RIGHT = tuple(bytes([b]) for b in SPACE + b"'\">)],;:`") + ("’".encode(), "”".encode())
HEADER = ("image\tscope\tpackage\tversion\tarchitecture\tcopyright_sha256\tline\tbyte"
          "\tstatus\tfilename\talias_of\ttext_sha256")
REVIEW = ("inspect", "", "", "")


def classify(body, end, names):
    """Only associate a digest with an unambiguous name in this image's base-files."""
    start = end - len(DIRECTORY)
    if start < 0 or not body.startswith(DIRECTORY, start) or (start and not body.endswith(LEFT, 0, start)):
        return REVIEW
    slash = body.startswith(b"/", end)
    pos = end + int(slash)
    if pos == len(body) or body.startswith(RIGHT, pos):
        return "directory", "", "", ""
    token = CANDIDATE.match(body, pos)
    if not slash or not token or (token.end() != len(body) and not body.startswith(RIGHT, token.end())):
        return REVIEW
    name = token[0].decode("ascii")
    if name.endswith("."):
        # A single period usually ends a sentence. Do not choose between two possible files.
        if name in names or name.endswith(".."):
            return REVIEW
        name = name[:-1]
    if name not in names:
        return "unlisted", name, "", ""
    target, digest = names[name]
    return ("alias" if target else "file"), name, target, digest


def scan(body, names):
    """Count LF lines from one, byte offsets from zero. Preserve even non-UTF-8 input."""
    previous, line = 0, 1
    for match in WORD.finditer(body):
        line += body.count(b"\n", previous, match.start())
        previous = match.end()
        yield line, match.start(), *classify(body, previous, names)


def write(candidate, binaries, by_image):
    """Record every occurrence per package, including shared notices and local tools."""
    require(binaries.entries and binaries.entries.keys() == binaries.notices.keys() and
            {key[0] for key in binaries.entries} == by_image.keys(), "Incomplete notice or image set")
    path = candidate / "license-references.tsv"
    counts = Counter()
    with path.open("xb") as table:
        table.write((HEADER + "\n").encode("ascii"))
        for key, (_, package, _) in sorted(binaries.entries.items()):
            folder, digest = binaries.notices[key]
            body = notice_review.verified_notice(folder, digest, package.name)
            base = (*key, package.version, package.arch, digest)
            for line, offset, status, *fields in scan(body, by_image[key[0]]):
                row = (*base, str(line), str(offset), status, *fields)
                table.write(("\t".join(row) + "\n").encode("ascii"))
                counts[status] += 1
    with path.open("rb") as table:
        checksum = hashlib.file_digest(table, "sha256").hexdigest()
    return {"records_checked": len(binaries.entries), "occurrences": sum(counts.values()),
            "by_status": dict(counts), "table_sha256": checksum}
