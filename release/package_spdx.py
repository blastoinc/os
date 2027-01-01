"""Export one saved Blasto package inventory as an SPDX 2.3 JSON document."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from binary_review import BinaryReview
from inventory import require
from notice_review import verified_notice
import source_review as review


def unique_keys(items):
    result = dict(items)
    require(len(items) == len(result), "Repeated inventory summary key")
    return result


def read_inventory(folder):
    folder = folder.absolute()
    require(folder == folder.resolve() and folder.is_dir(), "Select an ordinary inventory directory")
    path = review.ordinary(folder / "summary.json", 65536)
    original = path.read_bytes()
    summary = json.loads(original, object_pairs_hook=unique_keys)
    require(isinstance(summary, dict) and summary.get("qualification") == "review required",
            "Expected an inventory awaiting review")
    counts = ["format", "installed", "sources", "additional_source_references", "unique_notices"]
    if summary.get("profile") != "cli":
        counts.append("boot_inputs")
    require(all(type(summary.get(k)) is int for k in counts), "Invalid inventory count")
    binaries = BinaryReview()
    image, identity, sources = review.requirements(folder, binaries)
    require(summary["missing_notices"] == [], "Resolve missing package notices before export")
    notices = set()
    for key, (location, digest) in binaries.notices.items():
        scope, name = key[1:]
        _, _, archive = binaries.entries[key]
        require(bool(archive) == (scope in ("initramfs", "uefi", "copied")),
                "Expected archive digests only for boot inputs and copied tools")
        if digest not in notices:
            verified_notice(location, digest, name)
            notices.add(digest)
    require(len(notices) == summary["unique_notices"], "Unexpected notice count")
    require(review.ordinary(path, 65536).read_bytes() == original, "Inventory changed during inspection")
    return image, identity, binaries, sources


def package(identifier, name, info, *, version=None, purpose=None, digest=None):
    entry = {
        "SPDXID": identifier, "name": name, "sourceInfo": info,
        "downloadLocation": "NOASSERTION", "filesAnalyzed": False,
        "licenseDeclared": "NOASSERTION", "licenseConcluded": "NOASSERTION",
        "copyrightText": "NOASSERTION",
    }
    if version:
        entry["versionInfo"] = version
    if purpose:
        entry["primaryPackagePurpose"] = purpose
    if digest:
        entry["checksums"] = [{"algorithm": "SHA256", "checksumValue": digest}]
    return entry


def document(folder):
    image, identity, binaries, sources = read_inventory(folder)
    relationships = []
    packages = []

    def link(start, relation, end, comment=None):
        row = {"spdxElementId": start, "relationshipType": relation, "relatedSpdxElement": end}
        if comment:
            row["comment"] = comment
        relationships.append(row)

    cli = "docker_sha256" in identity
    if cli:
        info = ("Uncompressed Docker archive. The companion OCI archive has SHA-256 " +
                identity["oci_sha256"] + ". Platform manifest " + identity["manifest"] + ".")
    else:
        info = "Base disk image. The live boot inputs are described separately from installed packages."
    root = "SPDXRef-Image"
    title = "Blasto OS " + image
    packages.append(package(root, title, info, purpose="CONTAINER" if cli else "OPERATING-SYSTEM",
                            digest=identity["docker_sha256" if cli else "disk_sha256"]))
    link("SPDXRef-DOCUMENT", "DESCRIBES", root)

    source_ids = {}
    for i, (name, version) in enumerate(sorted(sources), 1):
        identifier = f"SPDXRef-Source-{i}"
        source_ids[name, version] = identifier
        packages.append(package(identifier, name, "Source version recorded by the package inventory.",
                                version=version, purpose="SOURCE"))

    for i, (key, (_, binary, archive)) in enumerate(sorted(binaries.entries.items()), 1):
        scope, name = key[1:]
        identifier = f"SPDXRef-Binary-{i}"
        _, notice = binaries.notices[key]
        info = (f"Scope {scope}. Package architecture {binary.arch}. "
                f"Saved copyright notice in notices/{notice}.txt with the SHA-256 digest as its name.")
        packages.append(package(identifier, name, info, version=binary.version, digest=archive))
        if scope in ("disk", "container"):
            link(root, "CONTAINS", identifier)
        elif scope == "copied":
            link(identifier, "BUILD_DEPENDENCY_OF", root, "Selected files copied from the tool package.")
        else:
            link("SPDXRef-DOCUMENT", "DESCRIBES", identifier, f"Separate {scope} input to the live media.")
        link(identifier, "GENERATED_FROM", source_ids[binary.source, binary.source_version])
        for field, source, version in binary.linked:
            link(source_ids[source, version], "BUILD_DEPENDENCY_OF", identifier, field)

    return {
        "spdxVersion": "SPDX-2.3", "dataLicense": "CC0-1.0", "SPDXID": "SPDXRef-DOCUMENT",
        "name": title + " package inventory", "documentNamespace": "urn:uuid:" + str(uuid4()),
        "creationInfo": {
            "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "creators": ["Tool: blasto-os-inventory-1"],
            "comment": ("Package records only. The metadata license applies to this document. "
                        "Check the original notices, signed indexes and source archives separately."),
        },
        "packages": packages, "relationships": relationships,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, help="A completed inventory directory for one CPU and edition")
    args = parser.parse_args()
    try:
        result = document(args.inventory)
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        sys.exit(f"Cannot export package inventory. {error}")
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
