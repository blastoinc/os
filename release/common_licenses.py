"""Compare Debian common license texts with trusted offline ISO and CLI inventories."""
import argparse
from email.parser import Parser
import io
import json
import lzma
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import inventory as inv
from inventory import require
import iso_review
import license_references
from license_references import COMMON, NAME
import preview
import source_archive
import source_review as review

LIMIT = 1024 ** 2
HEADER = "image\tversion\tpackage_sha256\tfilename\talias_of\tbytes\ttext_sha256"


def reference(stream):
    """Read ordinary files and direct, same-directory aliases. Never extract archive paths."""
    prefix = "." + COMMON
    texts, links = {}, {}
    with tarfile.open(fileobj=stream, mode="r|") as data:
        for item in data:
            if item.name == prefix:
                require(item.isdir(), "Unexpected common license directory")
            if not item.name.startswith(prefix + "/"):
                continue
            name = item.name[len(prefix) + 1:]
            require(NAME.fullmatch(name) and name not in texts and name not in links,
                    "Invalid or repeated common license path")
            if item.issym():
                require(NAME.fullmatch(item.linkname), "Unexpected license alias")
                links[name] = item.linkname
            else:
                require(item.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and 0 < item.size <= LIMIT,
                        "Expected a regular common license file")
                with data.extractfile(item) as source:
                    body = source.read()
                require(len(body) == item.size, "Truncated common license")
                texts[name] = body
    require(texts and set(links.values()) <= texts.keys(), "Missing common license text or alias target")
    return texts, links


def load(cache, package, checksum, size):
    require(package.name == package.source == "base-files" and
            package.arch in ("amd64", "arm64") and 0 < size <= 4 * LIMIT,
            "Expected an architecture-specific Debian base-files package")
    data = review.ordinary(cache / checksum, size).read_bytes()
    require(len(data) == size and inv.sha(data) == checksum, "Changed base-files package")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "base.deb"
        archive.write_bytes(data)
        control = Parser().parsestr(inv.capture("dpkg-deb", "--field", archive).decode())
        require(not control.defects and inv.control_package(control, package.arch) == package,
                "Unexpected base-files control fields")
        return reference(io.BytesIO(inv.capture("dpkg-deb", "--fsys-tarfile", archive)))


def cli(folder, texts, links):
    """CLI inventory retains each name as a regular copy, including aliases."""
    directory = folder / "common-licenses"
    require(directory.is_dir() and directory.resolve() == directory and
            {p.name for p in directory.iterdir()} == texts.keys() | links.keys(),
            "Missing or unexpected common license in the CLI inventory")
    for name in texts.keys() | links.keys():
        body = review.ordinary(directory / name, LIMIT).read_bytes()
        require(body == texts[links.get(name, name)], f"Changed CLI common license {name}")


def check_image(image, texts, links):
    """Compare all names provided by base-files. Leave additional local files outside the claim."""
    paths = {f"{COMMON}/{name}" for name in texts.keys() | links.keys()}
    entries = inv.stat_paths(image, paths | {COMMON})
    require(entries.keys() == paths | {COMMON} and entries[COMMON][0] == "directory",
            "Common license directory or file missing from the ISO")
    for name, body in texts.items():
        path = f"{COMMON}/{name}"
        require(entries[path][:2] == ("regular", len(body)) and preview.read(image, path) == body,
                f"Wrong ISO common license {name}")
    for name, target in links.items():
        kind, _, value = entries[f"{COMMON}/{name}"]
        require(kind == "symlink" and value == target, f"Wrong ISO license alias {name}")


