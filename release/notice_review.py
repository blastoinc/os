"""Check copyright notices against Debian binary archives without installing packages."""
import argparse
from email.parser import Parser
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import inventory as inv
from inventory import require
import notice_groups
import source_archive
import source_review as review

LIMIT = 16 * 1024 ** 2
HEADER = "image\tscope\tpackage\tversion\tarchitecture\tdeb_sha256\tbytes\tdocumentation_chain\tcopyright_sha256"


def location(suite, package, filenames):
    """Match the entire signed path, including the source bucket and binary version without its epoch."""
    source = package.source
    bucket = source[:4] if source.startswith("lib") else source[:1]
    base = "pool/updates/main" if suite == "trixie-security" else "pool/main"
    version = package.version.split(":", 1)[-1]
    require(re.fullmatch(r"[0-9][0-9A-Za-z.+~-]*", version), "Unexpected Debian archive version")
    path = f"{base}/{bucket}/{source}/{package.name}_{version}_{package.arch}.deb"
    require(filenames == [path], f"Unexpected archive location for {package.name}")
    return review.MIRROR + review.ARCHIVES[suite] + "/" + path


def verified_notice(folder, notice, name):
    require(review.SHA.fullmatch(notice), f"Missing notice digest for {name}")
    root = folder.absolute() / "notices"
    require(root.resolve() == root, "Use an ordinary inventory notice directory")
    body = review.ordinary(root / (notice + ".txt"), LIMIT).read_bytes()
    require(inv.sha(body) == notice, f"Changed inventory notice for {name}")
    return body


def plan(binaries):
    """Validate every inventory copy and every signed path before starting any transfer."""
    todo = {}
    for entry, (cpu, package, _) in sorted(binaries.entries.items()):
        folder, notice = binaries.notices[entry]
        verified_notice(folder, notice, package.name)
        if package.name == "blasto-hw":
            continue
        key = package.name, package.version, package.arch
        for suite in binaries.matches[cpu, key]:
            url = location(suite, package, binaries.filenames[cpu, key, suite])
            todo.setdefault(key, (cpu, url))
    require(todo and todo.keys() == binaries.archives.keys(), "Missing matched binary packages")
    return todo


def read_notice(stream, name):
    """Accept a direct regular file or a package directory link. Never extract to the host."""
    folder = f".{inv.DOC}/{name}"
    found = []
    with tarfile.open(fileobj=stream, mode="r|") as data:
        for item in data:
            if item.name == folder and not item.isdir():
                require(item.issym() and re.fullmatch(inv.NAME, item.linkname), f"Invalid doc link for {name}")
                found.append(("shared", item.linkname))
            if item.name == folder + "/copyright":
                require(item.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and 0 < item.size <= LIMIT,
                        f"Invalid copyright file for {name}")
                with data.extractfile(item) as f:
                    body = f.read()
                require(len(body) == item.size, f"Truncated notice for {name}")
                found.append(("direct", inv.sha(body)))
    require(len(found) == 1, f"Missing or ambiguous copyright notice for {name}")
    return found[0]


def inspect(path, cpu, package):
    control = Parser().parsestr(inv.capture("dpkg-deb", "--field", path).decode())
    require(not control.defects and inv.control_package(control, cpu) == package,
            f"Archive control fields differ for {package.name}")
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", path], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE) as proc:
        with proc.stdout as stream:
            notice = read_notice(stream, package.name)
            # Consume any tar padding so a late failure by dpkg-deb is still visible.
            while stream.read(65536):
                pass
        require(proc.wait(timeout=180) == 0, f"Incomplete archive for {package.name}")
    return notice


def examine(binaries, todo, cache, fetch):
    """Inspect exactly the checked copy. Reuse verified cache entries, never replace one."""
    if fetch:
        cache.mkdir(exist_ok=True, mode=0o700)
    require(cache.is_dir() and cache.resolve() == cache, "Use an ordinary package cache directory")
    notices = {}
    with source_archive.exclusive(cache), tempfile.TemporaryDirectory(dir=cache if fetch else None) as tmp:
        for key, (cpu, url) in sorted(todo.items()):
            package, digest, size = binaries.archives[key]
            blob, part = cache / digest, Path(tmp) / "package.deb"
            missing = not os.path.lexists(blob)
            if missing:
                require(fetch, f"Missing cached archive for {package.name}")
                review.download(url, part, int(size))
            else:
                shutil.copyfile(review.ordinary(blob, int(size)), part)
            with review.ordinary(part, int(size)).open("rb") as f:
                require(part.stat().st_size == int(size) and hashlib.file_digest(f, "sha256").hexdigest() == digest,
                        f"Archive length or checksum differs for {package.name}")
            notices[key] = inspect(part, cpu, package)
            if missing:
                part.chmod(0o400)
                os.link(part, blob)
            part.unlink()
            if len(notices) % 100 == 0:
                print(f"Checked {len(notices)}/{len(todo)} Debian packages", flush=True)
    return notices


