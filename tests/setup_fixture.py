"""Test setup choices without executing package scripts, opening URLs or touching disks."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from stack_fixture import fixture, FIXTURES, ROOT, stack

sys.path.insert(0, str(ROOT / "installer"))
sys.path.insert(0, str(ROOT / "recovery"))
from checkpoints import Refused
import products
import rollback


def dispatch(scenario):
    service = runpy.run_path(str(ROOT / "installer/action"))
    action = "restore" if scenario in (17, 19) else "checkpoints"
    response = {"action": action, "confirmation": "RESTORE disk selected", "apps": {}, "trial": False}
    if scenario == 18:
        response["apps"] = {"vibe": "install"}
    if scenario == 19:
        response["trial"] = True
    if scenario == 20:
        response.update(action="preview", trial_days=14)
    disk = object()
    output = StringIO()
    with patch.object(rollback, "inventory", return_value={"records": []}) as listed, \
            patch.object(rollback, "restore", return_value="previous") as restored, redirect_stdout(output):
        try:
            service["dispatch"](response, disk)
        except Refused:
            listed.assert_not_called()
            restored.assert_not_called()
            return 1
        result = json.loads(output.getvalue())
        if result == {"records": []}:
            listed.assert_called_once_with(disk)
            restored.assert_not_called()
            return 7
        if result == {"previous": "previous"}:
            restored.assert_called_once_with(disk, response["confirmation"])
            listed.assert_not_called()
            return 8
        raise AssertionError(result)


def package(work, target, name, arch, dep="", pre=""):
    # Synthetic payloads for the isolated solver and dpkg tests. No package scripts.
    root = work / (name + "-input")
    control = root / "DEBIAN/control"
    control.parent.mkdir(parents=True)
    control.parent.chmod(0o755)
    control.write_text(f"""Package: {name}