def compare(inputs, binaries, images, cache, candidate, *, references=False):
    candidate.mkdir()
    directory = candidate / "texts"
    directory.mkdir()
    rows = [HEADER]
    reports = {}
    by_image = {}
    for label, identity in sorted(inputs["images"].items()):
        kind = "container" if label.startswith("cli-") else "disk"
        key = label, kind, "base-files"
        require(key in binaries.entries, f"No base-files record for {label}")
        cpu, package, _ = binaries.entries[key]
        matched, checksum, count = binaries.archives[package.name, package.version, package.arch]
        require(package == matched and package.arch == cpu, "Conflicting base-files records")
        texts, links = load(cache, package, checksum, int(count))
        details = dict(identity, version=package.version, package_sha256=checksum,
                       regular=len(texts), aliases=len(links))
        if kind == "container":
            cli(binaries.notices[key][0], texts, links)
        else:
            path, sha = images[label]
            packages = [row[1] for (name, scope, _), row in binaries.entries.items()
                        if name == label and scope == kind]
            with iso_review.opened(path, sha, label, packages) as (image, _):
                check_image(image, texts, links)
            details["iso_sha256"] = sha
        by_image[label] = {}
        for name in sorted(texts.keys() | links.keys()):
            body = texts[links.get(name, name)]
            digest = inv.sha(body)
            by_image[label][name] = links.get(name, ""), digest
            (directory / (digest + ".txt")).write_bytes(body)
            rows.append("\t".join((label, package.version, checksum, name, links.get(name, ""), str(len(body)), digest)))
        reports[label] = details
    table = ("\n".join(rows) + "\n").encode("ascii")
    (candidate / "common-licenses.tsv").write_bytes(table)
    summary = {"format": 1, "indexes": inputs["indexes"], "images": reports, "records": len(rows) - 1,
               "unique_texts": len(list(directory.iterdir())), "table_sha256": inv.sha(table),
               "qualification": "review required"}
    if references:
        summary["references"] = license_references.write(candidate, binaries, by_image)
    (candidate / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


def build(folders, indexes, cache, args, output, *, references=False):
    require(indexes and cache.is_dir() and cache.resolve() == cache, "Use signed indexes and a local package cache")
    require(output.parent.resolve() == output.parent and output.name not in ("", ".", "..") and
            not os.path.lexists(output) and not output.is_relative_to(cache), "Use a new, separate report directory")
    binaries = review.BinaryReview()
    with tempfile.TemporaryDirectory() as tmp:
        inputs = review.collect(folders, indexes, Path(tmp) / "review", binaries)
        require(review.exit_code(inputs) == 0, "Resolve missing source and binary versions before review")
    images = iso_review.media(inputs["images"], args)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp) / "report"
        summary = compare(inputs, binaries, images, cache, candidate, references=references)
        source_archive.publish(candidate, output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", nargs="+", type=Path, help="Trusted local preview or CLI inventories")
    parser.add_argument("--indexes", type=Path, required=True, help="Previously saved signed Debian indexes")
    parser.add_argument("--cache", type=Path, default=ROOT / "out/deb-cache", help="Checked package cache")
    parser.add_argument("--iso", nargs=2, metavar=("PATH", "SHA256"), action="append", default=[],
                        help="Standard ISO and its known checksum, once per Core or Desktop build")
    parser.add_argument("--output", required=True, type=Path, help="New local report directory")
    parser.add_argument("--references", action="store_true",
                        help="Record common-licenses mentions in each saved package notice for human review")
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Use an unprivileged build account")
    os.umask(0o077)
    result = build([p.absolute() for p in args.inventory], args.indexes, args.cache.absolute(),
                   args.iso, args.output.absolute(), references=args.references)
    print(f"Compared {result['records']} common license names across {len(result['images'])} images. "
          f"Preserved {result['unique_texts']} distinct texts. Distribution review required.")
    if args.references:
        refs = result["references"]
        stats = refs["by_status"]
        print(f"Found {refs['occurrences']} mentions across {refs['records_checked']} package records. "
              f"Review {stats.get('unlisted', 0)} unlisted names and {stats.get('inspect', 0)} other mentions first.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, EOFError, lzma.LZMAError,
            tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Common license check stopped. {error}")
