"""Make a local candidate index or verify selected downloads against a signed one."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def version(tag):
    require(len(tag) <= 64 and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9]+(?:[.-][a-z0-9]+)*)?", tag),
            "Expected a version such as v0.1.0-rc.1")
    return tag


def describe(name, size, digest):
    """Keep these names in step with the native download selector."""
    if name == "blasto-cli.oci.tar":
        cpu, edition, kind = "multi", "cli", "oci.tar"
    elif match := re.fullmatch(r"blasto-cli-(amd64|arm64)\.docker\.tar", name):
        cpu, edition, kind = match[1], "cli", "docker.tar"
    else:
        media = re.fullmatch(r"blasto-(core|desktop)-(amd64|arm64)\.(iso|qcow2|vmdk|vdi|vhdx)", name)
        require(media, "Unknown download name")
        edition, cpu, kind = media.groups()
        require(cpu == "amd64" or kind in ("iso", "qcow2"), "Unsupported disk format for this CPU")
    require(type(size) is int and 0 < size < 2**63, "Invalid download size")
    require(re.fullmatch("[0-9a-f]{64}", digest), "Expected a lowercase SHA-256 digest")
    return dict(name=name, bytes=size, sha256=digest, cpu=cpu, edition=edition, format=kind)


def local(path):
    require(path.is_file() and not path.is_symlink(), f"Expected a regular file at {path}")
    return path


def small(path, limit=65536):
    with local(path).open("rb") as stream:
        data = stream.read(limit + 1)
    require(0 < len(data) <= limit, f"Unexpected file size for {path.name}")
    return data


def measure(file):
    with local(file).open("rb") as source:
        before = os.fstat(source.fileno())
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        after = local(file).stat()
    require(os.path.samestat(before, after) and before.st_size == after.st_size
            and before.st_mtime_ns == after.st_mtime_ns, "Download changed while reading")
    return describe(file.name, before.st_size, digest)


def metadata(tag, entries):
    files = sorted(entries, key=lambda row: row["name"])
    require(files and len({f["name"] for f in files}) == len(files), "Missing or repeated download")
    doc = {"schema": 1, "project": "blastoinc/os", "version": version(tag), "files": files}
    encoded = (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode("ascii")
    lines = [f'{r["sha256"]}  {r["name"]}\n' for r in files]
    lines.append(f"{hashlib.sha256(encoded).hexdigest()}  downloads.json\n")
    return encoded, "".join(lines).encode("ascii")


def prepare(tag, output, files):
    version(tag)
    require(not output.exists() and not output.is_symlink(), "Choose a new index directory")
    index, sums = metadata(tag, [measure(path) for path in files])
    output.mkdir(mode=0o700)
    for name, data in (("downloads.json", index), ("SHA256SUMS", sums)):
        with (output / name).open("xb") as dest:
            dest.write(data)


def authenticated(directory, keyring):
    """Verify an exact byte copy with an independently obtained release keyring."""
    require(directory.is_dir() and not directory.is_symlink(), "Expected a local index directory")
    require(not keyring.resolve().is_relative_to(directory.resolve()),
            "Keep the trusted publisher keyring outside the download directory")
    sums = small(directory / "SHA256SUMS")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "publisher.pgp").write_bytes(small(keyring, 2**22))
        (work / "signature.asc").write_bytes(small(directory / "SHA256SUMS.asc"))
        (work / "sums").write_bytes(sums)
        subprocess.run(["sqv", "--keyring", "publisher.pgp", "--signature-file", "signature.asc",
                        "sums"], cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       check=True, timeout=45)
    return sums


def verify_files(tag, index, signed, files, complete):
    require(signed.endswith(f"{hashlib.sha256(index).hexdigest()}  downloads.json\n".encode("ascii")),
            "Index does not match the signed checksums")
    entries = [describe(r["name"], r["bytes"], r["sha256"]) for r in json.loads(index)["files"]]
    require((index, signed) == metadata(tag, entries), "Unexpected project, version or metadata")
    wanted = {r["name"]: r for r in entries}
    chosen = {path.name for path in files}
    require(files and len(files) == len(chosen) and chosen <= wanted.keys(),
            "Missing, repeated or unlisted download")
    require(not complete or chosen == wanted.keys(), "Expected every listed download")
    for path in files:
        require(measure(path) == wanted[path.name], f"Download does not match the index: {path.name}")
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "verify"):
        task = commands.add_parser(action)
        task.add_argument("--version", required=True, help="Expected release tag")
        task.add_argument("--index", type=Path, required=True, help="Local directory for release metadata")
        if action == "verify":
            task.add_argument("--keyring", type=Path, required=True, help="Trusted OpenPGP publisher keyring")
            task.add_argument("--all", action="store_true", help="Require the complete listed set")
        task.add_argument("files", type=Path, nargs="+", help="Explicit local downloads to include or check")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.version, args.index, args.files)
        print(f"Unsigned candidate for {args.version} in {args.index}")
        return
    sums = authenticated(args.index, args.keyring)
    count = verify_files(args.version, small(args.index / "downloads.json"), sums, args.files, args.all)
    print(f"Verified the publisher signature and {count} selected file(s) for {args.version}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError) as exc:
        sys.exit(f"Download check stopped. {exc}")