Version: 1
Architecture: {arch}
Installed-Size: 1
Maintainer: Fixture <test@example.invalid>
Description: Synthetic dependency
""" + (f"Depends: {dep}\n" if dep else "") + (f"Pre-Depends: {pre}\n" if pre else ""))
    file = target / f"{name}_1_{arch}.deb"
    data = root / "usr/share/blasto-test" / name
    data.parent.mkdir(parents=True)
    data.write_text(name)
    # Use the test user's own uid/gid for this unprivileged, temporary database.
    subprocess.run(["dpkg-deb", "--build", root, file],
                   capture_output=True, check=True, timeout=30)
    return stack.Package(file, arch, stack.checksum(file), "1", 1)


def dependencies(case, work, libraries, inventory, arch):
    deps = "blasto-no-such-library" if case == 9 else "libnss3, libnotify4"
    inventory["vibe"] = package(work, work, "vibe-desktop", arch, deps)
    library_cpu = {"amd64": "arm64", "arm64": "amd64"}[arch] if case == 13 else arch
    lines = []
    for name in ("libnss3", "libnotify4"):
        item = package(work, libraries, name, library_cpu)
        lines.append(f"{item.digest}  {item.file.name}")
    (libraries / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    if case == 11:
        with item.file.open("ab") as dest:
            dest.write(b"altered")
    elif case == 12:
        item.file.unlink()


def configure_fixture(plan, work, arch, expected_links=None):
    """Exercise real unpack and configure operations in a temporary database."""
    root = work / "disposable"
    db = root / "var/lib/dpkg"
    db.mkdir(parents=True)
    (db / "status").touch()
    command = ["dpkg", "--force-not-root", f"--root={root}", f"--log={work}/dpkg.log"]
    if arch != subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip():
        subprocess.run([*command, "--add-architecture", arch], check=True, capture_output=True)
    policy = root / "usr/sbin/policy-rc.d"
    policy.parent.mkdir(parents=True)

    def offline(args, **kwargs):
        # Substitute only the privileged namespace setup and root ownership.
        # Run the exact dpkg operations produced by the installer.
        prefix = ["unshare", "--net", "--pid", "--fork", "--kill-child",
                  f"--mount-proc={root}/proc", "--", "dpkg", f"--root={root}"]
        assert args[:len(prefix)] == prefix
        assert policy.is_file() and policy.read_text().endswith("exit 101\n")
        assert kwargs["env"]["DEBIAN_FRONTEND"] == "noninteractive"
        return subprocess.run([*command, *args[len(prefix):]], **kwargs)

    proxy = SimpleNamespace(run=offline, check_output=subprocess.check_output, DEVNULL=subprocess.DEVNULL)
    with patch.object(products, "subprocess", proxy):
        products.apply(root, plan, lambda message: None)
    assert not policy.exists()
    result = subprocess.check_output(
        ["dpkg-query", f"--admindir={db}", "-W", "-f=${Package} ${Status}\n"], text=True)
    assert sorted(result.splitlines()) == sorted(f"{name} install ok installed" for name in plan.files)
    for name in plan.files:
        assert (root / "usr/share/blasto-test" / name).read_text() == name
    if expected_links is not None:
        entries = {file.name: file.read_text() for file in root.rglob("*.desktop")}
        assert set(entries) == {f"blasto-{name}-setup.desktop" for name in expected_links}
        for name, url in expected_links.items():
            lines = entries[f"blasto-{name}-setup.desktop"].splitlines()
            assert [line for line in lines if line.startswith("Exec=")] == [f'Exec=/usr/bin/xdg-open "{url}"']
        return 10
    return 9


def malformed(arch, case):
    lines = ["Inst pulse-desktop", "Conf pulse-desktop", "Inst vibe-desktop", "Conf vibe-desktop"]
    if case == 28:
        lines[0], lines[1] = lines[1], lines[0]
    elif case == 29:
        lines.append(lines[-1])
    elif case == 30:
        lines.pop()
    elif case == 31:
        lines.insert(0, "Remv base-files")
    elif case == 32:
        lines[0] += ":" + ("arm64" if arch == "amd64" else "amd64")
    elif case == 33:
        lines.append("Inst other-desktop")
    try:
        products.operations("\n".join(lines), {"pulse-desktop", "vibe-desktop"}, arch)
    except Refused:
        return 1
    raise AssertionError("Malformed APT plan accepted")


def exercise(arch, case):
    if 28 <= case <= 33:
        return malformed(arch, case)
    if 16 <= case <= 20:
        return dispatch(case)
    prefix = [] if arch == "amd64" else ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")]
    tools = ROOT / "out"
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        bundle, libraries = work / "apps", work / "libs"
        base = work / "system"
        status = base / "var/lib/dpkg/status"
        status.parent.mkdir(parents=True)
        status.touch()
        libraries.mkdir()
        profile = "core" if case in (6, 24, 39) else "desktop"
        disk = SimpleNamespace(profile=profile, size=(1 if case in (8, 40) else 16) * 1024**3)
        actions = {
            0: {}, 1: {"command-center": "link", "bots": "link"},
            2: {}, 4: {"vibe": "install", "pulse": "install", "bots": "link"},
            5: {"bots": "install"}, 6: {}, 7: {}, 15: {}, 21: {"../untrusted.deb": "install"},
            22: {"vibe": "https://example.invalid"}, 23: {"pulse": "activate"}, 24: {},
        }.get(case, {"vibe": "install"})
        if case >= 34:
            actions = {36: {"bots": "install-link"}, 37: {"command-center": "install-link"},
                       35: {"vibe": "install-link", "pulse": "install-link"},
                       42: {"pulse": "install-link", "vibe": "install", "bots": "link"}
                       }.get(case, {"vibe": "install-link"})
        trial = 14 if case == 7 else case in (2, 4, 6, 35)
        if case not in (0, 1, 2, 6, 7, 24):
            fixture(work / "download", arch)
            stack.stage(work / "download", arch, FIXTURES / "publisher.asc", bundle)
        if case in (14, 15, 38):
            (bundle / f"vibe-desktop_{arch}.deb").write_bytes(b"wrong")
        with patch.object(products, "BUNDLE", bundle), patch.object(products, "RUNTIME", libraries), \
                patch.object(products, "BASE", base), patch.object(products.os, "statvfs",
                return_value=SimpleNamespace(f_blocks=4096, f_bfree=2048, f_frsize=1024**2)):
            inventory, warning = products.catalogue(profile, arch)
            if bool(warning) != (case in (14, 15, 38)):
                raise AssertionError(warning)
            if case in (34, 35, 42):
                # Use unprivileged data fixtures for the real dpkg database, as for Pre-Depends.
                for name in inventory:
                    inventory[name] = package(work, work, name + "-desktop", arch)
            if case == 37:
                inventory["command-center"] = inventory["vibe"]
            if case == 41:
                inventory["vibe"] = SimpleNamespace(arch="arm64" if arch == "amd64" else "amd64")
            if 9 <= case <= 13:
                dependencies(case, work, libraries, inventory, arch)
            if case in (25, 26, 27):
                pre = "libnotify4" if case == 27 else "pulse-desktop"
                inventory["vibe"] = package(work, work, "vibe-desktop", arch, pre=pre)
                if case == 25:
                    actions["pulse"] = "install"
                    inventory["pulse"] = package(work, work, "pulse-desktop", arch)
                elif case == 27:
                    item = package(work, libraries, "libnotify4", arch)
                    (libraries / "SHA256SUMS").write_text(f"{item.digest}  {item.file.name}\n")
            try:
                plan = products.prepare(actions, trial, disk, arch, inventory,
                                        policy=(*prefix, tools / f"app-choice-{arch}"),
                                        estimator=(*prefix, tools / f"transaction-{arch}"))
            except (Refused, ValueError, FileNotFoundError):
                return 1
        if case >= 34:
            packages = {"vibe-desktop"} if case == 34 else {"pulse-desktop", "vibe-desktop"}
            assert set(plan.files) == packages
            pages = {34: ["vibe"], 35: ["vibe", "pulse"], 42: ["pulse", "bots"]}[case]
            expected = {name: f"https://blasto.dev/trial/?plan={name}" for name in pages}
            if case == 35:
                expected["trial"] = "https://blasto.dev/trial/"
            return configure_fixture(plan, work, arch, expected)
        if case in (25, 27):
            assert [step[0] for step in plan.steps] == ["Inst", "Conf", "Inst", "Conf"]
            return configure_fixture(plan, work, arch)
        if plan.files:
            if set(plan.files) == {"vibe-desktop", "libnss3", "libnotify4"} and not plan.links:
                return 6
            if set(plan.files) == {"vibe-desktop"} and not plan.links and not plan.trial:
                return 4
            if (set(plan.files) == {"vibe-desktop", "pulse-desktop"} and plan.trial and
                    plan.links == {"bots": "https://blasto.dev/trial/?plan=bots"}):
                return 5
            raise AssertionError(plan)
        root = work / "target"
        products.apply(root, plan, lambda message: None)
        entries = {file.name: file.read_text() for file in root.rglob("*.desktop")}
        if not root.exists():
            return 0
        if entries.keys() == {"blasto-trial-setup.desktop"} and (
                'Exec=/usr/bin/xdg-open "https://blasto.dev/trial/"' in entries["blasto-trial-setup.desktop"]):
            return 3
        if (len(entries) == 2 and 'https://blasto.dev/#command-center"' in entries["blasto-command-center-setup.desktop"]
                and 'https://blasto.dev/trial/?plan=bots"' in entries["blasto-bots-setup.desktop"]):
            return 2
        raise AssertionError(entries)
