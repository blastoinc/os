"""Exercise selection and the same package planning used by a live installer."""
from dataclasses import replace
from pathlib import Path
import os
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from feed_fixture import CLIENTS, ROOT, feed, inputs
from setup_fixture import products, Refused
import delivery
from client import download_review, edit_products
from stack_gate import SERVICES, route


def native(arch, name):
    prefix = [] if arch == "amd64" else ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")]
    return (*prefix, ROOT / "out" / f"{name}-{arch}")


def populate(root, arch):
    for path, data in inputs(arch).items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    return feed.Catalog.load(root / "delivery/products.json", arch)


def storage_review(arch, root, disk, catalog, gate, case, transfers):
    """Exercise the live planner and APT against real, data-only archives."""
    import engine_setup_fixture
    import home_bundle_fixture
    import home_choice
    engine, home = delivery.engine_setup, delivery.home_setup
    docker, storage, live = [root / name for name in ("docker", "storage", "live")]
    for folder in (docker, storage, live):
        folder.mkdir()
    for name in ("cryptsetup", "libcryptsetup.so.12"):
        (live / name).touch()
    rows, _ = home_bundle_fixture.example(root, storage, arch, 0)
    if case == 46:
        rows.pop()
    (live / "home.SHA256SUMS").write_text("".join(f"{digest}  {name}\n" for digest, name, _ in rows))
    actions = {} if case in (40, 42, 43, 44, 45) else {"vibe": "install"}
    docker_enabled = case in (41, 42, 47)
    disk.size = (8 if case == 44 else 12) * 1024**3
    if case == 42:
        disk.profile, catalog = "core", None
    if case == 45:
        # Enough for an ordinary disk, insufficient once a third is reserved for home.
        products.os.statvfs.return_value.f_blocks = 20 + 1792 * 1024
    with patch.object(home_choice, "POLICY", native(arch, "home-action")), \
            patch.object(home, "MEDIA", storage), patch.object(home, "SERVICE", live), \
            patch.object(engine, "MEDIA", docker), patch.object(engine, "SERVICE", live), \
            patch.object(engine, "POLICY", native(arch, "engine-choice")):
        if docker_enabled:
            engine_setup_fixture.data(arch, root, 0)
        try:
            order = delivery.review(actions, False, disk, arch, catalog, docker_enabled,
                                    "preview" if case == 43 else "review" if case == 47 else "owner",
                                    encrypted=1 if case == 48 else True, gate=gate,
                                    policy=native(arch, "app-choice"), estimator=native(arch, "transaction"))
        finally:
            assert not transfers
        assert order.system_mib == 8192 and order.storage.keys() == home.NAMES
        assert order.engine.keys() == (engine.NAMES if docker_enabled else set())
        if case == 47:
            assert order.decision == "review-stack" and order.summary()["clients"] == ["vibe"]
            return 3
        plan = delivery.resolve(order, arch, root, lambda msg: None)
        assert plan.system_mib == 8192 and plan.docker == docker_enabled
        wanted = home.NAMES.union(order.engine)
        if actions:
            initial = (*catalog.entries["core"].libraries, "core")
            assert transfers == [catalog.entries[n].digest + ".deb" for n in initial]
            assert plan.followup == catalog.subset({"core", "vibe"})
            wanted = wanted.union(feed.package_id(n) for n in initial)
        else:
            assert not (transfers or plan.followup or order.summary())
        assert set(plan.files) == wanted == {n for step, n in plan.steps if step == "Conf"}
        return 4 if actions else 1


