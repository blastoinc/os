"""Make a private, offline comparison page for previously verified preview ZIPs."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "live"))
sys.path.insert(0, str(ROOT / "release"))
import portable
from source import require

NAME = re.compile(r"blasto-(desktop|core)-(arm64|amd64)-preview\.zip")
SHA = re.compile("[a-f0-9]{64}")
# Web Crypto takes a complete buffer. Keep this tool for the small standard builds.
MAX_FILE = 1024 ** 3
MAX_LIST = 1024 ** 2


def digest(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect(file, prefix, iso, expected):
    """Verify the standard kit without extracting or running any archive member."""
    manifest = portable.MANIFEST
    with zipfile.ZipFile(file) as archive:
        infos = archive.infolist()
        require(len(infos) <= 4096 and not archive.comment, "Unexpected preview metadata")
        require(all(i.filename == i.orig_filename and not i.extra and not i.comment and i.file_size > 0
                    for i in infos), "Unexpected ZIP entry")
        require(sum(i.file_size for i in infos) <= MAX_FILE, "Unpacked kit exceeds 1 GiB")
        required = portable.DOCUMENTS | {iso}
        names = {i.filename.removeprefix(prefix + "/") for i in infos}
        require(len(names) == len(infos) and required | {manifest} < names, "Incomplete preview")
        require(all(portable.NOTICE.fullmatch(n) for n in names - required - {manifest}),
                "Unexpected preview file")
        info = archive.getinfo(f"{prefix}/{manifest}")
        require(info.file_size <= MAX_LIST, "Oversized checksum list")
        data = archive.read(info)
        hashes = {}
        for line in data.decode("ascii").splitlines():
            value, _, name = line.partition("  ")
            require(SHA.fullmatch(value) and name in names and name != manifest and name not in hashes,
                    "Invalid preview checksum list")
            notice = portable.NOTICE.fullmatch(name)
            require(not notice or value == notice[1], "Wrong notice checksum")
            hashes[name] = value
        require(hashes.keys() == names - {manifest} and hashes[iso] == expected,
                "The ISO checksum or file list differs")
        require(data == "".join(f"{hashes[n]}  {n}\n" for n in sorted(hashes)).encode("ascii"),
                "Unexpected checksum order or line endings")
        hashes[manifest] = hashlib.sha256(data).hexdigest()
        size = archive.getinfo(f"{prefix}/{iso}").file_size
    portable.check(file, prefix, hashes)
    return size


def identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def measure(path, zip_hash, iso_hash):
    match = NAME.fullmatch(path.name)
    require(match and SHA.fullmatch(zip_hash) and SHA.fullmatch(iso_hash) and zip_hash != iso_hash,
            "Use a standard ZIP name and both original lowercase SHA-256 values")
    edition, arch = match.groups()
    iso = f"blasto-{edition}-{arch}.iso"
    path = path.absolute()
    require(path.resolve() == path and path.is_file(), "Use a local ZIP without symbolic links")
    with open(path, "rb", opener=portable.no_links) as file:
        before = os.fstat(file.fileno())
        require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= MAX_FILE,
                "Use a nonempty standard preview up to 1 GiB")
        require(digest(file) == zip_hash, "The ZIP differs from the builder's SHA-256")
        file.seek(0)
        size = inspect(file, path.stem, iso, iso_hash)
        require(identity(before) == identity(os.fstat(file.fileno())) == identity(path.stat(follow_symlinks=False)),
                "The ZIP changed while reading it")
    return {"edition": edition, "arch": arch,
            "zip": {"name": path.name, "size": before.st_size, "sha256": zip_hash},
            "iso": {"name": iso, "size": size, "sha256": iso_hash}}


def svg(path):
    encoded = base64.b64encode((ROOT / path).read_bytes()).decode("ascii")
    return "data:image/svg+xml;base64," + encoded


def page(kits):
    require(1 <= len(kits) <= 4, "Supply one to four kits")
    require(len({Path(k[0]).name for k in kits}) == len(kits), "List each kit only once")
    require(len({h for _, *pair in kits for h in pair}) == 2 * len(kits), "Repeated checksum")
    # Only fixed names, bounded integers and literal digest characters enter the HTML.
    records = [measure(Path(name), z, i) for name, z, i in sorted(kits)]
    template = (ROOT / "release/preview-page.html").read_text(encoding="utf-8")
    script = (ROOT / "release/preview-page.js").read_text(encoding="utf-8")
    script = script.replace("/* INPUT */[]", json.dumps(records, sort_keys=True, separators=(",", ":")))
    csp = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")
    text = template.replace("@@SCRIPT@@", script).replace("@@HASH@@", csp)
    text = text.replace("@@BRAND@@", svg("branding/blasto-lockup-dark.svg"))
    text = text.replace("@@SCENE@@", svg("desktop/horizon.svg"))
    require("@@" not in text and text.count("<script>") == 1, "Incomplete comparison page")
    return text.encode("utf-8")


def write(output, kits):
    output = output.absolute()
    require(output.suffix == ".html" and output.parent.is_dir() and output.parent.resolve() == output.parent,
            "Choose a new HTML file in a local directory without symbolic links")
    require(not output.exists() and not output.is_symlink(), "Choose a new filename")
    data = page(kits)
    with TemporaryDirectory(dir=output.parent) as stage:
        temp = Path(stage) / "comparison.html"
        with temp.open("xb") as file:
            os.fchmod(file.fileno(), 0o600)
            file.write(data)
        os.link(temp, output)
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--kit", action="append", nargs=3, required=True,
                        metavar=("ZIP", "ZIP_SHA256", "ISO_SHA256"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        require(os.geteuid() != 0, "Use an unprivileged build account")
        print("Private comparison page SHA-256", write(args.output, args.kit))
    except (ValueError, KeyError, OSError, RuntimeError, EOFError, zipfile.BadZipFile) as error:
        sys.exit(f"Comparison page stopped. {error}")
