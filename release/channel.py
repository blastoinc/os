"""Build local APT metadata. A separate signer controls the archive certificate."""
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime, parsedate_to_datetime
import fcntl
import gzip
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
ARCHES = ("amd64", "arm64")
DIST = "dists/trixie"
LIMIT = 16 * 1024 * 1024
LIFETIME = timedelta(days=7)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, limit=LIMIT):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit,
            f"Expected an ordinary file under the size limit at {path}")
    data = path.read_bytes()
    require(len(data) == info.st_size, f"Input size changed at {path}")
    return data


def digest(data):
    return hashlib.sha256(data).hexdigest()


def control(data, arch):
    # Inspect both archives in the same captured bytes whose digest goes in Packages.
    with TemporaryDirectory() as work:
        path = Path(work) / "tool.deb"
        path.write_bytes(data)
        text = subprocess.check_output(["dpkg-deb", "--field", path], text=True, timeout=30,
                                       stdin=subprocess.DEVNULL)
        probe = subprocess.run(["dpkg-deb", "--contents", path], timeout=30, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        require(probe.returncode == 0, f"Unreadable Debian package payload for {arch}")
    fields = {}
    for line in text.splitlines():
        key, colon, value = line.partition(": ")
        require(colon and key not in fields and value and value.isprintable(),
                "Unexpected Debian control field")
        fields[key] = value
    require(set(fields) == {"Package", "Architecture", "Version", "Maintainer", "Depends",
                            "Description", "Installed-Size"},
            "Review the guest package fields before adding them to the archive")
    require(fields["Package"] == "blasto-hw" and fields["Architecture"] == arch,
            f"Expected the blasto-hw package for {arch}")
    size = fields["Installed-Size"]
    require(re.fullmatch(r"[1-9][0-9]{0,9}", size) and int(size) <= 4294967295,
            "Missing valid Installed-Size for the system checkpoint")
    version = fields["Version"]
    require(re.fullmatch(r"[0-9][0-9A-Za-z.+~-]{0,95}", version), "Unsupported version format")
    return text.rstrip("\n"), version


def archive(directory):
    """Only the two reviewed first-party packages belong in this channel."""
    files = {}
    versions = set()
    for arch in ARCHES:
        data = read(directory / f"blasto-hw-{arch}.deb")
        text, version = control(data, arch)
        versions.add(version)
        filename = f"pool/main/b/blasto-hw/blasto-hw_{version}_{arch}.deb"
        files[filename] = data
        index = (f"{text}\nFilename: {filename}\nSize: {len(data)}\n"
                 f"SHA256: {digest(data)}\n\n").encode()
        prefix = f"{DIST}/main/binary-{arch}"
        for name, content in (("Packages", index), ("Packages.gz", gzip.compress(index, mtime=0))):
            files[f"{prefix}/{name}"] = content
            files[f"{prefix}/by-hash/SHA256/{digest(content)}"] = content
    require(len(versions) == 1, "Both architectures must have the same package version")
    return files


def metadata(files, start):
    date = format_datetime(start, usegmt=True)
    expiry = format_datetime(start + LIFETIME, usegmt=True)
    lines = ["Origin: Blasto", "Label: Blasto OS", "Suite: trixie", "Codename: trixie",
             "Architectures: amd64 arm64", "Components: main", "Acquire-By-Hash: yes",
             f"Date: {date}", f"Valid-Until: {expiry}", "SHA256:"]
    for name in sorted(files):
        if name.endswith(("/Packages", "/Packages.gz")):
            lines.append(f" {digest(files[name])} {len(files[name])} {name.removeprefix(DIST + '/')}")
    return ("\n".join(lines) + "\n").encode()


def compare_release(plaintext, files, now):
    dates = [line[6:] for line in plaintext.decode().splitlines() if line.startswith("Date: ")]
    require(len(dates) == 1, "Expected one archive date")
    start = parsedate_to_datetime(dates[0])
    require(start.tzinfo is not None and start <= now < start + LIFETIME,
            "The signed metadata is dated in the future or has expired")
    expected = metadata(files, start)
    require(plaintext in (expected, expected[:-1]),
            "Signed archive fields or package digests differ from this build")


def assemble(directory, files, signed_path, detached_path, keyring, now):
    signed = read(signed_path, 65536)
    detached = read(detached_path, 65536)
    certificate = read(keyring, 1024 * 1024)
    target = directory / "apt-channel"
    with (directory / "apt-channel.lock").open("a") as lock, TemporaryDirectory(dir=directory) as work:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not target.exists() and not target.is_symlink(), "Move the existing local archive aside")
        temporary = Path(work)
        ring, message, signature, clear = (
            temporary / name for name in ("publisher.pgp", "InRelease", "Release.gpg", "Release"))
        ring.write_bytes(certificate)
        message.write_bytes(signed)
        signature.write_bytes(detached)
        subprocess.run(["sqv", "--keyring", ring, "--cleartext", "--output", clear, message],
                       check=True, timeout=30, stdin=subprocess.DEVNULL)
        recovered = read(clear, 65536)
        # sqv drops a trailing newline from clearsigned text. Keep the bytes
        # that the detached signature actually covers.
        candidates = [recovered]
        if recovered.endswith(b"\n"):
            candidates.append(recovered[:-1])
        else:
            candidates.append(recovered + b"\n")
        plaintext = None
        for candidate in candidates:
            clear.write_bytes(candidate)
            checked = subprocess.run(
                ["sqv", "--keyring", ring, "--signature-file", signature, clear],
                timeout=30, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            if checked.returncode == 0:
                plaintext = candidate
                break
        require(plaintext is not None, "Release.gpg does not match the signed Release metadata")
        compare_release(plaintext, files, now)
        candidate = temporary / "archive"
        published = {**files, f"{DIST}/Release": plaintext, f"{DIST}/InRelease": signed,
                     f"{DIST}/Release.gpg": detached}
        for name, content in published.items():
            dest = candidate / name
            dest.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            dest.write_bytes(content)
        candidate.rename(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("prepare", help="Write a Release file to stdout for independent review and signing")
    inspect = commands.add_parser("check", help="Compare proposed metadata with an independent local build")
    inspect.add_argument("release", type=Path, help="Release file awaiting an independent signature")
    finalize = commands.add_parser("assemble", help="Verify the signed metadata and stage the archive locally")
    finalize.add_argument("--keyring", type=Path, required=True, help="Independently trusted publisher certificate")
    finalize.add_argument("--inrelease", type=Path, required=True, help="Clearsigned Release metadata")
    finalize.add_argument("--release-gpg", type=Path, required=True,
                          help="Detached signature of the Release metadata")
    args = parser.parse_args()
    directory = ROOT / "out"
    require(directory.resolve() == directory and directory.is_dir(), "Build the guest tools in out/ first")
    now = datetime.now(timezone.utc)
    files = archive(directory)
    if args.action == "prepare":
        sys.stdout.buffer.write(metadata(files, now))
    elif args.action == "check":
        compare_release(read(args.release, 65536), files, now)
        print("Release metadata matches these guest packages. Publisher signature still required.")
    else:
        os.umask(0o022)
        print(assemble(directory, files, args.inrelease, args.release_gpg, args.keyring, now))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError) as error:
        sys.exit(f"APT channel stopped. {error}")