def live(root, arch, case, *, development=False, approval=False):
    catalog = replace(populate(root, arch), development=development)
    service, base = root / "service", root / "base"
    service.mkdir()
    for name in ("stack.py", "stack_gate.py", "product_feed.py"):
        shutil.copyfile(ROOT / "apps" / name, service / name)
    shutil.copyfile(ROOT / "installer/blasto-products", service / "blasto-products")
    (base / "var/lib/dpkg").mkdir(parents=True)
    (base / "var/lib/dpkg/status").touch()
    disk = SimpleNamespace(profile="core" if case in (9, 23) else "desktop",
                           size=1 if case == 12 else 8 * 1024**3)
    file = service / "products.json"
    if case not in (0, 1, 2, 3, 22):
        catalog.save(file)
    if case == 21:
        file.write_text("{}")
    if case == 24:
        file.rename(service / "other")
        file.symlink_to("other")
    if case == 35:
        (service / "product-test-ca.pem").write_text("public test CA")
    if case == 36:
        path = service / "stack_gate.py"
        path.rename(service / "other")
        path.symlink_to("other")
    gate = native(arch, "stack-action")
    transfers = []

    def fetch(url, size, output, ca):
        name = output.name
        assert url == catalog.url + "/" + name
        assert ca == (service / "product-test-ca.pem" if case == 35 else None)
        transfers.append(name)
        if case in (18, 33):
            raise OSError("offline")
        shutil.copyfile(root / "delivery/downloads" / name, output)
        if case == 19 and name == catalog.entries["core"].digest + ".deb":
            output.write_bytes(b"x" * size)

    with patch.object(delivery, "SERVICE", service), patch.object(products, "BASE", base), \
            patch.object(delivery, "GATE", (service / "absent" if case == 20 else gate[-1],)), \
            patch.object(delivery, "route", lambda command, *args: route(gate, *args)), \
            patch.object(feed, "transfer", fetch), \
            patch.object(products.os, "statvfs", return_value=SimpleNamespace(
                f_blocks=100, f_bavail=10**7, f_bfree=80, f_frsize=4096)):
        available, warning = delivery.catalogue(disk.profile, arch)
        if case >= 40:
            return storage_review(arch, root, disk, available, gate, case, transfers)
        if case in (21, 22, 23, 24):
            assert available is None
            return 5 if warning else 6
        if case == 10:
            available = populate(root / "foreign", "arm64" if arch == "amd64" else "amd64")
        choices = {0: {}, 1: {"vibe": "link"}, 3: {"core": "install"}, 5: {"vibe": "install", "pulse": "install"},
                   6: {"core": "install"}, 7: {}, 8: {"node": "link"}, 14: {p: "install" for p in CLIENTS},
                   15: {"vibe": "install-link", "bots": "link"}, 16: {"core": "install"},
                   27: {"core": "link"}, 29: {"/tmp/other.deb": "install"},
                   32: {"vibe": "install", "core": "install"}, 37: {"bots": "link"}}
        if development:
            assert feed.UNSIGNED in warning
        actions = choices.get(case, {"core" if case == 39 else "vibe": "install"})
        login = "review" if case in (4, 5, 6, 17, 38, 39) else ("preview" if case == 11 else "owner")
        review = delivery.review(actions, 14 if case == 30 else case == 15, disk, arch, available,
                                 1 if case == 31 else False, login, gate=gate,
                                 policy=native(arch, "app-choice"), estimator=native(arch, "transaction"))
        assert not transfers
        selected = {p for p, action in actions.items() if action.startswith("install")}
        links = {p for p, action in actions.items() if action.endswith("link")}
        assert review.selection.apps.keys() == selected and review.selection.links.keys() == links
        if review.decision == "review-stack" and case != 17:
            summary = review.summary()
            assert summary["development"] is development
            assert summary["services"] == SERVICES and set(summary["clients"]) == selected - {"core"}
            assert summary["bytes"] == sum(p.size for p in catalog.subset(["core"]).entries.values())
            if case in (38, 39):
                original = {"downloads": summary, "disk": "vda", "products": available.entries}
                fresh = edit_products(original)
                assert download_review(original) and fresh["disk"] == original["disk"]
                assert fresh["products"] == original["products"]
                if not download_review(fresh) and fresh["downloads"] is None:
                    return 1
            return 3
        if case in (33, 34):
            return boundary(root, arch, disk, review, case)
        messages = []
        try:
            plan = delivery.resolve(review, arch, root, messages.append, development=approval)
        finally:
            if approval is not bool(development and selected):
                assert not transfers
        if development and selected:
            assert feed.UNSIGNED in messages[0]
        assert plan.links == review.selection.links and plan.trial == (case == 15)
        if not selected:
            assert not (plan.apps or plan.files or plan.followup or transfers or review.summary())
            delivery.install_followup(root, plan)
            assert not (root / "usr").exists()
            return 2 if plan.links else 1
        initial = (*catalog.entries["core"].libraries, "core")
        assert transfers == [catalog.entries[n].digest + ".deb" for n in initial]
        assert set(plan.apps) == {"core"} and set(plan.files) == {feed.package_id(n) for n in initial}
        assert {name for step, name in plan.steps if step == "Conf"} == set(plan.files)
        assert plan.followup == catalog.subset(selected | {"core"})
        if case in (25, 26, 28, 35):
            return menu(root, arch, plan, case)
        return 4


def menu(root, arch, plan, case):
    target = root / "target"
    cli = target / "usr/bin/blasto-stack"
    cli.parent.mkdir(parents=True)
    (target / "usr/lib").mkdir()
    if case != 26:
        cli.touch()
        cli.chmod(0o755)
    launcher = cli.parent / "blasto-products"
    if case == 28:
        launcher.write_text("preserve")
    try:
        delivery.install_followup(target, plan)
    finally:
        if case == 28:
            assert launcher.read_text() == "preserve"
    folder = target / "usr/lib/blasto-products"
    assert feed.Catalog.load(folder / "products.json", arch) == plan.followup
    assert (folder / "product-test-ca.pem").exists() == (case == 35)
    assert os.access(launcher, os.X_OK) and os.access(folder / "stack-action", os.X_OK)
    entry = (target / "usr/local/share/applications/blasto-products.desktop").read_text()
    assert "Exec=/usr/bin/blasto-products\n" in entry and "Terminal=true\n" in entry
    assert not list(target.rglob("*.deb"))
    return 7


def boundary(root, arch, disk, order, case):
    def staging(**kwargs):
        return TemporaryDirectory(dir=root)

    with patch.object(delivery.tempfile, "TemporaryDirectory", staging), \
            patch.object(delivery, "review", return_value=order):
        try:
            with delivery.confirmed({}, False, disk, arch, False, "owner", lambda msg: None) as plan:
                assert plan.followup is not None
                raise OSError("simulated write failure")
        except delivery.BeforeWrite as exc:
            assert "Disk unchanged" in str(exc)
            return 8
        except OSError as exc:
            assert str(exc) == "simulated write failure"
            return 9


def exercise(arch, case):
    with TemporaryDirectory() as tmp:
        try:
            return live(Path(tmp), arch, case)
        except (Refused, ValueError, OSError):
            return 0
