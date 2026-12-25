"""Test QEMU arguments for optional networking without opening a network."""
from pathlib import Path
import os
import runpy
import tempfile
from unittest.mock import patch

import guest_network
import guest_mirror

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = runpy.run_path(str(ROOT / "tests/install-vm.py"))["launch"]


def measure(arch, scenario):
    mode = "isolated"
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
    try:
        options = guest_network.devices(mode, phase, owner=owner, apps=apps, fresh=fresh,
                                        transaction=transaction)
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
            LAUNCH(arch, "core", folder, phase in ("install", "recover") or scenario == 17,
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
