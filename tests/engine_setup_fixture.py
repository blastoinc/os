"""Check optional Docker setup in a temporary tree, with no host package changes."""
from contextlib import redirect_stderr
from io import StringIO
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from setup_fixture import products, Refused
from stack_fixture import fixture, FIXTURES, ROOT, stack
import engine_setup as engine

sys.path.insert(0, str(ROOT / "vm"))
import docker_bundle


def native(case):
    mode, action, count = (
        ("owner", "skip", 0), ("preview", "skip", 7), ("review", "install", 7),
        ("owner", "install", 7), ("preview", "install", 7), ("other", "install", 7),
        ("owner", "install", 0), ("owner", "install", 6), ("owner", "install", 8),
        ("owner", "trial", 7),
    )[case]
    value = subprocess.check_output([*engine.POLICY, action, mode, str(count)], timeout=15, text=True).strip()
    return {"skip": 0, "review-offline": 1, "install-offline": 2, "owner-required": 3,
            "missing-packages": 3, "unknown-action": 3}[value]


def data(arch, base, case):
    other = "arm64" if arch == "amd64" else "amd64"
    folder = base / "build"
    (folder / "DEBIAN").mkdir(parents=True)
    (folder / "DEBIAN").chmod(0o755)
    rows = []
    for name in sorted(engine.NAMES):
        sample = name == "docker.io"
        cpu = other if case == 36 and sample else arch
        package = "other" if case == 23 and sample else name
        size = 0 if case == 22 and sample else 10
        version = 2 if case == 21 and sample else 1
        need = "Depends: absent-library\n" if case == 30 and sample else ""
        (folder / "DEBIAN/control").write_text(
            f"Package: {package}\nVersion: {version}\nArchitecture: {cpu}\nInstalled-Size: {size}\n"
            f"{need}Maintainer: Installer Test <nobody@example.invalid>\nDescription: Test data only\n")
        file = engine.MEDIA / f"{name}_1_{other if case == 15 and sample else arch}.deb"
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", "-Znone", folder, file],
                       check=True, timeout=15, stdout=subprocess.DEVNULL)
        rows.append(f"{stack.checksum(file)}  {file.name}\n")
        if sample:
            if case == 14:
                file.unlink()
            elif case == 16:
                file.rename(base / "other")
                file.symlink_to(base / "other")
            elif case == 17:
                file.write_bytes(b"changed bytes")
                (engine.MEDIA / "SHA256SUMS").write_text(f"{stack.checksum(file)}  {file.name}\n")
    if case == 18:
        rows.append("bad\n")
    if case == 19:
        rows.append(rows[0])
    if case == 20:
        rows.pop()
    if case == 35:
        rows.append(" " * 4097)
    (engine.SERVICE / "docker.SHA256SUMS").write_text("".join(rows))
    if case != 24:
        for name in engine.REPORT:
            (engine.SERVICE / name).touch()


def exercise(arch, case):
    if 37 <= case <= 41:
        options = {37: ["--storage", "nvme"], 38: ["--kernel-recover"],
                   39: ["--profile", "desktop", "--test-trial-link", "vibe"],
                   40: ["--network-test", "isolated"],
                   41: ["--profile", "desktop", "--test-product", "vibe"]}
        main = runpy.run_path(str(ROOT / "tests/install-vm.py"))["main"]
        argv = ["install-vm.py", arch, "--install-docker", *options[case]]
        with patch.object(sys, "argv", argv), redirect_stderr(StringIO()) as err, \
                patch.object(Path, "mkdir", side_effect=AssertionError("Created a test folder")), \
                patch.object(subprocess, "Popen", side_effect=AssertionError("Started a VM")):
            try:
                main()
            except SystemExit as result:
                assert result.code == 2 and "error:" in err.getvalue()
                return 3
        raise AssertionError("Allowed an incompatible Docker setup test")
    assert docker_bundle.NAMES == engine.NAMES
    prefix = [] if arch == "amd64" else ["qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")]
    tools = ROOT / "out"
    with TemporaryDirectory() as tmp, patch.object(engine, "POLICY", (*prefix, tools / f"engine-choice-{arch}")), \
            patch.object(engine, "MEDIA", Path(tmp) / "media"), patch.object(engine, "SERVICE", Path(tmp) / "initrd"):
        if case < 10:
            return native(case)
        root = Path(tmp)
        engine.MEDIA.mkdir()
        engine.SERVICE.mkdir()
        if case in (25, 26):
            main = runpy.run_path(str(ROOT / "scripts/media-engine"))["main"]
            env = {} if case == 25 else {"BLASTO_INCLUDE_DOCKER": "0"}
            with patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["test", arch, "invalid"]):
                try:
                    main()
                except ValueError:
                    return 3
            return 0
        if case in (27, 28):
            request = dict(action="restore" if case == 27 else "preview", apps={}, confirmation="",
                           trial=False, docker=True if case == 27 else 1)
            service = runpy.run_path(str(ROOT / "installer/action"))
            try:
                service["dispatch"](request, object())
            except Refused:
                return 3
            raise AssertionError("Invalid Docker request accepted")
        if case not in (10, 33):
            data(arch, root, case)
        if case in (10, 11):
            return {None: 0, "1": 1}[engine.offer(arch)]
        if case < 25 or case in (35, 36):
            try:
                packages = engine.packages(arch, "preview" if case == 13 else "owner")
            except (Refused, ValueError):
                return 3
            assert packages.keys() == engine.NAMES
            return 2

        status = root / "var/lib/dpkg/status"
        status.parent.mkdir(parents=True)
        status.touch()
        disk = SimpleNamespace(profile="desktop" if case in (32, 34) else "core",
                               size=(1 if case == 31 else 16) * 1024**3)
        inventory, actions = {}, {}
        if case == 34:
            fixture(root / "input", arch)
            stack.stage(root / "input", arch, FIXTURES / "publisher.asc", root / "bundle")
            inventory = stack.packages(root / "bundle", arch)
            actions = {"vibe": "install", "bots": "link"}
        with patch.object(products, "BASE", root), patch.object(products.os, "statvfs",
                return_value=SimpleNamespace(f_blocks=4096, f_bfree=2048, f_frsize=1024**2)):
            try:
                plan = products.prepare(actions, case == 32, disk, arch, inventory, docker=case != 33,
                                        login="owner", policy=(*prefix, tools / f"app-choice-{arch}"),
                                        estimator=(*prefix, tools / f"transaction-{arch}"))
            except (Refused, ValueError):
                return 3
        if not plan.docker:
            assert not plan.files
            return 0
        assert plan.files.keys() == engine.NAMES | ({"vibe-desktop"} if case == 34 else set())
        assert plan.steps and plan.trial == (case == 32)
        assert bool(plan.links) == (case == 34)
        return 2
