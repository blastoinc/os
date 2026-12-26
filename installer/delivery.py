"""Plan without networking. Fetch Stack only after confirmation. Defer clients to sign-in."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
import tempfile

from checkpoints import Refused, require
import engine_setup
import home_setup
import product_feed as feed
import products
from stack import POLICY, PRODUCTS, package_name, regular
from stack_gate import SERVICES, route

SERVICE = Path("/usr/lib/blasto-live")
GATE = ("/usr/lib/blasto/stack-action",)


class BeforeWrite(Refused):
    """An acquisition failure known to precede any disk writes."""


@dataclass(frozen=True)
class Review:
    selection: products.Plan
    catalog: object
    engine: dict
    decision: str
    storage: dict
    system_mib: int

    def summary(self):
        if self.catalog is None:
            return None
        stack = self.catalog.subset(["core"])
        return {"services": SERVICES, "development": self.catalog.development,
                "bytes": sum(p.size for p in stack.entries.values()),
                "clients": [p for p in PRODUCTS if p in self.catalog.entries and p != "core"]}


def catalogue(profile, arch):
    file = SERVICE / "products.json"
    if profile != "desktop" or (not file.exists() and not file.is_symlink()):
        return None, ""
    try:
        catalog = feed.Catalog.load(file, arch)
        warning = feed.UNSIGNED + " • Blasto downloads are for disposable VMs only."
        return catalog, warning if catalog.development else ""
    except (ValueError, OSError):
        return None, "The product catalog could not be verified. You can install offline or add links."


def review(actions, trial, disk, arch, catalog, docker, login="review", *,
           encrypted=False, gate=GATE, policy=(POLICY,), estimator=(products.ESTIMATOR,)):
    require(type(docker) is bool, "Invalid Docker choice.")
    require(type(encrypted) is bool and (not encrypted or login in ("review", "owner")),
            "Encrypted home requires a password-protected owner.")
    inventory = catalog.entries if catalog else {}
    order = products.select(actions, trial, disk.profile, arch, inventory, policy)
    decision = route(gate, "setup", len(order.apps), "core" in inventory, login)
    engine = engine_setup.packages(arch, login) if docker else {}
    requested = None
    if order.apps:
        require(catalog is not None and disk.profile == "desktop" and catalog.arch == arch,
                "No approved Core installer for this desktop.")
        requested = catalog.subset({"core", *order.apps})
    storage = home_setup.packages(arch) if encrypted else {}
    system_mib = home_setup.select(disk.size, len(storage)).system_mib if encrypted else 0
    local = {**engine, **storage}
    if requested or local:
        products.space(disk, {**(requested.entries if requested else {}), **local}, estimator,
                       system_mib=system_mib)
    if local:
        products.simulate(local, arch, products.BASE)
    return Review(order, requested, engine, decision, storage, system_mib)


def resolve(order, arch, folder, progress, *, development=False):
    requested = order.catalog
    require(type(development) is bool and (not development or (requested and requested.development)),
            "Development approval does not match the selected downloads.")
    files = {**order.engine, **order.storage}
    apps = {}
    if requested:
        require(order.decision == "download-stack", "Review cannot download products.")
        if requested.development:
            # Only a reviewed owner plan can reach this decision.
            decision = route(GATE, "development", len(order.selection.apps), "core" in requested.entries,
                             "owner", "allow-dev" if development else "none")
            require(decision == "allow-development", "Unsigned packages require explicit development approval.")
            progress(feed.UNSIGNED + " • Temporary test use only.")
        pin = requested.entries["core"]
        ca = SERVICE / "product-test-ca.pem"
        if not ca.exists():
            ca = None
        files.update(feed.download(requested, (*pin.libraries, "core"), folder, progress, ca=ca, memory=True))
        apps["core"] = files[package_name("core")]
        for name in ("blasto-products", "product_feed.py", "stack.py", "stack_gate.py"):
            regular(SERVICE / name)
        regular(Path(GATE[0]))
    else:
        require(order.decision == "offline" and not order.selection.apps, "Missing Core setup.")
    steps = products.simulate(files, arch, products.BASE) if files else ()
    return products.Plan(apps, order.selection.links, order.selection.trial, files, steps,
                         bool(order.engine), requested, system_mib=order.system_mib)


@contextmanager
def confirmed(actions, trial, disk, arch, docker, login, progress, *, encrypted=False, development=False):
    with tempfile.TemporaryDirectory(dir="/run", prefix="blasto-download-") as work:
        try:
            catalog, _ = catalogue(disk.profile, arch)
            order = review(actions, trial, disk, arch, catalog, docker, login, encrypted=encrypted)
            plan = resolve(order, arch, Path(work), progress, development=development)
        except (Refused, ValueError, OSError, subprocess.SubprocessError) as error:
            raise BeforeWrite(f"{error} Disk unchanged. Review your setup choices and try again.") from error
        # Errors after this point must never be reported as a safe preflight failure.
        yield plan


def install_followup(root, plan):
    if not plan.followup:
        return
    require(set(plan.apps) == {"core"}, "Missing Stack Installer.")
    require(regular(root / "usr/bin/blasto-stack").stat().st_mode & 0o001,
            "Missing Stack Installer executable.")
    directory = root / "usr/lib/blasto-products"
    directory.mkdir(mode=0o755)
    for name in ("stack.py", "stack_gate.py", "product_feed.py", "product-test-ca.pem"):
        source = SERVICE / name
        if name == "product-test-ca.pem" and not source.exists():
            continue
        shutil.copyfile(regular(source), directory / name)
        (directory / name).chmod(0o644)
    for src, target in [(Path(GATE[0]), directory / "stack-action"),
                        (SERVICE / "blasto-products", root / "usr/bin/blasto-products")]:
        with regular(src).open("rb") as source, target.open("xb") as output:
            shutil.copyfileobj(source, output)
        target.chmod(0o755)
    plan.followup.save(directory / "products.json")
    (directory / "products.json").chmod(0o644)
    menu = root / "usr/local/share/applications"
    menu.mkdir(parents=True, exist_ok=True)
    file = menu / "blasto-products.desktop"
    with file.open("x") as desktop:
        desktop.write("[Desktop Entry]\nType=Application\nName=Finish Blasto setup\n"
                      "Comment=Review Core and service setup before installing selected desktop apps\n"
                      "Exec=/usr/bin/blasto-products\nIcon=blasto-os\nTerminal=true\nCategories=System;\n")
    file.chmod(0o644)
