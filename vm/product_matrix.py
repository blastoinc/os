"""Optional offline check for a publisher's freshly verified Desktop feed."""
import fcntl
from itertools import combinations
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
for folder in ("apps", "recovery", "installer", "release"):
    sys.path.insert(0, str(ROOT / folder))
import inventory
from checkpoints import Refused
from product_feed import package_id
import products
from stack import ARCHES, PRODUCTS, Package, checksum, regular, require


def desktop(folder, cpu, scratch):
    """Copy just the status data from a clean, powered-off local Desktop build."""
    require(cpu in ARCHES and folder.resolve() == folder and folder.is_dir(),
            "Build the local Desktop guest and manifest first.")
    with (folder / "vm.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        inventory.verify(folder, "desktop", cpu)
        disk = folder / "desktop.qcow2"
        image = scratch / "system.img"
        inventory.capture("qemu-img", "convert", "--image-opts", "-O", "raw",
                          "driver=raw,offset=134217728,file.driver=qcow2,file.file.driver=file,file.file.filename=" +
                          str(disk).replace(",", ",,"), image)
        inventory.capture("debugfs", "-R", "dump /var/lib/dpkg/status status", image, cwd=scratch)
        image.unlink()
        listing = (folder / "packages.tsv").read_text()
        packages = inventory.installed(scratch, listing, cpu)
        require(any(p.name == "lxqt-session" for p in packages), "Missing Desktop session.")
        inventory.verify(folder, "desktop", cpu)
    return regular(scratch / "status").read_bytes()


def packages(catalog, files):
    """Only accept the exact newly staged archives from the feed builder."""
    expected = {pin.digest + ".deb" for pin in catalog.entries.values()}
    require(files.is_dir() and files.resolve() == files and {p.name for p in files.iterdir()} == expected,
            "Incomplete or unexpected download files.")
    result = {}
    for name, pin in catalog.entries.items():
        path = regular(files / (pin.digest + ".deb"))
        require(path.stat().st_size == pin.size and checksum(path) == pin.digest, "Changed staged package.")
        result[name] = Package(path, pin.arch, pin.digest, pin.version, pin.kib)
    return result


def model(status, initial):
    """Model the completed first stage without unpacking a file or running a package script."""
    paragraphs = [status.rstrip(b"\n")]
    for name, item in sorted(initial.items()):
        data = subprocess.check_output(["dpkg-deb", "--field", item.file], stdin=subprocess.DEVNULL,
                                       stderr=subprocess.PIPE, timeout=30).rstrip(b"\n")
        headers = data.lower().splitlines()
        require(data and b"\r" not in data and b"\n\n" not in data and b"\0" not in data
                and not any(h.startswith(b"status:") for h in headers)
                and (b"package: " + package_id(name).encode()) in headers,
                "Cannot model the initial package metadata.")
        paragraphs.append(data + b"\nStatus: install ok installed")
    return b"\n\n".join(paragraphs) + b"\n\n"


def matrix(catalog, files, status, scratch):
    cpu = catalog.arch
    catalog.validate(cpu)
    items = packages(catalog, files)
    clients = sorted((catalog.entries.keys() & PRODUCTS.keys()) - {"core"})
    first = catalog.subset(["core"]).entries
    root = scratch / "target"
    state = root / "var/lib/dpkg"
    state.mkdir(parents=True)
    database = state / "status"
    database.write_bytes(status)
    before = {(p.name, p.arch, p.version) for p in inventory.records(state, cpu)}
    require(before and not {n for n, _, _ in before}.intersection(package_id(k) for k in items),
            "Use a clean Desktop build without the selected packages or their staged libraries.")

    def check(names, label):
        selected = {package_id(n): items[n] for n in sorted(names)}
        try:
            products.simulate(selected, cpu, root)
        except Refused as exc:
            raise ValueError("Offline APT simulation failed for " + label + ". " + str(exc)) from exc

    check(first, "Stack Installer")
    database.write_bytes(model(status, {n: items[n] for n in first}))
    after = {(p.name, p.arch, p.version) for p in inventory.records(state, cpu)}
    additions = {(package_id(n), cpu, items[n].version) for n in first}
    require(after == before | additions, "The simulated package set differs from Stack Installer and its libraries.")
    count = 0
    for size in range(1, len(clients) + 1):
        for group in combinations(clients, size):
            remaining = catalog.subset(["core", *group]).entries.keys() - first.keys()
            check(remaining, ", ".join(group))
            count += 1
    require(packages(catalog, files) == items, "The staged feed changed during checks.")
    return count


def preflight(catalog, files):
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp).resolve()
        status = desktop(ROOT / "out" / ("desktop-" + catalog.arch), catalog.arch, scratch)
        count = matrix(catalog, files, status, scratch)
    print(f"Offline APT accepted Stack Installer and {count} client combinations for {catalog.arch}.")
    print("Simulation only. No products, services or trials started.")
