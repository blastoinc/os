"""Test QEMU arguments for optional networking without opening a network."""
from pathlib import Path
import os
import runpy
import tempfile
from unittest.mock import patch

import guest_network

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

    try:
        options = guest_network.devices(mode, phase, owner=owner, apps=apps, fresh=fresh,
                                        transaction=transaction)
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
        assert not any("hostfwd" in arg or "guestfwd" in arg for arg in args)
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
