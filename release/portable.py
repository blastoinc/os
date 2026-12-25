"""Wrap a verified private preview in a single archive for another host."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
from tempfile import TemporaryDirectory
import zipfile

from source import require

DOCUMENTS = {"README.txt", "packages.tsv", "LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md",
             "inventory/binary-packages.tsv", "inventory/source-packages.tsv",
             "inventory/linked-sources.tsv", "inventory/summary.json"}
MANIFEST = "SHA256SUMS"
NOTICE = re.compile(r"inventory/notices/([0-9a-f]{64})\.txt")


def members(folder, iso, hashes, *, windows=False):
    """Accept exactly the kit just inspected. Never include neighbors or symlinks."""
    require(re.fullmatch(r"blasto-(?:core|desktop)-(?:amd64|arm64)\.iso", iso), "Invalid preview name")
    require(folder.is_dir() and folder.resolve() == folder, "Use a dedicated local preview folder")
    required = DOCUMENTS | {iso, MANIFEST}
    if windows:
        required.add("BlastoSetup.exe")
    files, directories = set(), set()
    for path in folder.rglob("*"):
        name = path.relative_to(folder).as_posix()
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            directories.add(name)
            continue
        require(stat.S_ISREG(info.st_mode) and info.st_size > 0 and info.st_nlink == 1,
                "Only nonempty regular files may enter a preview ZIP")
        notice = NOTICE.fullmatch(name)
        require(name in required or notice and hashes.get(name) == notice[1],
                "Unexpected preview file or changed notice")
        files.add(name)
    require(directories == {"inventory", "inventory/notices"} and required < files == hashes.keys(),
            "Incomplete preview or unexpected folder")
    rows = "".join(f"{hashes[n]}  {n}\n" for n in sorted(files - {MANIFEST})).encode()
    require(hashlib.sha256(rows).hexdigest() == hashes[MANIFEST], "Unexpected preview checksum list")
    return sorted(files)


def check(file, prefix, hashes):
    """Read every member back, including CRC and the original pre-copy digest."""
    expected = sorted(hashes)
    with zipfile.ZipFile(file) as archive:
        require(archive.namelist() == [f"{prefix}/{n}" for n in expected], "Unexpected ZIP entries")
        for info, name in zip(archive.infolist(), expected):
            method = zipfile.ZIP_STORED if name.endswith(".iso") else zipfile.ZIP_DEFLATED
            require(info.compress_type == method and stat.S_ISREG(info.external_attr >> 16)
                    and not info.flag_bits & 1, "Unexpected ZIP metadata")
            with archive.open(info) as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == hashes[name],
                        "The ZIP differs from the inspected preview")


def write(folder, iso, hashes, output, *, windows=False):
    """Stage next to the destination and publish only after the final readback passes."""
    prefix = Path(iso).stem + ("-windows" if windows else "-preview")
    require(output.name == prefix + ".zip", "Unexpected preview ZIP destination")
    names = members(folder, iso, hashes, windows=windows)
    with TemporaryDirectory(dir=output.parent) as temp:
        package(folder, iso, names, prefix, hashes, Path(temp) / "kit.zip", output)


def package(folder, iso, names, prefix, hashes, candidate, output):
    try:
        with zipfile.ZipFile(candidate, mode="x", allowZip64=False) as archive:
            for name in names:
                path = folder / name
                info = zipfile.ZipInfo(f"{prefix}/{name}")
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.compress_type = zipfile.ZIP_STORED if name == iso else zipfile.ZIP_DEFLATED
                with open(path, "rb", opener=no_links) as source, archive.open(info, "w") as target:
                    shutil.copyfileobj(source, target, length=1024 * 1024)
        check(candidate, prefix, hashes)
        os.link(candidate, output)
    except (zipfile.BadZipFile, zipfile.LargeZipFile) as error:
        raise ValueError(f"Cannot create a verified portable ZIP. {error}") from error


def no_links(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW)
