"""Build release pins from authenticated package files on the publishing host."""
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
from product_feed import Catalog, LIBRARIES, base_url, inspect
from stack import ARCHES, checksum, read_index, regular, require
from optional import APP_LIBS, CACHE, approved


def inputs(arch, publisher, source):
    require(arch in ARCHES and publisher.is_absolute()
            and not publisher.resolve().is_relative_to(source.resolve()),
            "Use an independently trusted publisher keyring at an absolute path.")
    records = read_index(source, arch, regular(publisher))
    require("core" in records, "This delivery needs a signed Stack Installer for Blasto Core.")
    return records


def catalog(arch, url, publisher, source, *, publish=None):
    base_url(url)
    records = inputs(arch, publisher, source)
    entries = {}
    # Never parse metadata from a changing input after checking its signature.
    # Keep the verified copy in private temporary host storage only.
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
    return Catalog(arch, url, entries).validate(arch)


def publish(arch, url, publisher, source, target):
    require(not target.exists() and not target.is_symlink(), "Move the existing delivery aside first.")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp) / "delivery"
        archive = root / "downloads"
        archive.mkdir(parents=True)
        result = catalog(arch, url, publisher, source, publish=archive)
        result.save(root / "products.json")
        root.rename(target)
    return result
