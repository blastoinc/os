"""Review the Debian userspace and selected Blasto files in local CLI archives."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inventory as inv
from inventory import require

ROOT = inv.ROOT
sys.path.insert(0, str(ROOT))
from container import archive
from scripts import rust_notices

CPUS = ("amd64", "arm64")
OCI = "blasto-cli.oci.tar"
DOC = "usr/share/doc/blasto-hw"
COMMON = "usr/share/common-licenses"
ADVISER = "usr/lib/blasto/adviser"
PROGRAMS = (ADVISER, "usr/bin/blasto-hw")
DEB_FILES = (*PROGRAMS, DOC + "/copyright", DOC + "/NOTICE")
STATUS = "usr/bin/blasto-status"


def digest(path):
    require(path.is_file() and path.resolve() == path, "Use regular files in the build directory")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksums(folder):
    files = [f"blasto-cli-{arch}.docker.tar" for arch in CPUS] + [OCI]
    actual = {name: digest(folder / name) for name in files}
    wanted = "".join(f"{actual[name]}  ./{name}\n" for name in sorted(files))
    sums = folder / "SHA256SUMS"
    require(sums.resolve() == sums and sums.is_file() and sums.read_bytes() == wanted.encode(),
            "CLI archive checksums differ from the local build")
    return actual


def read(root, path, *, aliases=False):
    src = root / path
    resolved = src.resolve(strict=True)
    require(resolved.is_relative_to(root) and (aliases or resolved == src) and
            resolved.is_file() and 0 < resolved.stat().st_size <= 16 * 1024**2, "Invalid review input")
    return resolved.read_bytes()


def platform(oci, docker, arch):
    ref, = archive.index(oci)
    require(ref["mediaType"] == archive.INDEX and
            ref["annotations"]["org.opencontainers.image.ref.name"] == "blasto-cli", "Unexpected OCI tag")
    index = archive.as_json(oci, ref)
    require(index["schemaVersion"] == 2 and index["mediaType"] == archive.INDEX,
            "Unexpected CLI index")
    entries = index["manifests"]
    require([e["platform"] for e in entries] == [{"os": "linux", "architecture": a} for a in CPUS],
            "Expected one CLI archive for each CPU")
    selected = entries[CPUS.index(arch)]
    saved, = archive.index(docker)
    require(saved["digest"] == selected["digest"] and
            saved["annotations"]["org.opencontainers.image.ref.name"] == "local-" + arch,
            "Docker and OCI targets differ")
    archive.inspect(docker, saved, arch)
    return archive.inspect(oci, selected, arch)


def unpack(oci, descriptors, work):
    # Copy the checked manifest and its verified blobs into an isolated OCI
    # store. Never use a tar member name as an output path.
    store = work / "layout"
    blobs = store / "blobs/sha256"
    blobs.mkdir(parents=True)
    for item in descriptors:
        name = item["digest"].removeprefix("sha256:")
        require(re.fullmatch("[a-f0-9]{64}", name), "Invalid CLI blob")
        with oci.extractfile("blobs/sha256/" + name) as source, (blobs / name).open("xb") as dest:
            shutil.copyfileobj(source, dest)
    manifest = dict(descriptors[0], annotations={"org.opencontainers.image.ref.name": "verify"})
    (store / "index.json").write_bytes(archive.encode({"schemaVersion": 2, "mediaType": archive.INDEX,
                                                      "manifests": [manifest]}))
    (store / "oci-layout").write_bytes(archive.encode({"imageLayoutVersion": "1.0.0"}))
    inv.capture("umoci", "unpack", "--rootless", "--image", f"{store}:verify", work / "bundle")
    return work / "bundle/rootfs"


def inspect_tools(root, arch, deb, work):
    checksum = digest(deb)
    origin = inv.boot_package(inv.capture("dpkg-deb", "--field", deb).decode(), arch)
    require(origin.name == "blasto-hw", "Unexpected tool package")
    source = work / "package"
    inv.capture("dpkg-deb", "--extract", deb, source)
    expected = {path: read(source, path) for path in DEB_FILES}
    # Comparing the two copies alone would miss a common error in both.
    for name, content in rust_notices.checked(source / DOC / "rust").items():
        expected[f"{DOC}/rust/{name}"] = content
    rust_notices.checked(root / DOC / "rust")
    expected[STATUS] = read(ROOT, "container/status")
    expected[DOC + "/architecture"] = (arch + "\n").encode()
    require(expected[DOC + "/copyright"] == read(ROOT, "LICENSE") and
            expected[DOC + "/NOTICE"] == read(ROOT, "NOTICE"), "Unexpected Blasto notices")
    for path, body in expected.items():
        require(read(root, path) == body, "Unexpected contents of " + path)
    require(digest(deb) == checksum, "Changed tool package")
    return origin, checksum, expected


def collect(root, arch, deb, work, dest):
    # Use only the copied status file. Do not run programs from the image
    # or pass its dpkg directory to a program on the build host.
    require(root.is_dir() and root.resolve() == root, "Unexpected extracted root")
    (work / "status").write_bytes(read(root, "var/lib/dpkg/status"))
    records = inv.records(work, arch)
    names = {p.name for p in records}
    require({"base-files", "dpkg", "libc6"} <= names and "blasto-hw" not in names, "Unexpected CLI package set")
    origin, checksum, payload = inspect_tools(root, arch, deb, work)
    rows = []
    for p in records:
        path = f"usr/share/doc/{p.name}/copyright"
        try:
            body = read(root, path, aliases=True)
        except FileNotFoundError:
            body = None
        rows.append(("container", p, body, ""))
    rows.append(("copied", origin, payload[DOC + "/copyright"], checksum))
    dest.mkdir()
    summary = inv.tables(dest, rows)
    (dest / "NOTICE").write_bytes(payload[DOC + "/NOTICE"])
    rust_notices.copy(root / DOC / "rust", dest / "rust")
    (dest / "blasto-files.tsv").write_text("path\tsha256\n" +
        "".join(f"/{path}\t{inv.sha(body)}\n" for path, body in sorted(payload.items())))
    licenses = root / COMMON
    require(licenses.resolve() == licenses and licenses.is_dir(), "Missing common licenses")
    directory = dest / "common-licenses"
    directory.mkdir()
    for path in licenses.iterdir():
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+_-]*", path.name) and
                path.resolve().parent == licenses, "Unexpected common license path")
        (directory / path.name).write_bytes(read(root, COMMON + "/" + path.name, aliases=True))
    require(any(directory.iterdir()), "Empty common licenses directory")
    return {"cpu": arch, "profile": "cli", "installed": len(records), "copied_blasto_files": len(payload),
            "common_licenses": len(list(directory.iterdir())), **summary}


def build(output):
    folder = output / "containers"
    dest = output / "inventory-cli"
    require(output.resolve() == output and not dest.is_symlink() and not dest.exists(),
            "Use the local build tree with no previous CLI report")
    with (output / "archives.lock").open("a") as lock, TemporaryDirectory(dir=output) as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        hashes = checksums(folder)
        candidate = Path(tmp) / "reports"
        candidate.mkdir()
        with tarfile.open(folder / OCI, "r:") as oci:
            for arch in CPUS:
                name = f"blasto-cli-{arch}.docker.tar"
                with tarfile.open(folder / name, "r:") as docker:
                    descriptors = platform(oci, docker, arch)
                with TemporaryDirectory(dir=tmp) as directory:
                    work = Path(directory)
                    root = unpack(oci, descriptors, work)
                    data = collect(root, arch, output / f"blasto-hw-{arch}.deb", work, candidate / arch)
                    data.update(format=1, manifest=descriptors[0]["digest"], docker_sha256=hashes[name],
                                oci_sha256=hashes[OCI])
                    (candidate / arch / "summary.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        require(checksums(folder) == hashes, "CLI archive changed during inspection")
        candidate.rename(dest)
    return dest


if __name__ == "__main__":
    try:
        require(os.geteuid() != 0 and len(sys.argv) == 1, "Run as a regular build user without arguments")
        print(build(ROOT / "out"))
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, tarfile.TarError, subprocess.SubprocessError) as exc:
        sys.exit(f"Cannot prepare the CLI inventory. {exc}")
