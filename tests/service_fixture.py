"""Measure the installed product handoff. Never contact or provision a service."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from delivery_fixture import CLIENTS, ROOT, feed, native, populate


def completion(program, catalog, root, case):
    receipt, digest = root / "receipt", "5" * 64
    names = {1: [], 8: ["vibe", "pulse"], 9: [], 10: CLIENTS, 19: [], 53: [], 55: [], 67: [], 70: CLIENTS}.get(case, ["vibe"])
    selected = catalog.subset(["core", *names])
    if case in (11, 12, 13, 14, 15, 16, 19, 39, 54, 55, 62, 71):
        receipt.write_text(("a" if case == 14 else "5") * (63 if case == 15 else 64) + "\n")
        if case == 16:
            receipt.rename(root / "real")
            receipt.symlink_to("real")
    owner = object()
    events = []
    output = StringIO()

    def approve(prompt):
        assert "Full service stack" in output.getvalue()
        for label in ("Core", "Admin", "Bots", "Pulse", "Vibe", "Command Center", "billing"):
            assert label in output.getvalue()
        if "USE SAVED SETUP" in prompt:
            assert not receipt.exists() and events == ["lookup"]
            assert "will not set up services again" in output.getvalue()
            events.append("reuse")
            return {64: "", 65: "SET UP SERVICES"}.get(case, "USE SAVED SETUP")
        if "INSTALL APPS" in prompt:
            assert receipt.is_file()
            return {12: "", 13: "SET UP SERVICES"}.get(case, "INSTALL APPS")
        assert "SET UP SERVICES" in prompt and not receipt.exists()
        return {0: "no", 1: "", 2: "yes", 3: "SET UP SERVICES "}.get(case, "SET UP SERVICES")

    def start(user):
        assert not receipt.exists() and user is owner
        events.append("stack")
        return {4: 1, 5: 2, 6: 130}.get(case, 0)

    def check(user):
        assert user is owner
        if not receipt.exists() and (not events or events[-1] == "check"):
            events.append("lookup")
            if case == 69:
                return None
            return case in (64, 65, 66, 67, 68, 70)
        events.append("check")
        if case == 71:
            return None
        return case not in (52, 53, 54, 55, 62, 63, 68) or events.count("check") == 2

    def receive(plan):
        assert receipt.read_text() == digest + "\n" and plan == selected
        events.append("clients")
        if case == 18 and events.count("clients") == 1:
            raise OSError("client unavailable")

    def installed(name, pin):
        if name != "stack-installer":
            assert any(name == feed.package_id(n) and pin == selected.entries[n] for n in names)
            return False
        assert pin == selected.entries["core"]
        return case not in (17, 39)

    def finish():
        program["finish"](selected, owner, digest, policy=native(catalog.arch, "stack-action"), receipt=receipt)

    with patch.dict(program, installed=installed, run_stack=start, saved_result=check, clients=receive), \
            patch("builtins.input", approve), redirect_stdout(output):
        try:
            finish()
        except ValueError as exc:
            if events == ["lookup", "stack"] and "No clients downloaded" in str(exc):
                assert not receipt.exists()
                return 2
            if case in (52, 53, 54, 55, 62, 63):
                retry = case in (54, 55, 62)
                assert events == (["check"] if retry else ["lookup", "stack", "check"])
                assert "Core setup pending" in str(exc) and "No clients downloaded" in str(exc)
                assert receipt.exists() == retry
                if retry:
                    assert receipt.read_text() == digest + "\n"
                if case in (62, 63):
                    finish()
                    assert events == (["check", "check", "clients"] if retry else
                                      ["lookup", "stack", "check", "lookup", "stack", "check", "clients"])
                    return 17 if retry else 18
                return 14 if retry else 13
            if case in (68, 69, 71):
                expected = {68: ["lookup", "reuse", "check"], 69: ["lookup"], 71: ["check"]}
                assert events == expected[case] and receipt.exists() == (case == 71)
                assert "Core setup pending" in str(exc) and "No clients downloaded" in str(exc)
                return {68: 21, 69: 22, 71: 14}[case]
            assert not events
            raise
        except OSError as exc:
            assert str(exc) == "client unavailable"
            finish()
    if not events:
        assert "Cancelled" in output.getvalue()
        return 1
    if events == ["lookup", "reuse"]:
        assert "Cancelled" in output.getvalue() and not receipt.exists()
        return 19
    if events == ["lookup", "reuse", "check", "clients"]:
        return 20
    if events == ["lookup", "stack", "check", "clients"]:
        return 3
    assert events in (["check", "clients"], ["lookup", "stack", "check", "clients", "check", "clients"])
    return 4


def launch(program, root, case):
    cli = root / "blasto-stack"
    if case != 23:
        cli.touch()
        cli.chmod(0o644 if case == 38 else 0o755)
    owner = SimpleNamespace(pw_name="other" if case == 22 else "blasto", pw_uid=0 if case in (21, 61) else 1000,
                            pw_gid=1000, pw_dir="/home/blasto")
    env = {"NOT_FOR_INSTALLER": "test"}
    if case == 37:
        env["DISPLAY"] = ":0"
    with patch.dict(program, STACK=cli), patch.dict(os.environ, env, clear=True), \
            patch.object(os, "getgrouplist", return_value=[1000]), \
            patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
        if 56 <= case <= 61:
            run.return_value.returncode = {57: 1, 58: 2}.get(case, 0)
            if case == 59:
                run.side_effect = subprocess.TimeoutExpired("show", 30)
            if case == 60:
                run.side_effect = OSError("cannot launch")
            try:
                ready = program["saved_result"](owner)
            finally:
                if case == 61:
                    run.assert_not_called()
        else:
            assert program["run_stack"](owner) == 0
    assert run.call_count == 1
    argv, kwargs = run.call_args
    assert kwargs["user"] == kwargs["group"] == 1000
    assert kwargs["extra_groups"] == [1000] and kwargs["umask"] == 0o077
    assert kwargs["cwd"] == kwargs["env"]["HOME"] == owner.pw_dir and "NOT_FOR_INSTALLER" not in kwargs["env"]
    if 56 <= case <= 60:
        assert argv == ([cli, "show"],) and kwargs["timeout"] == 30 and kwargs["start_new_session"]
        assert all(kwargs[k] == subprocess.DEVNULL for k in ("stdin", "stdout", "stderr"))
        assert ready is {56: True, 57: False}.get(case)
        return 15 if ready else 16
    assert argv == ([cli, "install"],)
    assert kwargs["env"].get("DISPLAY") == env.get("DISPLAY") and "stdin" not in kwargs
    return 5


def status(program, catalog, case):
    pin = catalog.entries["vibe"]
    package = "libnss3" if case == 27 else "vibe-desktop"
    cpu = pin.arch if case != 28 else "i386"
    state = {25: "config-files", 29: "half-installed"}.get(case, "installed")
    version = "99" if case in (26, 27) else pin.version
    size = "" if package in feed.LIBRARIES else f" {pin.kib}"
    record = SimpleNamespace(returncode=0, stdout=f"{state} {version} {cpu}{size}")
    with patch.object(subprocess, "run", return_value=record):
        return 6 if program["installed"](package, pin) else 7


def clients(program, catalog, root, case):
    names = ["vibe"] if case != 32 else CLIENTS
    chosen = catalog.subset(["core", *names])
    already = {"vibe-desktop"} if case in (31, 32) else set()
    if case != 32:
        already.update(feed.LIBRARIES)
    outstanding = {n for n in names if feed.package_id(n) not in already}
    libs = {lib for n in outstanding for lib in chosen.entries[n].libraries if lib not in already}
    requested = []

    def download(plan, items, folder, progress, *, ca):
        assert plan == chosen and ca is None and folder.is_relative_to(root)
        requested.extend(items)
        return {feed.package_id(n): chosen.entries[n] for n in items}

    def apt(files, folder, arch):
        assert arch == catalog.arch and files and set(files) == {feed.package_id(n) for n in requested}
        if case != 33:
            already.update(files)

    def staging(**kwargs):
        return TemporaryDirectory(dir=root)

    with patch.dict(program, SERVICE=root, installed=lambda n, p: n in already, apt=apt, download=download), \
            patch.object(program["tempfile"], "TemporaryDirectory", staging):
        program["clients"](chosen)
    assert len(requested) == len(set(requested)) and set(requested) == outstanding | libs
    return 8 if requested else 9


def offline_apt(program, root, arch, case):
    file = root / "vibe.deb"
    rows = "Inst vibe-desktop\nConf vibe-desktop\n"
    if case == 34:
        rows += "Remv extra\n"
    response = SimpleNamespace(returncode=1 if case == 36 else 0, stdout=rows)
    with patch.object(subprocess, "run", return_value=response) as run:
        try:
            program["apt"]({"vibe-desktop": SimpleNamespace(file=file)}, root, arch)
        except ValueError:
            assert run.call_count == 1 and "--simulate" in run.call_args.args[0]
            raise
    prepare, commit = run.call_args_list
    assert commit.args[0][:4] == ["unshare", "--net", "--", "apt-get"]
    first, second = prepare.args[0], commit.args[0][3:]
    assert first[1] == "--simulate" and second[1] == "--yes" and first[2:] == second[2:]
    assert "--no-download" not in first and "--no-remove" in first and first[-1] == file
    assert (root / "empty.list").read_bytes() == b"" and not list((root / "sources").iterdir())
    return 10


def build_check(program, catalog, root, case):
    """Query a temporary dpkg database, including a same-version rebuild."""
    from dataclasses import replace

    selected = catalog.subset(["core", "node"])
    core = selected.entries["core"]
    node = replace(selected.entries["node"], version="1.0.0", kib=381166)
    selected = replace(selected, entries={**selected.entries, "node": node}).validate(catalog.arch)
    receipt, digest = root / "receipt", "5" * 64
    retry = case in (48, 49, 51)
    if retry:
        receipt.write_text(digest + "\n")

    def entry(name, pin, kib):
        size = "" if kib is None else f"Installed-Size: {kib}\n"
        return (f"Package: {name}\nStatus: install ok installed\nArchitecture: {pin.arch}\n"
                f"Version: {pin.version}\n{size}Maintainer: OS Test <test@example.invalid>\n"
                "Description: test metadata only\n\n")

    status = entry("stack-installer", core, core.kib + int(case in (47, 48)))
    size = {42: node.kib, 44: None, 45: node.kib + 1, 51: node.kib}.get(case, 319430)
    status += entry("node-desktop", node, size)
    status += entry("libnss3", replace(node, version="99"), 123)
    (root / "status").write_text(status)
    run = subprocess.run
    questions = []

    def query(args, **kwargs):
        if args[0] == "dpkg-query":
            return run([args[0], f"--admindir={root}", *args[1:]], **kwargs)
        return run(args, **kwargs)

    def approve(prompt):
        questions.append(prompt)
        return "INSTALL APPS" if retry else "SET UP SERVICES"

    def unexpected(*args, **kwargs):
        raise AssertionError("Unexpected service, download or package change")

    with patch.object(subprocess, "run", query), patch("builtins.input", approve), \
            patch.dict(program, run_stack=unexpected, saved_result=lambda owner: True,
                       download=unexpected, apt=unexpected), \
            redirect_stdout(StringIO()):
        try:
            if case <= 46:
                name = "libnss3" if case == 46 else "node-desktop"
                return 6 if program["installed"](name, node) else 7
            program["finish"](selected, object(), digest, policy=native(catalog.arch, "stack-action"),
                              receipt=receipt)
        except ValueError as error:
            name = "stack-installer" if case in (47, 48) else "node-desktop"
            assert f"Review the installed {name} build" in str(error)
            assert len(questions) == int(case in (49, 50))
            return 0
        finally:
            assert receipt.exists() == retry
            if retry:
                assert receipt.read_text() == digest + "\n"
    assert len(questions) == 1 and "INSTALL APPS" in questions[0]
    return 9


def exercise(arch, case):
    if case in (40, 41):
        import local_apt
        return 10 + local_apt.exercise(arch, case == 41)
    with TemporaryDirectory() as tmp, patch.object(sys, "path", sys.path.copy()):
        program = runpy.run_path(str(ROOT / "installer/blasto-products"))["finish"].__globals__
        root = Path(tmp)
        catalog = populate(root, arch)
        if 42 <= case <= 51:
            return build_check(program, catalog, root, case)
        try:
            if case <= 19 or case == 39 or 64 <= case <= 71 or case in (52, 53, 54, 55, 62, 63):
                return completion(program, catalog, root, case)
            if case <= 23 or case in (37, 38) or 56 <= case <= 61:
                return launch(program, root, case)
            if case <= 29:
                return status(program, catalog, case)
            if case <= 33:
                return clients(program, catalog, root, case)
            return offline_apt(program, root, arch, case)
        except (OSError, ValueError):
            return 0
