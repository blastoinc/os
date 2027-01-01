"""Preserve or verify selected Debian source files for local distribution review."""
import argparse
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import lzma
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
from source_review import ARCHIVES, MIRROR, SHA, build, download, ordinary, require, rows

HEADER = "source\tversion\tsuite\tsha256\tbytes\turl"


def choose(report, selection):
    """Use only data generated inside this invocation from authenticated indexes."""
    wanted = set(selection)
    require(len(selection) == len(wanted), "Choose each source at most once")
    chosen, paths = set(), {}
    text = [HEADER]
    for record in rows(report, "source-files.tsv", HEADER):
        name, version, suite, checksum, size, url = record
        if wanted and name not in wanted:
            continue
        path = url.removeprefix(MIRROR)
        require(suite in ARCHIVES and url.startswith(MIRROR + ARCHIVES[suite] + "/pool/") and
                all(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_+.~-]*", part) for part in path.split("/")) and
                SHA.fullmatch(checksum) and int(size) > 0, "Invalid source path")
        require(paths.setdefault(path, (checksum, int(size))) == (checksum, int(size)),
                "Inconsistent source file")
        chosen.add(name)
        text.append("\t".join(record))
    require(paths and (not wanted or wanted == chosen), "Select only indexed Debian source package names")
    return paths, ("\n".join(text) + "\n").encode("utf-8")


def checked(file, checksum, size):
    ordinary(file, size)
    with file.open("rb") as stream:
        require(file.stat().st_size == size and hashlib.file_digest(stream, "sha256").hexdigest() == checksum,
                f"Changed source file {file.name}")


@contextmanager
def exclusive(cache):
    fd = os.open(cache, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def preserve(dest, paths, cache):
    """Retain verified cache entries after a failed attempt. Never replace a cached file."""
    cache.mkdir(exist_ok=True, mode=0o700)
    require(cache.resolve() == cache and cache.is_dir(), "Use an ordinary cache directory")
    require(cache.stat().st_dev == dest.stat().st_dev, "Keep the archive and cache on the same filesystem")
    with exclusive(cache), tempfile.TemporaryDirectory(dir=cache) as tmp:
        for number, (relative, (sha, length)) in enumerate(sorted(paths.items()), 1):
            blob = cache / sha
            if not os.path.lexists(blob):
                part = Path(tmp) / sha
                download(MIRROR + relative, part, length)
                checked(part, sha, length)
                part.chmod(0o400)
                os.link(part, blob)
                part.unlink()
            checked(blob, sha, length)
            file = dest / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            os.link(blob, file)
            if number % 100 == 0:
                print(f"Checked {number}/{len(paths)} source files", flush=True)


def verify(folder, paths, table, checksums, *, descriptions=False):
    require(folder.resolve() == folder and folder.is_dir(), "Use a local source archive directory")
    expected = set(paths) | {"source-files.tsv", "SHA256SUMS"}
    parents = {parent for name in paths for parent in Path(name).parents}
    found = set()
    pending = [folder]
    while pending:
        for path in pending.pop().iterdir():
            require(not path.is_symlink(), "Unexpected symbolic link in source archive")
            relative = path.relative_to(folder)
            if path.is_dir():
                require(relative in parents, "Unexpected archive directory")
                pending.append(path)
            else:
                require(path.is_file(), "Expected an ordinary source file")
                found.add(str(relative))
    require(found == expected, "Unexpected or missing archived source files")
    for file, body in (("source-files.tsv", table), ("SHA256SUMS", checksums)):
        require(ordinary(folder / file, len(body)).read_bytes() == body, "Unexpected source file manifest")
    for path, (sha, size) in paths.items():
        checked(folder / path, sha, size)
    if descriptions:
        from source_description import check
        total = check(folder, table)
        suffix = '' if total == 1 else 's'
        print(f"Matched {total} Debian source description{suffix} to the indexed components.", flush=True)


def publish(candidate, output):
    """Use Linux RENAME_NOREPLACE even if a competing process creates an empty folder."""
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    at_fdcwd, no_replace = -100, 1
    if rename(at_fdcwd, os.fsencode(candidate), at_fdcwd, os.fsencode(output), no_replace):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def archive(folders, indexes, output, selection, fetch, cache, *, descriptions=False):
    # Never read download locations from the caller's TSV file or a previous
    # archive. Re-run Debian verification and regenerate the file list first.
    require(output.parent.resolve() == output.parent and output.name not in ("", ".", ".."),
            "Use a local source archive path")
    require(indexes is not None, "Provide signed indexes for offline source selection")
    if fetch:
        require(output != cache and not output.is_relative_to(cache), "Keep new archives outside the cache")
        require(not os.path.lexists(output), "Use a new source archive directory")
    with tempfile.TemporaryDirectory() as temp:
        report = Path(temp) / "review"
        result = build(folders, indexes, report)
        require(result["unresolved"] == 0, "Resolve missing Debian versions before source collection")
        paths, table = choose(report, selection)
    checksums = "".join(f"{sha}  {path}\n" for path, (sha, _) in sorted(paths.items())).encode("ascii")
    if fetch:
        with tempfile.TemporaryDirectory(dir=output.parent) as work:
            candidate = Path(work) / "sources"
            candidate.mkdir()
            preserve(candidate, paths, cache)
            (candidate / "source-files.tsv").write_bytes(table)
            (candidate / "SHA256SUMS").write_bytes(checksums)
            verify(candidate, paths, table, checksums, descriptions=descriptions)
            publish(candidate, output)
    else:
        verify(output, paths, table, checksums, descriptions=descriptions)
    return len(paths), sum(size for _, size in paths.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, nargs="+", help="The same image inventories used for source review")
    parser.add_argument("--indexes", required=True, type=Path, help="Signed source review indexes")
    parser.add_argument("--archive", required=True, type=Path, help="Local output directory")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--package", action="append", default=[], help="An exact source name, repeat as needed")
    scope.add_argument("--all", action="store_true", help="All indexed Debian sources for these inventories")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--fetch", action="store_true", help="Download and check the selected source files")
    action.add_argument("--verify", action="store_true", help="Recheck the archive without downloading")
    parser.add_argument("--check-descriptions", action="store_true",
                        help="Compare each .dsc with the exact indexed source version and components")
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Use an unprivileged build account")
    os.umask(0o077)
    (ROOT / "out").mkdir(exist_ok=True)
    total, size = archive(args.inventory, args.indexes, args.archive.absolute(), args.package,
                          args.fetch, ROOT / "out/source-cache", descriptions=args.check_descriptions)
    print(f"Verified {total} files, {size} bytes. Debian sources only. Distribution review still required.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, lzma.LZMAError,
            subprocess.SubprocessError) as error:
        sys.exit(f"Source archive stopped. {error}")