def compare(binaries, notices, inputs, candidate, *, group=False):
    rows, distinct = [HEADER], set()
    direct = shared = 0
    for entry, (_, package, _) in sorted(binaries.entries.items()):
        image, scope, name = entry
        if name == "blasto-hw":
            continue
        _, sha, length = binaries.archives[name, package.version, package.arch]
        expected = binaries.notices[entry][1]
        chain = []
        current = name
        # Follow only inventory keys in this image and scope. No filesystem link is opened.
        while True:
            key = image, scope, current
            require(current not in chain and len(chain) < 8, f"Cyclic or long documentation link for {name}")
            require(key in binaries.entries and current != "blasto-hw", f"Unresolved doc link for {name}")
            chain.append(current)
            other = binaries.entries[key][1]
            kind, value = notices[current, other.version, other.arch]
            if kind == "direct":
                require(value == expected, f"Copyright differs for {image} {scope} {name}")
                break
            current = value
        direct += len(chain) == 1
        shared += len(chain) > 1
        distinct.add(expected)
        rows.append("\t".join((*entry, package.version, package.arch, sha, length, ",".join(chain), expected)))
    require(direct + shared == inputs["binary_records"]["indexed"], "Incomplete Debian notice coverage")
    table = ("\n".join(rows) + "\n").encode()
    result = {"format": 1, "qualification": "review required", "images": inputs["images"],
              "indexes": inputs["indexes"], "local_records": inputs["binary_records"]["local"],
              "direct": direct, "shared": shared, "distinct_notices": len(distinct),
              "archives": len(notices), "archive_bytes": sum(int(v[2]) for v in binaries.archives.values()),
              "table_sha256": inv.sha(table)}
    candidate.mkdir()
    (candidate / "archive-notices.tsv").write_bytes(table)
    if group:
        result["groups"] = notice_groups.write(candidate, binaries, inputs, len(distinct))
    (candidate / "summary.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def build(folders, indexes, output, cache, fetch, *, group=False):
    require(indexes and output.parent.resolve() == output.parent and output.name not in ("", ".", ".."),
            "Provide signed indexes and a local report path")
    require(not os.path.lexists(output) and not output.is_relative_to(cache) and not cache.is_relative_to(output),
            "Use a new report directory separate from the package cache")
    binaries = review.BinaryReview()
    with tempfile.TemporaryDirectory() as tmp:
        result = review.collect(folders, indexes, Path(tmp) / "review", binaries)
        require(review.exit_code(result) == 0, "Resolve missing Debian versions before comparing notices")
    notices = examine(binaries, plan(binaries), cache, fetch)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp) / "report"
        summary = compare(binaries, notices, result, candidate, group=group)
        source_archive.publish(candidate, output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", nargs="+", type=Path, help="Trusted local image or CLI inventories")
    parser.add_argument("--indexes", required=True, type=Path, help="Signed source and binary indexes")
    parser.add_argument("--cache", default=ROOT / "out/deb-cache", type=Path, help="Local Debian package cache")
    parser.add_argument("--output", required=True, type=Path, help="New local report directory")
    parser.add_argument("--group", action="store_true",
                        help="Also group identical notices and list direct and linked source versions for review")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true", help="Download missing Debian packages for inspection")
    mode.add_argument("--offline", action="store_true", help="Use only previously cached packages")
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Use an unprivileged build account")
    os.umask(0o077)
    (ROOT / "out").mkdir(exist_ok=True)
    summary = build(args.inventory, args.indexes, args.output.absolute(), args.cache.absolute(), args.fetch,
                    group=args.group)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, lzma.LZMAError,
            tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Package notice check stopped. {error}")
