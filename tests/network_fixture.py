"""Test QEMU arguments for optional networking without opening a network."""
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import tempfile
from unittest.mock import patch

import guest_network
import guest_mirror

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = runpy.run_path(str(ROOT / "tests/install-vm.py"))["launch"]


def connected(arch, scenario, *choice):
    """Run the hosted check with harmless build and guest stand-ins. No network access."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "scripts").mkdir()
        (root / "tests").mkdir()
        entry = root / "tests/connected-core"
        shutil.copy(ROOT / "tests/connected-core", entry)
        build = root / "scripts/build-iso"
        build.write_text('#!/bin/bash\nprintf "build %s\\n" "$*"\nexit "$FAIL_BUILD"\n')
        build.chmod(0o755)
        (root / "tests/install-vm.py").write_text(
            'import sys\nprint("guest", *sys.argv[1:])\nsys.exit(' + str(int(scenario == 36)) + ')\n')
        env = dict(os.environ, GITHUB_EVENT_NAME={30: "pull_request", 31: "push"}.get(scenario, "workflow_dispatch"),
                   GITHUB_REF="refs/heads/other" if scenario == 32 else "refs/heads/main",
                   FAIL_BUILD=str(int(scenario == 35)))
        if scenario in (34, 37):
            (root / "out").mkdir()
            if scenario == 34:
                (root / "out" / f"installed-core-{arch}").mkdir()
            else:
                (root / "out" / arch).symlink_to("missing")
        run = subprocess.run([entry, "unsupported" if scenario == 33 else arch, *choice], env=env, cwd=root,
                             text=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        steps = [f"build {arch} core",
                 f"guest {arch} --profile core --network-test internet --recover --timeout 4800"]
        if choice == ("upgrade",):
            steps[1] += " --test-debian-upgrade"
        elif choice == ("apps",):
            steps[1] += " --test-common-apps"
        elif choice == ("tcg",):
            steps = steps[:1]
        elif choice not in ((), ("simulate",)):
            assert run.returncode == 2 and not run.stdout
            return 3
        if scenario == 29 and choice == ("tcg",):
            assert run.returncode == 0 and run.stdout.splitlines() == steps + [
                f"{arch} Core passed the two offline TCG boots."]
            return 2
        if scenario == 29:
            assert run.returncode == 0 and run.stdout.splitlines()[:2] == steps
            assert len(run.stdout.splitlines()) == 3 and "before and after restore" in run.stdout
            return 2
        if scenario in (35, 36):
            assert run.returncode == 1 and run.stdout.splitlines() == steps[:scenario-34]
        else:
            assert run.returncode == 2 and not run.stdout
        return 3


def measure(arch, scenario):
    if 29 <= scenario <= 37:
        return connected(arch, scenario)
    mode = "isolated"
    profile = "core"
    phase = "installed"
    owner = fresh = True
    apps = transaction = False
    if scenario <= 2:
        mode, phase = "offline", ("install", "installed", "restored")[scenario]
    elif scenario <= 6:
        phase = ("install", "installed", "recover", "restored")[scenario - 3]
    elif scenario <= 10:
        mode = "internet"
        phase = ("install", "installed", "recover", "restored")[scenario - 7]
    elif scenario == 11:
        mode = "other"
    elif scenario == 12:
        owner = False
    elif scenario == 13:
        apps = True
    elif scenario == 14:
        fresh = False
    elif scenario == 15:
        transaction = True
    elif scenario == 16:
        phase = "unknown"
    elif scenario in (17, 18, 19):
        mode = "internet"

    elif 20 <= scenario <= 28:
        mode = "mirror"
        if scenario <= 23:
            phase = ("install", "installed", "recover", "restored")[scenario - 20]
        owner, fresh, apps, transaction = scenario != 24, scenario != 25, scenario == 26, scenario == 27
    elif 38 <= scenario <= 47:
        mode = "virtual-wifi"
        profile = "core" if scenario == 42 else "desktop"
        if scenario <= 41:
            phase = ("install", "installed", "recover", "restored")[scenario - 38]
        if scenario == 47:
            phase = "unknown"
        owner, fresh, apps, transaction = scenario != 43, scenario != 44, scenario == 45, scenario == 46
    try:
        options = guest_network.devices(mode, phase, owner=owner, apps=apps, fresh=fresh,
                                        transaction=transaction, profile=profile)
        if mode == "mirror" and phase == "installed":
            reader = "/tmp/blasto-mirror-fixture/serve.py"
            options = guest_mirror.attach(options, reader if scenario != 28 else "/tmp/unknown.py")
    except ValueError:
        return 3
    with tempfile.TemporaryDirectory() as tmp, patch("subprocess.Popen") as start, patch.dict(os.environ):
        folder = Path(tmp)
        variables = folder / "vars.fd"
        variables.touch()
        with variables.open("rb") as control:
            LAUNCH(arch, "core" if phase == "recover" else profile, folder, phase in ("install", "recover") or scenario == 17,
                   control, swap=scenario == 18, kernel_media=scenario == 19, network=options)
        args = start.call_args.args[0]
        assert not any("hostfwd" in arg for arg in args)
        if scenario == 21:
            forwards = [arg for arg in args if "guestfwd" in arg]
            assert forwards == ["user,id=n1,ipv6=off,restrict=on,guestfwd=tcp:10.0.2.100:8080-"
                                "cmd:/usr/bin/python3 -IS /tmp/blasto-mirror-fixture/serve.py"]
            return 4
        assert not any("guestfwd" in arg for arg in args)
        if "-nic" in args:
            assert args[args.index("-nic") + 1] == "none" and "-netdev" not in args
            assert not any("netdev=" in arg for arg in args)
            return 0
        assert args.count("-netdev") == 1
        nic, = (arg for arg in args if "netdev=" in arg)
        assert nic == ("virtio-net-pci,netdev=n1,romfile=,mac=52:54:00:ba:57:" +
                       ("01" if phase == "installed" else "02"))
        return ("", "user,id=n1,ipv6=off,restrict=on", "user,id=n1,ipv6=off").index(
            args[args.index("-netdev") + 1])
