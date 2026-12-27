"""Measure isolated adapter selection, lease validation and the actual guest payload."""
import base64
from contextlib import redirect_stdout, redirect_stderr
import gzip
from io import StringIO
import os
from pathlib import Path
import re
import runpy
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import ethernet_probe
import guest_network
import installed_ethernet as lan

PROGRAM = Path(__file__).with_name("install-vm.py")
LAUNCH = runpy.run_path(str(PROGRAM))["launch"]
CARDS = ("virtio-net-pci", "e1000", "e1000e", "vmxnet3", "rtl8139")
DRIVERS = ("virtio_net", "e1000", "e1000e", "vmxnet3", "8139cp")


def launch(arch, case):
    phase = {0: "install", 2: "recover", 3: "restored", 5: "restored", 6: "repair",
             7: "previous", 8: "", 15: "install", 16: "recover"}.get(case, "installed")
    profile = "bad" if case == 13 else "desktop" if case in (4, 5, 15, 16) else "core"
    options = guest_network.devices("adapters", phase, owner=case != 9, apps=case == 10, fresh=case != 11,
                                    transaction=case == 12, profile=profile)
    with TemporaryDirectory() as d, patch("subprocess.Popen") as start, patch.dict(os.environ):
        folder = Path(d)
        with (folder / "vars.fd").open("xb") as channel:
            LAUNCH(arch, "core" if phase == "recover" else profile, folder,
                   phase in ("install", "recover") or case == 14, channel, network=options)
        command = start.call_args.args[0]
    assert not any("hostfwd" in s or "guestfwd" in s for s in command)
    links = [command[i+1] for i, s in enumerate(command) if s == "-netdev"]
    cards = [s for s in command if "netdev=" in s]
    if "-nic" in command:
        assert command[command.index("-nic")+1] == "none" and not links and not cards
        return 1
    lane = 80 if phase == "installed" else 81
    assert len(cards) == len(links) == 5
    for i, device in enumerate(CARDS):
        subnet = f"10.{lane}.{i+1}."
        assert links[i] == f"user,id=link{i},restrict=on,ipv6=off,net={subnet}0/24,dhcpstart={subnet}15"
        assert cards[i] == f"{device},netdev=link{i},addr=0x{16+i:x},romfile=,mac=52:54:00:{lane}:00:0{i+1}"
    assert "virtio-blk-pci,drive=target,addr=0x4,serial=BLASTO-TARGET,bootindex=2" in command
    return 2 if phase == "installed" else 3


def leases(case):
    phase = "restored" if case in (18, 19, 20) else "installed"
    entries = {}
    for i, (card, mac, network) in enumerate(lan.plan("installed" if case in (19, 20) else phase)):
        assert card == CARDS[i]
        if case == 20:
            mac = mac.replace(":80:", ":81:")
        carrier = "0" if case == 23 and i == 3 else "1"
        driver = "" if case == 24 and i == 1 else DRIVERS[i]
        addr = f"{i+2}: en{i} inet {network}15/24 brd {network}255 scope global dynamic en{i}"
        if i == 4:
            if case == 21:
                continue
            for key, before, after in (
                    (25, " dynamic", ""), (26, "15/24", "16/24"), (27, "/24", "/16"),
                    (28, "global", "link"), (29, "inet ", "inet6 "), (30, "dynamic", "dynamic tentative"),
                    (31, "dynamic", "dynamic deprecated"), (32, "dynamic", "dynamic dadfailed")):
                if case == key:
                    addr = addr.replace(before, after)
            if case == 33:
                addr = ""
        entries[mac] = driver, carrier, [] if not addr else [addr] * (2 if i == 4 and case == 34 else 1)
    if case == 22:
        entries["extra"] = DRIVERS[0], "1", []
    routes = "default dev extra" if case == 35 else ""
    seen = lan.ready(lan.plan(phase), entries, routes)
    if seen is None:
        return 0
    assert tuple(seen) == DRIVERS
    return 2 if phase == "installed" else 3


def transfer(case):
    phase = "recover" if case == 45 else "restored" if case == 37 else "installed"
    fields = [phase, *DRIVERS, "OK"]
    if case == 38:
        fields[5] = "8139too"
    if case == 39:
        fields[0] = "restored"
    if case == 40:
        fields[1] = "e1000e"
    if case == 41:
        fields[5] = "unknown"
    if case == 42:
        fields.pop(2)
    if case == 43:
        fields.insert(3, "e1000e")
    if case == 44:
        fields[-1] = "unfinished"
    raw = ("BLASTO_LAN_" + " ".join(fields)).encode() + b"\r\r\n"
    channel = Mock()
    channel.wait.side_effect = lambda pattern: re.fullmatch(pattern, raw)
    with redirect_stdout(StringIO()) as lines:
        guest_network.check(channel, "adapters", phase, b" || exit 1")
    channel.send.assert_called_once()
    command = channel.send.call_args.args[0]
    prefix, payload = command.split(b"\n", 1)
    assert prefix.endswith(b"python3 -I - " + phase.encode() + b" || exit 1")
    assert payload.endswith(b"\nBLASTOLAN")
    assert gzip.decompress(base64.b64decode(payload.rsplit(b"\n", 1)[0])) == Path(lan.__file__).read_bytes()
    assert len(lines.getvalue().splitlines()) == 5
    for n, device in enumerate(CARDS, 1):
        assert f"{phase} isolated DHCP on {device} via {fields[n]}" in lines.getvalue()
    return 2 if phase == "installed" else 3


def cli(arch, case):
    flag = ("--boot-only", "--usb-media", "--install-docker", "--kernel-recover",
            "--efi-repair", "--fixture-apps", "--test-common-apps", "--desktop-recovery")[case - 46]
    args = [str(PROGRAM), arch, "--network-test", "adapters", "--profile", "desktop", flag]
    with patch.object(sys, "argv", args), patch("subprocess.Popen") as start, \
            patch("pathlib.Path.mkdir") as mkdir, redirect_stderr(StringIO()) as error:
        try:
            runpy.run_path(str(PROGRAM), run_name="__main__")
        except SystemExit as exc:
            assert exc.code == 2 and "unrecognized arguments" not in error.getvalue()
            start.assert_not_called()
            mkdir.assert_not_called()
            return 0
    raise AssertionError("Mixed adapter test reached disk creation")


def measure(arch, case):
    assert tuple(ethernet_probe.DRIVERS) == CARDS
    if case >= 46:
        return cli(arch, case)
    try:
        if case <= 16:
            return launch(arch, case)
        if case <= 35:
            return leases(case)
        return transfer(case)
    except ValueError:
        return 0
