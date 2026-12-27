"""Build a signed or explicitly unsigned development feed on the publishing host."""
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
from product_feed import Catalog, LIBRARIES, base_url, inspect
from stack import ARCHES, PRODUCTS, checksum, product_id, read_index, regular, require
from optional import APP_LIBS, CACHE, approved


def inputs(arch, publisher, source):
    require(arch in ARCHES and publisher is not None and publisher.is_absolute()
            and not publisher.resolve().is_relative_to(source.resolve()),
            "Use an independently trusted publisher keyring at an absolute path.")
    records = read_index(source, arch, regular(publisher))
    require("core" in records, "This delivery needs a signed Stack Installer for Blasto Core.")
    return records


def development_inputs(arch, pins, source):
    require(arch in ARCHES and source.is_dir() and not source.is_symlink(),
            "Use a separate development package directory.")
    require(pins.is_absolute() and not pins.resolve().is_relative_to(source.resolve())
            and regular(pins).stat().st_size <= 4096,
            "Provide a separate, reviewed development SHA256SUMS file by absolute path.")
    records = {}
    lines = pins.read_text(encoding="ascii").splitlines()
    require(0 < len(lines) <= len(PRODUCTS), "Invalid number of development checksums.")
    for line in lines:
        entry = re.fullmatch(r"([0-9a-f]{64})  ([a-z-]+_(?:amd64|arm64)\.deb)", line)
        require(entry, "Expected a SHA-256 digest, two spaces and a product filename.")
        digest, filename = entry.groups()
        name = product_id(filename, arch)
        require(name not in records, "Duplicate development checksum.")
        records[name] = digest, regular(source / filename)
    require("core" in records, "Development setup requires Stack Installer for Core.")
    require(set(source.iterdir()) == {file for _, file in records.values()},
            "Keep only the pinned packages in the development directory.")
    return records


def catalog(arch, url, publisher, source, *, publish=None, development=None):
    base_url(url)
    if development is None:
        records = inputs(arch, publisher, source)
    else:
        require(publisher is None, "Choose either a publisher or unsigned development checksums.")
        records = development_inputs(arch, development, source)
    entries = {}
    # Hash and inspect the same private copy, even if a source file changes.
    with tempfile.TemporaryDirectory() as tmp:
        def add(name, digest, path):
            file = Path(tmp) / "package.deb"
            shutil.copyfile(regular(path), file)
            entries[name] = inspect(file, name, arch, digest)
            if publish is not None:
                destination = publish / (digest + ".deb")
                with file.open("rb") as src, destination.open("xb") as dest:
                    shutil.copyfileobj(src, dest)
                require(checksum(destination) == digest, "Package changed while staging downloads.")
            file.unlink()

        for name, (digest, path) in records.items():
            add(name, digest, path)
        needed = {lib for item in entries.values() for lib in item.libraries}
        require(LIBRARIES == APP_LIBS.keys(), "Inconsistent library policy.")
        if needed:
            for digest, filename, _ in approved(arch, APP_LIBS):
                name = filename.split("_")[0]
                if name in needed:
                    add(name, digest, CACHE / ("app-runtime-" + arch) / filename)
    return Catalog(arch, url, entries, development=development is not None).validate(arch)


def publish(arch, url, publisher, source, target, *, development=None, preflight=None):
    require(not target.exists() and not target.is_symlink(), "Move the existing delivery aside first.")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp) / "delivery"
        archive = root / "downloads"
        archive.mkdir(parents=True)
        result = catalog(arch, url, publisher, source, publish=archive, development=development)
        if preflight is not None:
            preflight(result, archive)
        result.save(root / "products.json")
        root.rename(target)
    return result
