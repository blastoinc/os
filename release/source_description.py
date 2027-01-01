"""Cross-check Debian source descriptions with the archive's signed index entries."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re

from source_review import MIRROR, ordinary, require


def fields(raw):
    # Authentication comes from the signed index, including the hash of the
    # whole .dsc. Read only its control paragraph. Do not trust its signer.
    text = raw.decode("utf-8").replace("\r\n", "\n")
    require("\r" not in text and "\0" not in text, "Invalid description text")
    if text.startswith("-----BEGIN PGP SIGNED MESSAGE-----\n"):
        _, split, rest = text.partition("\n\n")
        text, marker, trailer = rest.partition("\n-----BEGIN PGP SIGNATURE-----\n")
        require(split and marker and trailer.rstrip("\n").endswith("\n-----END PGP SIGNATURE-----"),
                "Incomplete signed description")
    values = {}
    current = None
    for line in text.rstrip("\n").split("\n"):
        if line.startswith((" ", "\t")):
            require(current is not None and line.strip(), "Unexpected continuation")
            values[current].append(line.strip())
            continue
        key, sep, value = line.partition(":")
        key = key.lower()
        require(sep and re.fullmatch("[a-z0-9][a-z0-9-]*", key) and key not in values,
                "Invalid or duplicate source field")
        current = key
        values[key] = [value.strip()]
    return values


def entries(lines, digits):
    require(lines and not lines[0] and len(lines) > 1, "Missing component list")
    result = {}
    for row in lines[1:]:
        digest, count, filename = row.split()
        require(len(digest) == digits and re.fullmatch("[0-9a-f]+", digest)
                and re.fullmatch("[1-9][0-9]*", count)
                and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_+.~-]{0,254}", filename)
                and filename not in result, "Invalid or duplicate source component")
        result[filename] = digest, int(count)
    return result


def compare(raw, name, version, expected):
    data = fields(raw)
    require(data.get("source") == [name] and data.get("version") == [version],
            "Wrong source name or version")
    require(data.get("format") in (["1.0"], ["3.0 (native)"], ["3.0 (quilt)"]),
            "Unrecognized source format")
    require(entries(data.get("checksums-sha256"), 64) == expected, "Different SHA-256 component list")
    # Compare membership and sizes in the legacy Files field. Only the
    # SHA-256 values in the signed indexes authenticate the archive files.
    files = entries(data.get("files"), 32)
    require({k: size for k, (_, size) in files.items()} ==
            {k: size for k, (_, size) in expected.items()}, "Different Files component list")


def check(folder, table):
    """Use the regenerated index table for every path, never a path from a .dsc."""
    groups = defaultdict(dict)
    for line in table.decode("utf-8").splitlines()[1:]:
        name, version, _, digest, size, url = line.split("\t")
        path = Path(url.removeprefix(MIRROR))
        group = groups[name, version, path.parent]
        require(path.name not in group, "Duplicate index file")
        group[path.name] = digest, int(size)
    for (name, version, directory), group in groups.items():
        description = name + "_" + version.split(":", 1)[-1] + ".dsc"
        require([n for n in group if n.endswith(".dsc")] == [description],
                f"Missing exact description for {name} {version}")
        digest, size = group.pop(description)
        path = folder / directory / description
        require(path.resolve() == path and path.is_relative_to(folder), "Unexpected description path")
        raw = ordinary(path, min(size, 16 * 1024 ** 2)).read_bytes()
        require(len(raw) == size and sha256(raw).hexdigest() == digest, "Source description changed")
        try:
            compare(raw, name, version, group)
        except ValueError as exc:
            raise ValueError(f"Check {description}. {exc}") from exc
    return len(groups)
